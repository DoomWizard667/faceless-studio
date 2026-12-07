"""Connecteur Agnes AI — generation video IA GRATUITE (i2v), sans GPU.

Sources du protocole (projets MIT) :
  - lcy362/vimax-agnes (tools/video_generator_agnes_api.py) : protocole v2.0
  - lcy362/agnes-video-generator (core/api/agnes_video.py)  : protocole 2.5
Cles gratuites sur https://platform.agnes-ai.com (inscription sans carte).

Protocole 2.5 (defaut, model agnes-video-2.5-flash) :
  1. image locale -> URL hebergee via POST /v1/images/generations
     (model agnes-image-2.5-flash, prompt "Keep the image exactly as it is")
  2. POST https://apihub.agnes-ai.com/v1/videos
     {model, prompt, mode:"keyframe", seconds:"4".."12", size:"720P",
      first_frame:<url>}   (pas d'aspect_ratio en mode keyframe !)
     -> {"video_id": ...}   (en cas de 400 "forbidden field", champs retires)
  3. poll GET https://apihub.agnes-ai.com/agnesapi?video_id=...
     status completed -> video_url | url | data.video_url | metadata.url
  4. telechargement MP4.

Protocole 2.0 (secours, model agnes-video-v2.0) :
  POST /v1/videos {model, prompt, width, height, num_frames (8n+1 <= 441),
  frame_rate, image:<url|dataURI>, mode:"ti2vid"}.

Graceful degradation : sans AGNES_API_KEY chaque fonction renvoie None/[] —
le pipeline continue avec MuAPI / Pollinations / placeholders. Jamais de crash.
"""
import base64
import json
import mimetypes
import os
import shutil
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .config import env

BASE_URL = "https://apihub.agnes-ai.com/v1"
API_ROOT = "https://apihub.agnes-ai.com"
DEFAULT_MODEL = "agnes-video-2.5-flash"
LEGACY_MODEL = "agnes-video-v2.0"
IMAGE_MODEL = "agnes-image-2.5-flash"

# presets v2.0 (num_frames, frame_rate) — max 441 frames, doit etre 8n+1
DURATION_PRESETS = {
    5: (121, 24),
    10: (241, 24),
    15: (361, 24),
    18: (441, 24),
    20: (441, 22),
}
MAX_SUBMIT_RETRIES = 5
MAX_QUEUE_RETRIES = 20   # file gratuite saturee : Agnes peut refuser 10+ min (FAQ)
QUEUE_RETRY_DELAY = 45.0
RETRY_BASE_DELAY = 30.0
POLL_INTERVAL = 15.0
POLL_MAX_WAIT = 25 * 60  # Agnes coupe une inference a ~15 min (docs FAQ)


def _max_clips() -> int:
    """Plafond de clips IA par video (env AGNES_MAX_CLIPS, defaut 8).

    Les clips produits sont recycles par le montage sur les scenes suivantes
    (scene_videos[i % len]) : meme avec 5-8 clips, TOUTE la video est animee.
    """
    try:
        return max(1, int(env("AGNES_MAX_CLIPS") or os.environ.get("AGNES_MAX_CLIPS") or 8))
    except (TypeError, ValueError):
        return 8


def available() -> bool:
    """True si une cle Agnes est configuree et AGNES != off."""
    if (env("AGNES") or os.environ.get("AGNES") or "").strip().lower() == "off":
        return False
    return bool(_key())


def _key() -> str:
    return (env("AGNES_API_KEY") or os.environ.get("AGNES_API_KEY") or "").strip()


def _headers() -> dict:
    return {"Authorization": f"Bearer {_key()}", "Content-Type": "application/json"}


def _used_model() -> str:
    return (env("AGNES_VIDEO_MODEL") or os.environ.get("AGNES_VIDEO_MODEL")
            or DEFAULT_MODEL).strip() or DEFAULT_MODEL


def _frame_config(duration: int) -> tuple:
    """(num_frames, frame_rate) pour une duree cible (8n+1, <=441) — protocole v2.0."""
    if duration in DURATION_PRESETS:
        return DURATION_PRESETS[duration]
    best = DURATION_PRESETS[5]
    for nf in range(9, 442, 8):
        fr = round(nf / duration)
        if 1 <= fr <= 60:
            best = (nf, fr)
    return best


def _seconds(duration: int) -> str:
    """Protocole 2.5 : chaine "4".."12" (hors bornes -> tronque, defaut 5)."""
    return str(max(4, min(int(duration) if duration else 5, 12)))


