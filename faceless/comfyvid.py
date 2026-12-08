"""Connecteur ComfyUI i2v — clips video IA 100 % locaux (gratuits, sans cle).

Le serveur ComfyUI (COMFY_URL, defaut 127.0.0.1:8188) doit exposer un
checkpoint image-to-video. Defaut : LTX-Video via les noeuds natifs
(LTXVImgToVideo / LTXVConditioning / LTXVScheduler / LTXVSampler), models a
deposer dans ComfyUI/models/checkpoints (voir README, section ComfyUI).

Surcharge totale possible : COMFY_I2V_WORKFLOW pointe vers un JSON exporte
depuis l'interface ComfyUI ("Enregistrer (format API)") dans lequel les
jetons {{PROMPT}}, {{NEGATIVE}}, {{IMAGE}}, {{SEED}}, {{WIDTH}}, {{HEIGHT}} et
{{FRAMES}} sont remplaces a l'execution ; COMFY_I2V_OUTPUT_NODE designe le
noeud de sortie (auto-detecte s'il n'est pas defini).

Graceful degradation : sans serveur ou en cas d'echec, generate_scene_clips
renvoie [] — le pipeline continue avec MuAPI / Agnes / avatar procedural.
"""
from __future__ import annotations

import json
import os
import random
import shutil
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from .config import env
from .imggen import comfy_available


def comfy_url(url: str | None = None) -> str:
    from .imggen import DEFAULT_COMFY_URL

    return (url or env("COMFY_URL") or os.environ.get("COMFY_URL")
            or DEFAULT_COMFY_URL).rstrip("/")

DEFAULT_CHECKPOINT = "ltx-video-2b-v0.9.safetensors"
NEGATIVE = ("worst quality, blurry, jpeg artifacts, watermark, text, logo, "
            "deformed, distorted")
FRAME_RATE = 25
MAX_FRAMES = 257          # 8n+1 — borne LTX prudente pour GPU grand public
POLL_MAX_ATTEMPTS = 240   # x 2.5 s = 10 min max par clip (queue locale incluse)


def _frames_for(duration: int, frame_rate: int = FRAME_RATE) -> int:
    """(8n+1) frames le plus proche de la duree cible, plafonne a MAX_FRAMES."""
    target = int(max(1, duration) * frame_rate)
    return min(max(9, round(target / 8) * 8 + 1), MAX_FRAMES)


def _checkpoint() -> str:
    return (env("COMFY_I2V_CHECKPOINT") or os.environ.get("COMFY_I2V_CHECKPOINT")
            or DEFAULT_CHECKPOINT).strip()


def _workflow_path() -> str:
    return (env("COMFY_I2V_WORKFLOW") or os.environ.get("COMFY_I2V_WORKFLOW") or "").strip()


def _output_node_id() -> str:
    return (env("COMFY_I2V_OUTPUT_NODE") or os.environ.get("COMFY_I2V_OUTPUT_NODE") or "").strip()


def _default_workflow(prompt: str, image_name: str, width: int, height: int,
                      frames: int, seed: int) -> dict:
    checkpoint = _checkpoint()
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoint}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": NEGATIVE, "clip": ["1", 1]}},
        "4": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "5": {"class_type": "LTXVImgToVideo", "inputs": {
            "positive": ["2", 0], "negative": ["3", 0], "vae": ["1", 2],
            "image": ["4", 0], "width": width, "height": height,
            "length": frames, "batch_size": 1, "strength": 1.0}},
        "6": {"class_type": "LTXVConditioning", "inputs": {
            "frame_rate": FRAME_RATE, "positive": ["5", 0], "negative": ["5", 1]}},
        "7": {"class_type": "LTXVScheduler", "inputs": {
            "steps": 8, "max_shift": 2.05, "base_shift": 0.95,
            "stretch": True, "terminal": 0.1, "latent": ["5", 2]}},
        "8": {"class_type": "LTXVSampler", "inputs": {
            "steps": 8, "cfg": 3.0, "sampler_name": "flash",
            "denoise_strength": 1.0, "seed": seed, "model": ["1", 0],
            "positive": ["6", 0], "negative": ["6", 1], "latent": ["5", 2],
            "scheduler": ["7", 0]}},
        "9": {"class_type": "CreateVideo", "inputs": {"images": ["8", 1], "fps": FRAME_RATE}},
        "10": {"class_type": "SaveVideo", "inputs": {"video": ["9", 0], "filename_prefix": "faceless_i2v"}},
    }


def _custom_workflow(prompt: str, image_name: str, width: int, height: int,
                     frames: int, seed: int) -> dict:
    path = Path(_workflow_path())
    template = path.read_text(encoding="utf-8")
    for token, value in {
        "{{PROMPT}}": prompt,
        "{{NEGATIVE}}": NEGATIVE,
        "{{IMAGE}}": image_name,
        "{{SEED}}": str(seed),
        "{{WIDTH}}": str(width),
        "{{HEIGHT}}": str(height),
        "{{FRAMES}}": str(frames),
    }.items():
        template = template.replace(token, value)
    return json.loads(template)


