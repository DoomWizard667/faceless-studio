from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .config import env

BASE = "https://image.pollinations.ai/prompt/"
DEFAULT_MODEL = "flux"
MAX_ATTEMPTS = 8          # le tier gratuit limite a 1 image / 45 s par IP
TIMEOUT = 240
DEFAULT_PACE = 46.0       # seconde entre deux images (au-dessus de la limite gratuite)


def available() -> bool:
    """True par defaut (service gratuit, sans cle). Desactivable via POLLINATIONS=off."""
    return (env("POLLINATIONS") or os.environ.get("POLLINATIONS") or "on").strip().lower() != "off"


def _seed_for(prompt: str, index: int) -> int:
    """Graine deterministe par phrase : meme histoire -> memes images (reproductible).
    Clamp 31 bits : le service rejette en HTTP 400 les seeds > 2^31 - 1."""
    digest = hashlib.sha256(f"{prompt}#{index}".encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % (2**31 - 1)


def _retry_after(exc: Exception) -> float:
    """Lit le delai impose par le service (JSON 'Retry after Ns') sinon valeur par defaut."""
    default = DEFAULT_PACE
    if isinstance(exc, urllib.error.HTTPError):
        try:
            body = json.loads(exc.read().decode("utf-8", "replace"))
            message = str(body.get("error", {}).get("message", ""))
            if "Retry after" in message:
                return float(message.split("Retry after")[1].split("s")[0].strip(", ")) + 3.0
        except Exception:
            pass
    return default


def _fetch(prompt: str, width: int, height: int, seed: int, model: str, token: str) -> bytes:
    query = urllib.parse.urlencode({
        "width": width,
        "height": height,
        "seed": seed,
        "nologo": "true",
        "model": model,
        **({"token": token} if token else {}),
    })
    url = BASE + urllib.parse.quote(prompt, safe="") + "?" + query
    request = urllib.request.Request(url, headers={"User-Agent": "faceless-studio/1.0"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read()


def generate_images(
    prompts: list,
    out_dir: str | Path,
    size: tuple,
    style_suffix: str = "",
    model: str | None = None,
) -> list | None:
    """Genere une image gratuite par prompt via Pollinations (Flux, sans cle).

    Tier gratuit : 1 image / 45 s par IP — le connecteur respecte le delai
    impose par le service et reessaie patiemment (une video de 12 scenes
    prend ~10 min d'images, a prevoir avant le rendu).

    Optionnel : POLLINATIONS_TOKEN dans .env pour un acces sans limite
    (cle gratuite sur enter.pollinations.ai).

    Retourne la liste des PNG, ou None si desactive/echec total — l'appelant
    retombe alors sur les placeholders proceduraux.
    """
    if not available():
        return None
    model_name = (model or env("POLLINATIONS_MODEL") or os.environ.get("POLLINATIONS_MODEL")
                  or DEFAULT_MODEL).strip()
    token = (env("POLLINATIONS_TOKEN") or os.environ.get("POLLINATIONS_TOKEN") or "").strip()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    width, height = size
    paths = []
    failures = 0
    for index, prompt in enumerate(prompts, start=1):
        full_prompt = f"{prompt} {style_suffix}".strip()
        seed = _seed_for(full_prompt, index)
        dest = out_dir / f"scene_{index:02d}.png"
        if dest.exists():
            paths.append(dest)
            continue
        # HTTP 400 = refus deterministe du couple (prompt, seed) par Flux ->
        # prompt neutre (style seul) + seed variant a chaque tentative.
        safe_prompt = f"cinematic scene, {style_suffix}".strip() or "cinematic scene"
        data = None
        for attempt in range(MAX_ATTEMPTS):
            try:
                data = _fetch(full_prompt, width, height, seed + attempt * 101, model_name, token)
                break
            except urllib.error.HTTPError as exc:
                if exc.code == 400:
                    full_prompt = safe_prompt
                wait = _retry_after(exc)
                if attempt + 1 >= MAX_ATTEMPTS:
                    failures += 1
                    print(f"   Pollinations scene {index} : {exc}")
                    break
                time.sleep(min(wait, 90.0))
            except Exception as exc:  # noqa: BLE001
                wait = _retry_after(exc)
                if attempt + 1 >= MAX_ATTEMPTS:
                    failures += 1
                    print(f"   Pollinations scene {index} : {exc}")
                    break
                time.sleep(min(wait, 90.0))
        if not data:
            continue
        dest.write_bytes(data)
        paths.append(dest)
        if index < len(prompts) and not token:
            time.sleep(2.0)  # le service impose son rythme via Retry-After si besoin
    if paths and len(paths) >= max(1, len(prompts) // 2):
        if failures:
            print(f"   Pollinations : {len(paths)}/{len(prompts)} images generees (gratuit)")
        return paths
    if failures:
        print("   Pollinations indisponible (limite gratuite atteinte) -> moteur suivant")
    return None
