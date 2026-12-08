"""Lissage opt-in : interpolation de frames via ffmpeg minterpolate (levier 5).

Alternative 100% locale aux modeles RIFE/SeedVR2 (qui exigent un GPU) :
ffmpeg minterpolate (mi_mode=mci) interpole des frames intermediaires pour
supprimer la sensation de diaporama sur un rendu 24 fps.

Opt-in uniquement (env SMOOTH_FPS=30 par exemple) : le rendu par defaut reste
24 fps, gate par le QC. fps >= 23 reste valide pour videoqc.
"""
import os
import subprocess
from pathlib import Path


def _fps() -> int:
    try:
        return int(os.environ.get("SMOOTH_FPS", "0"))
    except ValueError:
        return 0


def smooth_video(video_path, target_fps: int | None = None) -> Path | None:
    """Interpole `video_path` vers `target_fps` (defaut SMOOTH_FPS). Renvoie le
    chemin ecrase en place, ou None si ffmpeg indisponible / fps invalide."""
    fps = int(target_fps or _fps())
    if fps < 24:
        return None
    src = Path(video_path)
    if not src.exists():
        return None
    import imageio_ffmpeg
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    tmp = src.with_name(src.stem + f"_smooth{fps}.mp4")
    cmd = [
        ffmpeg, "-y", "-loglevel", "error", "-i", str(src),
        "-vf", f"minterpolate=fps={fps}:mi_mode=mci:mc_mode=aobmc:vsbmc=1",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-an", str(tmp),
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except (subprocess.CalledProcessError, OSError) as exc:
        print(f"   Lissage {fps} fps : echec ffmpeg ({exc})")
        tmp.unlink(missing_ok=True)
        return None
    tmp.replace(src)
    return src


def smooth_all(paths: list) -> list:
    """Lisse chaque video si SMOOTH_FPS est defini (>0). Renvoie les chemins traites."""
    fps = _fps()
    if fps <= 0:
        return []
    done = []
    for p in paths:
        if smooth_video(p, fps):
            done.append(Path(p))
            print(f"   Lissage {fps} fps : {Path(p).name}")
    return done
