"""Connecteur MuAPI — protocol reverse-engineered from the MIT-licensed project
Open-Generative-AI by Anil-matcha (https://github.com/Anil-matcha/Open-Generative-AI).

Protocol (same as src/lib/muapi.js + packages/studio/src/utils/generationLifecycle.js):
  1. POST https://api.muapi.ai/api/v1/{endpoint}   header "x-api-key"
  2. response contains {"request_id": ...} (some endpoints return the result directly)
  3. poll GET /api/v1/predictions/{request_id}/result every ~2 s
  4. status in {completed, succeeded, success} -> url = result.outputs[0] | .url | .output.url

Graceful degradation: without MUAPI_API_KEY every function returns None/[] — the
pipeline keeps going with ComfyUI / procedural placeholders. Never crashes.

Endpoint catalogue: see models_dump.json in Open-Generative-AI (t2i/i2v/t2v/lipsync).
Default t2i endpoint: "flux-dev-image" (FLUX.1 Dev, per that catalogue).
"""
import json
import os
import time
import urllib.request
from pathlib import Path

from .config import env

BASE_URL = "https://api.muapi.ai"
DEFAULT_T2I = "flux-dev-image"
DEFAULT_I2V = "kling-video-v1-standard-image-to-video"
POLL_INTERVAL = 2.0
POLL_MAX_ATTEMPTS = 150  # ~5 min par image, au-dela on abandonne proprement
SUCCESS_STATUSES = {"completed", "succeeded", "success"}
FAILURE_STATUSES = {"failed", "error", "cancelled", "canceled"}


def available() -> bool:
    """True si une cle MuAPI est configuree (.env ou environ)."""
    return bool((env("MUAPI_API_KEY") or os.environ.get("MUAPI_API_KEY") or "").strip())


def _aspect_ratio(size: tuple) -> str:
    w, h = size
    ratio = w / h
    if ratio < 0.75:
        return "9:16"
    if ratio > 1.5:
        return "16:9"
    return "1:1"


def _http_json(url: str, payload: dict | None, api_key: str, timeout: int = 60) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "x-api-key": api_key},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


def _submit(endpoint: str, payload: dict, api_key: str) -> dict:
    """POST initial. Retourne soit le resultat direct, soit {"request_id": ...}."""
    return _http_json(f"{BASE_URL}/api/v1/{endpoint.lstrip('/')}", payload, api_key)


def _poll(request_id: str, api_key: str, max_attempts: int = POLL_MAX_ATTEMPTS) -> dict:
    url = f"{BASE_URL}/api/v1/predictions/{request_id}/result"
    for attempt in range(1, max_attempts + 1):
        time.sleep(POLL_INTERVAL)
        try:
            result = _http_json(url, None, api_key, timeout=30)
        except Exception:
            if attempt == max_attempts:
                raise
            continue
        status = str(result.get("status", "")).lower()
        if status in SUCCESS_STATUSES:
            return result
        if status in FAILURE_STATUSES:
            raise RuntimeError(f"MuAPI generation failed: {result.get('error') or result.get('message')}")
    raise TimeoutError(f"MuAPI poll timeout (request {request_id})")


def _extract_url(result: dict) -> str | None:
    outputs = result.get("outputs")
    if isinstance(outputs, list) and outputs:
        first = outputs[0]
        if isinstance(first, str):
            return first
        if isinstance(first, dict):
            return first.get("url")
    if isinstance(result.get("url"), str):
        return result["url"]
    output = result.get("output")
    if isinstance(output, dict) and isinstance(output.get("url"), str):
        return output["url"]
    return None


def _download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=120) as response, open(dest, "wb") as fh:
        fh.write(response.read())
    return dest


def generate_images(
    prompts: list,
    out_dir: str | Path,
    size: tuple,
    style_suffix: str = "",
    model: str | None = None,
    api_key: str | None = None,
) -> list | None:
    """Genere une image par prompt via MuAPI (text-to-image).

    Retourne la liste des fichiers PNG, ou None si aucune cle / echec —
    l'appelant retombe alors sur ComfyUI puis les placeholders proceduraux.
    """
    key = (api_key or env("MUAPI_API_KEY") or os.environ.get("MUAPI_API_KEY") or "").strip()
    if not key:
        return None
    endpoint = (model or env("MUAPI_MODEL", DEFAULT_T2I)).strip().strip("/")
    aspect = _aspect_ratio(size)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    paths = []
    try:
        for index, prompt in enumerate(prompts, start=1):
            dest = out_dir / f"scene_{index:02d}.png"
            payload = {"prompt": f"{prompt} {style_suffix}".strip(), "aspect_ratio": aspect}
            result = _submit(endpoint, payload, key)
            request_id = result.get("request_id") if isinstance(result, dict) else None
            if request_id:
                result = _poll(request_id, key)
            url = _extract_url(result) if isinstance(result, dict) else None
            if not url:
                raise RuntimeError("MuAPI: pas d'URL d'image dans le resultat")
            paths.append(_download(url, dest))
    except Exception as exc:  # noqa: BLE001 — repli silencieux voulu
        print(f"   MuAPI indisponible ({exc}) -> moteur suivant")
        return None
    return paths