def _media_upload_size(width: int, height: int, max_side: int = 1280) -> str:
    """Taille de debutage image (multiple de 32, max_side borne) — miroir du projet MIT."""
    try:
        w, h = int(width), int(height)
    except (TypeError, ValueError):
        return "1024x1024"
    if w <= 0 or h <= 0:
        return "1024x1024"
    scale = min(1.0, max_side / max(w, h))
    out_w = max(64, int(round(w * scale / 32)) * 32)
    out_h = max(64, int(round(h * scale / 32)) * 32)
    return f"{out_w}x{out_h}"


def _image_to_data_uri(path: Path) -> str:
    mime = mimetypes.guess_type(str(path))[0] or "image/png"
    raw = Path(path).read_bytes()
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def upload_image(image_path: Path, width: int = 720, height: int = 1280,
                 retries: int = 3) -> str | None:
    """Heberge une image locale via l'API image Agnes -> URL publique.

    Necessaire pour le protocole 2.5 (first_frame attend une URL). Repli :
    data URI base64 si l'upload echoue.
    """
    b64 = _image_to_data_uri(image_path)
    payload = {
        "model": IMAGE_MODEL,
        "prompt": "Keep the image exactly as it is",
        "n": 1,
        "size": _media_upload_size(width, height),
        "extra_body": {"response_format": "url", "image": b64},
    }
    for attempt in range(retries):
        try:
            request = urllib.request.Request(
                BASE_URL + "/images/generations",
                data=json.dumps(payload).encode("utf-8"),
                headers=_headers(),
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=180) as response:
                result = json.loads(response.read())
            data = result.get("data") or []
            if data and data[0].get("url"):
                return data[0]["url"]
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                time.sleep(30.0 * (attempt + 1))
                continue
            return None
        except Exception:
            time.sleep(15.0)
    return None


def _strip_forbidden(payload: dict, message: str) -> dict:
    """Retire les champs interdits signales par l'API (HTTP 400 'X is a forbidden field')."""
    low = str(message).lower()
    for field in ("width", "height", "num_frames", "frame_rate", "aspect_ratio",
                  "seconds", "size", "first_frame", "last_frame", "images"):
        if f"{field} is a forbidden field" in low:
            payload.pop(field, None)
    return payload


def _submit(payload: dict, desc: str) -> str | None:
    """POST /videos avec retries 429/5xx -> video_id ou None.

    Cas particulier 503 video_queue_full (file gratuite saturee) : jusqu'a
    MAX_QUEUE_RETRIES tentatives espacees de QUEUE_RETRY_DELAY, puis abandon.
    """
    queue_attempts = 0
    for attempt in range(MAX_SUBMIT_RETRIES + MAX_QUEUE_RETRIES):
        try:
            request = urllib.request.Request(
                BASE_URL + "/videos",
                data=json.dumps(payload).encode("utf-8"),
                headers=_headers(),
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=180) as response:
                result = json.loads(response.read())
            video_id = result.get("video_id") or result.get("task_id") or result.get("id")
            if video_id:
                return str(video_id)
            print(f"   Agnes : reponse sans video_id ({str(result)[:120]})")
            return None
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", "ignore")[:400]
            except Exception:
                pass
            if exc.code == 400 and "forbidden field" in body:
                payload = _strip_forbidden(payload, body)
                continue
            if exc.code == 503 and "video_queue_full" in body:
                queue_attempts += 1
                if queue_attempts > MAX_QUEUE_RETRIES:
                    print("   Agnes : file saturee trop longtemps, abandon")
                    return None
                print(f"   Agnes : file saturee ({queue_attempts}/{MAX_QUEUE_RETRIES}), nouvelle tentative dans {QUEUE_RETRY_DELAY:.0f}s")
                time.sleep(QUEUE_RETRY_DELAY)
                continue
            if exc.code == 429 or exc.code >= 500:
                delay = RETRY_BASE_DELAY * ((attempt % MAX_SUBMIT_RETRIES) + 1)
                print(f"   Agnes : HTTP {exc.code} sur {desc}, retry dans {delay:.0f}s")
                time.sleep(min(delay, 120.0))
                continue
            print(f"   Agnes : HTTP {exc.code} sur {desc} -> {body[:200]}")
            return None
        except Exception as exc:
            print(f"   Agnes : erreur {desc} ({type(exc).__name__}), retry")
            time.sleep(min(RETRY_BASE_DELAY, 60.0))
    return None


