"""Lightweight visual QA metrics for rendered videos.

These are objective proxies, not an AI judge: motion score measures frame
change, not whether the movement is semantically correct or attractive.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np


def audit_motion(video_path: str | Path, samples: int = 12, max_width: int = 160) -> dict:
    from moviepy import VideoFileClip

    path = Path(video_path)
    if not path.is_file():
        raise FileNotFoundError(path)
    if samples < 2:
        raise ValueError("samples must be >= 2")
    frames = []
    with VideoFileClip(str(path)) as clip:
        duration = float(clip.duration or 0)
        if duration <= 0:
            raise ValueError("video has no duration")
        times = np.linspace(0, max(0, duration - 1 / max(float(clip.fps or 24), 1)), samples)
        for t in times:
            frame = clip.get_frame(float(t))
            # Small grayscale frames keep this check cheap on 8 GB systems.
            from PIL import Image
            image = Image.fromarray(frame).convert("L")
            h = max(1, round(image.height * max_width / image.width))
            image = image.resize((max_width, h))
            frames.append(np.asarray(image, dtype=np.float32) / 255.0)

    diffs = [float(np.mean(np.abs(frames[i] - frames[i - 1]))) for i in range(1, len(frames))]
    motion_mean = float(np.mean(diffs)) if diffs else 0.0
    static_ratio = sum(value < 0.002 for value in diffs) / max(len(diffs), 1)
    brightness = [float(frame.mean()) for frame in frames]
    contrast = [float(frame.std()) for frame in frames]
    issues = []
    if static_ratio > 0.5:
        issues.append("plus de la moitié des intervalles échantillonnés semblent statiques")
    if min(brightness) < 0.025:
        issues.append("au moins une frame est presque noire")
    if min(contrast) < 0.025:
        issues.append("au moins une frame manque fortement de contraste")
    # Heuristic band only: a tiny score can indicate a slideshow/static frame;
    # very large changes may indicate cuts/flashes. It is not a quality grade.
    motion_proxy = min(1.0, motion_mean / 0.08)
    return {
        "file": str(path),
        "duration_seconds": round(duration, 3),
        "samples": len(frames),
        "mean_frame_difference": round(motion_mean, 5),
        "motion_proxy_0_1": round(motion_proxy, 3),
        "static_interval_ratio": round(static_ratio, 3),
        "mean_brightness": round(float(np.mean(brightness)), 3),
        "mean_contrast": round(float(np.mean(contrast)), 3),
        "issues": issues,
        "interpretation": "Heuristique de mouvement uniquement ; ne mesure ni la cohérence du personnage ni la qualité artistique.",
    }


def audit_directory(directory: str | Path, samples: int = 12) -> dict:
    root = Path(directory)
    videos = sorted(root.glob("*.mp4"))
    return {
        "directory": str(root),
        "videos": [audit_motion(path, samples=samples) for path in videos],
    }


def write_report(directory: str | Path, output: str | Path | None = None, samples: int = 12) -> Path:
    report = audit_directory(directory, samples)
    target = Path(output) if output else Path(directory) / "visual_qc.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target
