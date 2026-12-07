"""Connecteur Agnes AI — generation video IA GRATUITE (i2v/t2v), sans GPU.

Source du protocole : projet MIT lcy362/vimax-agnes (tools/video_generator_agnes_api.py)
et lcy362/agnes-video-generator (docs/faq.md). Cles gratuites sur
https://platform.agnes-ai.com (inscription sans carte bancaire).

Protocole :
  1. POST https://apihub.agnes-ai.com/v1/videos   header "Authorization: Bearer <key>"
     payload {model, prompt, width, height, num_frames, frame_rate, image, mode:"ti2vid"}
     -> {"video_id": ...}
  2. poll GET https://apihub.agnes-ai.com/agnesapi?video_id=... toutes les 15 s
     status "completed" -> video_url (champ video_url | url | data.video_url)
  3. telecharger le MP4.

Durees : presets 5/10/15/18/20 s (num_frames = 8n+1, max 441 frames).
Retries : 429 / 5xx avec backoff lineaire (30 s * tentative).

Graceful degradation : sans AGNES_API_KEY chaque fonction renvoie None/[] —
le pipeline continue avec MuAPI / Pollinations / placeholders. Jamais de crash.
"""
import base64
import json
import mimetypes
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from .config import env

BASE_URL = "https://apihub.agnes-ai.com/v1"
API_ROOT = "https://apihub.agnes-ai.com"
DEFAULT_MODEL = "agnes-video-v2.0"

# presets (num_frames, frame_rate) — max 441 frames, doit etre 8n+1
DURATION_PRESETS = {
    5: (121, 24),
    10: (241, 24),
    15: (361, 24),
    18: (441, 24),
    20: (441, 22),
}
MAX_SUBMIT_RETRIES = 5
RETRY_BASE_DELAY = 30.0
POLL_INTERVAL = 15.0
POLL_MAX_WAIT = 20 * 60  # Agnes coupe une inference a ~15 min (docs FAQ)


def available() -> bool:
    """True si une cle Agnes est configuree et AGNES != off."""
    if (env("AGNES") or os.environ.get("AGNES") or "").strip().lower() == "off":
        return False
    return bool(_key())


def _key() -> str:
    return (env("AGNES_API_KEY") or os.environ.get("AGNES_API_KEY") or "").strip()


def _headers() -> dict:
    return {"Authorization": f"Bearer {_key()}", "Content-Type": "application/json"}


def _frame_config(duration: int) -> tuple:
    """(num_frames, frame_rate) pour une duree cible (8n+1, <=441)."""
    if duration in DURATION_PRESETS:
        return DURATION_PRESETS[duration]
    best = DURATION_PRESETS[5]
    for nf in range(9, 442, 8):
        fr = round(nf / duration)
        if 1 <= fr <= 60:
            best = (nf, fr)
    return best


def _image_to_data_uri(path: Path) -> str:
    mime = mimetypes.guess_type(str(path))[0] or "image/png"
    raw = Path(path).read_bytes()
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def _submit(payload: dict, desc: str) -> str | None:
    """POST /videos avec retries 429/5xx -> video_id ou None."""
    for attempt in range(MAX_SUBMIT_RETRIES):
        try:
            request = urllib.request.Request(
                BASE_URL + "/videos",
                data=json.dumps(payload).encode("utf-8"),
                headers=_headers(),
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=120) as response:
                result = json.loads(response.read())
            video_id = result.get("video_id") or result.get("task_id") or result.get("id")
            if video_id:
                return str(video_id)
            print(f"   Agnes : reponse sans video_id ({str(result)[:120]})")
            return None
        except urllib.error.HTTPError as exc:
            if exc.code == 429 or exc.code >= 500:
                delay = RETRY_BASE_DELAY * (attempt + 1)
                print(f"   Agnes : HTTP {exc.code} sur {desc}, retry {attempt + 1}/{MAX_SUBMIT_RETRIES} dans {delay:.0f}s")
                time.sleep(min(delay, 120.0))
                continue
            body = ""
            try:
                body = exc.read().decode("utf-8", "ignore")[:300]
            except Exception:
                pass
            print(f"   Agnes : HTTP {exc.code} sur {desc} -> {body}")
            return None
        except Exception as exc:
            print(f"   Agnes : erreur {desc} ({type(exc).__name__}), retry {attempt + 1}/{MAX_SUBMIT_RETRIES}")
            time.sleep(min(RETRY_BASE_DELAY * (attempt + 1), 120.0))
    return None


