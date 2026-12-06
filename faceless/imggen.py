from __future__ import annotations

import json
import random
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .config import env

DEFAULT_COMFY_URL = "http://127.0.0.1:8188"
DEFAULT_CHECKPOINT = "dreamshaperXL_lightning.safetensors"
NEGATIVE = ("blurry, low quality, deformed, watermark, text, realistic photo, "
            "dark horror, grainy")


def comfy_available(url: str = DEFAULT_COMFY_URL) -> bool:
    try:
        with urllib.request.urlopen(f"{url.rstrip('/')}/system_stats", timeout=3):
            return True
    except Exception:
        return False


def _workflow(prompt: str, checkpoint: str, width: int, height: int, seed: int) -> dict:
    return {
        "3": {"class_type": "KSampler", "inputs": {
            "seed": seed, "steps": 20, "cfg": 6.5, "sampler_name": "dpmpp_2m",
            "scheduler": "karras", "denoise": 1.0,
            "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0],
            "latent_image": ["5", 0]}},
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoint}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": NEGATIVE, "clip": ["4", 1]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "faceless", "images": ["8", 0]}},
    }


def generate_images(
    prompts: list,
    out_dir: str | Path,
    size: tuple,
    url: str = DEFAULT_COMFY_URL,
    checkpoint: str = DEFAULT_CHECKPOINT,
    style_suffix: str = "",
) -> list | None:
    """Génère une image par prompt via un serveur ComfyUI local.

    Retourne la liste des fichiers générés, ou None si le serveur est absent
    ou en cas d'échec — l'appelant retombe alors sur les placeholders procéduraux.
    """
    url = (url or env("COMFY_URL", DEFAULT_COMFY_URL)).rstrip("/")
    checkpoint = checkpoint or env("COMFY_CHECKPOINT", DEFAULT_CHECKPOINT)
    if not comfy_available(url):
        return None
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    width = max(512, (size[0] // 64) * 64)
    height = max(512, (size[1] // 64) * 64)

    generated = []
    try:
        for index, prompt in enumerate(prompts, start=1):
            seed = random.randint(0, 2**31 - 1)
            payload = json.dumps({
                "prompt": _workflow(f"{prompt} {style_suffix}".strip(), checkpoint,
                                    width, height, seed)
            }).encode("utf-8")
            request = urllib.request.Request(f"{url}/prompt", data=payload,
                                             headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=30) as response:
                prompt_id = json.loads(response.read())["prompt_id"]

            filename = None
            for _ in range(120):
                with urllib.request.urlopen(f"{url}/history/{prompt_id}", timeout=10) as response:
                    history = json.loads(response.read())
                entry = history.get(prompt_id, {})
                outputs = entry.get("outputs", {})
                for node_output in outputs.values():
                    for image in node_output.get("images", []):
                        filename = image
                        break
                    if filename:
                        break
                if filename or entry.get("status", {}).get("status_str") == "error":
                    break
                time.sleep(1.5)
            if not filename:
                return None

            params = urllib.parse.urlencode({
                "filename": filename["filename"],
                "subfolder": filename.get("subfolder", ""),
                "type": filename.get("type", "output"),
            })
            with urllib.request.urlopen(f"{url}/view?{params}", timeout=60) as response:
                (out_dir / f"{index:02d}.png").write_bytes(response.read())
            generated.append(out_dir / f"{index:02d}.png")
        return generated
    except Exception:
        return None