def _build_workflow(prompt: str, image_name: str, width: int, height: int,
                    frames: int, seed: int) -> dict:
    if _workflow_path():
        return _custom_workflow(prompt, image_name, width, height, frames, seed)
    return _default_workflow(prompt, image_name, width, height, frames, seed)


def _find_output(workflow: dict, history_entry: dict) -> dict | None:
    """Nom de fichier video produit par le noeud de sortie (SaveVideo etc.)."""
    outputs = history_entry.get("outputs", {}) if isinstance(history_entry, dict) else {}
    videos: list = []
    fallbacks: list = []
    for node_id, node_output in outputs.items():
        if _output_node_id() and node_id != _output_node_id():
            continue
        for value in (node_output or {}).values():
            if not isinstance(value, list):
                continue
            for item in value:
                if isinstance(item, dict) and item.get("filename"):
                    name = str(item["filename"])
                    (videos if name.lower().endswith((".mp4", ".webm")) else fallbacks).append(item)
    if videos:
        return videos[0]
    return fallbacks[0] if fallbacks else None


def _upload_image(url: str, image_path: Path) -> str | None:
    """POST multipart /upload/image -> nom de fichier utilisable par LoadImage."""
    boundary = f"----faceless{uuid.uuid4().hex}"
    body = bytearray()
    body.extend(f"--{boundary}\r\n".encode())
    body.extend(
        f'Content-Disposition: form-data; name="image"; filename="{image_path.name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n".encode()
    )
    body.extend(image_path.read_bytes())
    body.extend(f"\r\n--{boundary}\r\n".encode())
    body.extend(b'Content-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n')
    body.extend(f'--{boundary}--\r\n'.encode())
    request = urllib.request.Request(
        f"{url}/upload/image",
        data=bytes(body),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        result = json.loads(response.read())
    name = result.get("name")
    subfolder = result.get("subfolder", "")
    return f"{subfolder}/{name}" if subfolder and name else name


def _queue_prompt(url: str, workflow: dict) -> str | None:
    payload = json.dumps({"prompt": workflow}).encode("utf-8")
    request = urllib.request.Request(
        f"{url}/prompt", data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read()).get("prompt_id")


def _poll(url: str, prompt_id: str, workflow: dict) -> dict | None:
    for _ in range(POLL_MAX_ATTEMPTS):
        try:
            with urllib.request.urlopen(f"{url}/history/{prompt_id}", timeout=15) as response:
                history = json.loads(response.read())
            entry = history.get(prompt_id, {})
            output = _find_output(workflow, entry)
            if output:
                return output
            if entry.get("status", {}).get("status_str") == "error":
                return None
        except Exception:
            pass
        time.sleep(2.5)
    return None


def _download(url: str, file_info: dict, dest: Path) -> Path | None:
    try:
        params = urllib.parse.urlencode({
            "filename": file_info["filename"],
            "subfolder": file_info.get("subfolder", ""),
            "type": file_info.get("type", "output"),
        })
        with urllib.request.urlopen(f"{url}/view?{params}", timeout=300) as response, open(dest, "wb") as handle:
            shutil.copyfileobj(response, handle, length=1 << 20)
        return dest if dest.stat().st_size > 10_000 else None
    except Exception:
        return None


def generate_scene_clips(
    image_paths: list,
    out_dir: str | Path,
    prompts: list,
    size: tuple,
    duration: int = 5,
    url: str | None = None,
) -> list:
    """Anime chaque image en clip video IA via le ComfyUI local (gratuit).

    Renvoie la liste des MP4 (clip_XX.mp4), ou [] si echec — l'appelant
    retombe alors sur le moteur suivant / l'avatar procedural.
    """
    base_url = comfy_url(url)
    if not comfy_available(base_url):
        return []
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    existing = sorted(out_dir.glob("clip_*.mp4"))
    clips: list = list(existing)
    n = min(len(image_paths), len(prompts))
    start = len(existing)
    if start >= n:
        return clips
    width = max(512, (size[0] // 64) * 64)
    height = max(512, (size[1] // 64) * 64)
    frames = _frames_for(duration)
    for i in range(start, n):
        prompt = str(prompts[i]).strip()[:600] or "cinematic subtle motion"
        clip_path = None
        try:
            image_name = _upload_image(base_url, Path(image_paths[i]))
            if image_name:
                seed = random.randint(0, 2**31 - 1)
                workflow = _build_workflow(prompt, image_name, width, height, frames, seed)
                prompt_id = _queue_prompt(base_url, workflow)
                if prompt_id:
                    file_info = _poll(base_url, prompt_id, workflow)
                    if file_info:
                        clip_path = _download(base_url, file_info, out_dir / f"clip_{i + 1:02d}.mp4")
        except Exception as exc:  # noqa: BLE001 — repli silencieux voulu
            print(f"   ComfyUI i2v : erreur scene {i + 1} ({type(exc).__name__})")
        if clip_path:
            clips.append(clip_path)
            print(f"   ComfyUI i2v : clip {i + 1}/{n} OK (local)")
        else:
            print(f"   ComfyUI i2v : clip {i + 1}/{n} echoue (moteur suivant)")
    return clips