def _poll(video_id: str) -> str | None:
    """Poll /agnesapi jusqu'a completed -> URL video, ou None si echec/timeout."""
    deadline = time.time() + POLL_MAX_WAIT
    last_status = ""
    while time.time() < deadline:
        try:
            request = urllib.request.Request(
                f"{API_ROOT}/agnesapi?video_id={video_id}",
                headers={"Authorization": f"Bearer {_key()}"},
            )
            with urllib.request.urlopen(request, timeout=30) as response:
                result = json.loads(response.read())
        except Exception:
            time.sleep(POLL_INTERVAL)
            continue
        status = str(result.get("status", "")).lower()
        progress = result.get("progress", "")
        if status != last_status:
            print(f"   Agnes : video {video_id[:12]}... {status} {progress}")
            last_status = status
        if status in ("completed",):
            data = result.get("data")
            url = None
            if isinstance(data, dict):
                url = data.get("video_url") or data.get("url")
            url = url or result.get("video_url") or result.get("url")
            if url:
                return url
        if status in ("failed", "error", "cancelled", "canceled"):
            print(f"   Agnes : video echouee ({str(result.get('error'))[:150]})")
            return None
        time.sleep(POLL_INTERVAL)
    print("   Agnes : timeout de polling (>20 min)")
    return None


def _download(url: str, out_path: Path) -> Path | None:
    try:
        request = urllib.request.Request(url)
        with urllib.request.urlopen(request, timeout=300) as response, open(out_path, "wb") as handle:
            handle.write(response.read())
        return out_path if out_path.stat().st_size > 10_000 else None
    except Exception as exc:
        print(f"   Agnes : telechargement echoue ({type(exc).__name__})")
        return None


def generate_scene_clips(
    image_paths: list,
    out_dir: Path | str,
    prompts: list,
    size: tuple,
    duration: int = 5,
    model: str | None = None,
) -> list:
    """Anime chaque image en vrai clip video IA (i2v gratuit Agnes).

    Renvoie la liste des MP4 (clips_XX.mp4). Lot partiel conserve si au moins
    la moitie des clips reussit, sinon [] (repli avatar procedural).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not _key():
        return []
    used_model = (model or env("AGNES_VIDEO_MODEL") or os.environ.get("AGNES_VIDEO_MODEL")
                  or DEFAULT_MODEL).strip()
    num_frames, frame_rate = _frame_config(duration)
    width = 720 if size[1] >= size[0] else 1280
    height = 1280 if size[1] >= size[0] else 720
    clips: list = []
    n = min(len(image_paths), len(prompts))
    for i in range(n):
        prompt = str(prompts[i]).strip()[:600] or "cinematic subtle motion"
        payload = {
            "model": used_model,
            "prompt": prompt,
            "width": width,
            "height": height,
            "num_frames": num_frames,
            "frame_rate": frame_rate,
            "image": _image_to_data_uri(Path(image_paths[i])),
            "mode": "ti2vid",
        }
        video_id = _submit(payload, f"scene {i + 1}/{n}")
        clip_path = None
        if video_id:
            url = _poll(video_id)
            if url:
                clip_path = _download(url, out_dir / f"clip_{i + 1:02d}.mp4")
        if clip_path:
            clips.append(clip_path)
            print(f"   Agnes : clip {i + 1}/{n} OK")
        else:
            print(f"   Agnes : clip {i + 1}/{n} echoue (scene gardée en mode procedural)")
        time.sleep(2.0)
    if len(clips) < max(n // 2, 1):
        return []
    return clips