def _poll(video_id: str) -> str | None:
    """Poll /agnesapi jusqu'a completed -> URL video, ou None si echec/timeout."""
    deadline = time.time() + POLL_MAX_WAIT
    last_status = ""
    while time.time() < deadline:
        result = {}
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
            meta = result.get("metadata")
            url = result.get("video_url") or result.get("url")
            if isinstance(data, dict):
                url = url or data.get("video_url") or data.get("url")
            if isinstance(meta, dict):
                url = url or meta.get("url") or meta.get("video_url")
            if url:
                return url
            print(f"   Agnes : tache completee sans URL ({str(result)[:200]})")
            return None
        if status in ("failed", "error", "cancelled", "canceled"):
            print(f"   Agnes : video echouee ({str(result.get('error'))[:150]})")
            return None
        time.sleep(POLL_INTERVAL)
    print("   Agnes : timeout de polling (>25 min)")
    return None


def _download(url: str, out_path: Path) -> Path | None:
    try:
        request = urllib.request.Request(url)
        with urllib.request.urlopen(request, timeout=300) as response, open(out_path, "wb") as handle:
            shutil.copyfileobj(response, handle, length=1 << 20)
        return out_path if out_path.stat().st_size > 10_000 else None
    except Exception as exc:
        print(f"   Agnes : telechargement echoue ({type(exc).__name__})")
        return None


def _submit_25(image_path: Path, prompt: str, size: tuple, duration: int,
               model: str) -> str | None:
    """Protocole 2.5 : mode keyframe (notre image = premiere frame)."""
    width, height = (720, 1280) if size[1] >= size[0] else (1280, 720)
    hosted = upload_image(image_path, width, height)
    first = hosted or _image_to_data_uri(image_path)
    payload = {
        "model": model,
        "prompt": prompt,
        "mode": "keyframe",
        "seconds": _seconds(duration),
        "size": "720P",
        "first_frame": first,
    }
    return _submit(payload, "scene (2.5 keyframe)")


def _submit_20(image_path: Path, prompt: str, size: tuple, duration: int,
               model: str) -> str | None:
    """Protocole v2.0 (secours) : mode ti2vid."""
    num_frames, frame_rate = _frame_config(duration)
    width = 720 if size[1] >= size[0] else 1280
    height = 1280 if size[1] >= size[0] else 720
    payload = {
        "model": model,
        "prompt": prompt,
        "width": width,
        "height": height,
        "num_frames": num_frames,
        "frame_rate": frame_rate,
        "image": _image_to_data_uri(image_path),
        "mode": "ti2vid",
    }
    return _submit(payload, "scene (v2.0 ti2vid)")


def generate_scene_clips(
    image_paths: list,
    out_dir: Path | str,
    prompts: list,
    size: tuple,
    duration: int = 5,
    model: str | None = None,
) -> list:
    """Anime chaque image en vrai clip video IA (i2v gratuit Agnes).

    Renvoie la liste des MP4 (clip_XX.mp4). Lot partiel conserve si au moins
    la moitie des clips reussit, sinon [] (repli avatar procedural).

    Les taches sont soumises l'une apres l'autre (le service les met en file)
    puis toutes pollees/telechargees en parallele : le temps total tend vers
    la duree du clip le plus lent au lieu de la somme des pollings.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not _key():
        return []
    used_model = (model or _used_model()) or DEFAULT_MODEL
    submit = _submit_20 if used_model.startswith("agnes-video-v2") else _submit_25
    # clip deja genere lors d'un run precedent -> reutilise tel quel
    existing = sorted(out_dir.glob("clip_*.mp4"))
    clips: list = list(existing)
    n = min(len(image_paths), len(prompts))
    limit = min(_max_clips(), n)
    start = len(existing)
    if start >= limit:
        return clips
    todo = min(n - start, limit - len(existing))
    jobs: list = []
    for offset in range(todo):
        i = start + offset
        prompt = str(prompts[i]).strip()[:600] or "cinematic subtle motion"
        video_id = submit(Path(image_paths[i]), prompt, size, duration, used_model)
        if video_id:
            jobs.append((i, video_id))
        else:
            print(f"   Agnes : clip {i + 1}/{n} non soumis (scene gardee en mode procedural)")
        time.sleep(2.0)
    if len(clips) + len(jobs) >= limit:
        print(f"   Agnes : plafond de {limit} clips atteint (recycles sur les scenes suivantes)")
    if jobs:
        workers = min(4, len(jobs))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_poll, video_id): i for i, video_id in jobs}
            for future in as_completed(futures):
                i = futures[future]
                url = future.result()
                clip_path = _download(url, out_dir / f"clip_{i + 1:02d}.mp4") if url else None
                if clip_path:
                    clips.append(clip_path)
                    print(f"   Agnes : clip {i + 1}/{n} OK")
                else:
                    print(f"   Agnes : clip {i + 1}/{n} echoue (scene gardee en mode procedural)")
    if not clips:
        return []
    return clips
