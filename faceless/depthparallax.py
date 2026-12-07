"""Moteur de scene 2.5D — parallaxe par profondeur REELLE (levier anti-diaporama).

Inspirations open source :
  - Depth-Anything-V2 (depth-anything/Depth-Anything-V2-Small-hf, Apache-2.0)
  - sniklaus/3d-ken-burns (warp inverse par carte de profondeur)

Principe : chaque image de scene passe dans un estimateur de profondeur
(local, CPU, gratuit) puis est re-rendue image par image via un warp inverse
ou les pixels proches bougent plus que les pixels lointains. Resultat : une
veritable sensation de volume et de camera libre au lieu d'un simple
panoramique Ken Burns sur une image plate.

Graceful degradation : si transformers/torch sont absents ou si le modele
ne telecharge pas, generate_scene_clips renvoie [] — le pipeline continue
avec le moteur procedural. Jamais de crash.

Contrat identique aux autres moteurs (agnes, muapi, comfyvid) :
  generate_scene_clips(image_paths, out_dir, prompts, size, duration) -> list[Path]
"""
import os
from pathlib import Path

import numpy as np

DEPTH_MODEL = "depth-anything/Depth-Anything-V2-Small-hf"

_depth_pipe = None
_depth_failed = False


def available() -> bool:
    """True si torch + transformers sont importables (le modele se telecharge au 1er appel)."""
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
        return True
    except ImportError:
        return False


def _pipeline():
    global _depth_pipe, _depth_failed
    if _depth_pipe is not None:
        return _depth_pipe
    if _depth_failed:
        return None
    try:
        from transformers import pipeline as hf_pipeline
        _depth_pipe = hf_pipeline("depth-estimation", model=DEPTH_MODEL)
    except Exception as exc:
        print(f"   Parallaxe 2.5D : profondeur indisponible ({exc}) -> moteur procedural")
        _depth_failed = True
        return None
    return _depth_pipe


def depth_map(image_path, size: tuple) -> np.ndarray | None:
    """Carte de profondeur normalisee 0..1 (1 = proche), redimensionnee a `size`."""
    pipe = _pipeline()
    if pipe is None:
        return None
    try:
        result = pipe(str(image_path))
    except Exception as exc:
        print(f"   Parallaxe 2.5D : profondeur echouee sur {Path(image_path).name} ({exc})")
        return None
    depth = np.asarray(result["depth"], dtype=np.float32)
    lo, hi = float(depth.min()), float(depth.max())
    if hi - lo > 1e-6:
        depth = (depth - lo) / (hi - lo)
    else:
        depth = np.full_like(depth, 0.5)
    from PIL import Image as PILImage
    depth = np.asarray(
        PILImage.fromarray((depth * 255).astype(np.uint8)).resize(size, PILImage.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    return depth


def _bilinear(img: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """Echantillonnage bilineaire vectorise de `img` (H,W,C) aux coordonnees xs, ys (bord repete)."""
    h, w = img.shape[:2]
    x0 = np.clip(np.floor(xs).astype(np.int32), 0, w - 1)
    y0 = np.clip(np.floor(ys).astype(np.int32), 0, h - 1)
    x1 = np.clip(x0 + 1, 0, w - 1)
    y1 = np.clip(y0 + 1, 0, h - 1)
    fx = np.clip(xs - x0, 0.0, 1.0)[..., None]
    fy = np.clip(ys - y0, 0.0, 1.0)[..., None]
    top = img[y0, x0] * (1 - fx) + img[y0, x1] * fx
    bot = img[y1, x0] * (1 - fx) + img[y1, x1] * fx
    return top * (1 - fy) + bot * fy


def warp_frame(img: np.ndarray, depth: np.ndarray, offset_x: float, offset_y: float,
               zoom: float = 1.0) -> np.ndarray:
    """Warp inverse d'une frame : les pixels proches (depth~1) bougent de
    `offset`, les lointains restent fixes. Zoom lent autour du centre."""
    h, w = depth.shape[:2]
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    xs = np.arange(w, dtype=np.float32)[None, :].repeat(h, axis=0)
    ys = np.arange(h, dtype=np.float32)[:, None].repeat(w, axis=1)
    src_x = cx + (xs - cx) / max(zoom, 1e-3) + offset_x * depth
    src_y = cy + (ys - cy) / max(zoom, 1e-3) + offset_y * depth
    return _bilinear(img, src_x, src_y)


def _motion(progress: float, amplitude: float, seed_sign: int) -> tuple:
    """Trajectoire camera : balayage smoothstep + respiration verticale."""
    p = min(max(progress, 0.0), 1.0)
    smooth = p * p * (3 - 2 * p)
    ox = seed_sign * amplitude * (smooth - 0.5)
    oy = amplitude * 0.35 * np.sin(2 * np.pi * 0.5 * smooth)
    zoom = 1.0 + 0.05 * smooth
    return ox, oy, zoom


def parallax_frames(image_path, size: tuple, n_frames: int, amplitude: float,
                    seed_sign: int = 1) -> list | None:
    """Rend les frames parallaxe d'une scene. None si la profondeur echoue."""
    from PIL import Image
    img = np.asarray(Image.open(image_path).convert("RGB").resize(size, Image.LANCZOS))
    depth = depth_map(image_path, size)
    if depth is None:
        return None
    frames = []
    for i in range(n_frames):
        ox, oy, zoom = _motion(i / max(n_frames - 1, 1), amplitude, seed_sign)
        frames.append(np.clip(warp_frame(img, depth, ox, oy, zoom), 0, 255).astype(np.uint8))
    return frames


def _fps() -> int:
    try:
        return max(8, min(30, int(os.environ.get("PARALLAX_FPS", "24"))))
    except ValueError:
        return 24


def _amplitude(size: tuple) -> float:
    try:
        ratio = float(os.environ.get("PARALLAX_AMPLITUDE", "0.03"))
    except ValueError:
        ratio = 0.03
    return size[0] * max(0.005, min(ratio, 0.12))


def generate_scene_clips(
    image_paths: list,
    out_dir: Path | str,
    prompts: list,
    size: tuple,
    duration: int = 5,
) -> list:
    """Anime chaque scene en clip 2.5D parallaxe (profondeur reelle, local, gratuit).

    Meme contrat que agnes/muapi/comfyvid : renvoie clip_XX.mp4, [] si echec.
    Les prompts sont ignores (le mouvement vient de la profondeur, pas d'un i2v).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if not available():
        return []
    n = min(len(image_paths), len(prompts))
    if n == 0:
        return []
    fps = _fps()
    amplitude = _amplitude(size)
    clips = []
    for i in range(n):
        clip_path = out_dir / f"clip_{i + 1:02d}.mp4"
        if clip_path.exists():
            clips.append(clip_path)
            continue
        frames = parallax_frames(image_paths[i], size, int(duration * fps), amplitude,
                                 seed_sign=1 if i % 2 == 0 else -1)
        if not frames:
            return clips if clips else []
        from moviepy import ImageSequenceClip
        try:
            seq = ImageSequenceClip(frames, fps=fps)
            seq.write_videofile(str(clip_path), codec="libx264", audio=False,
                                ffmpeg_params=["-pix_fmt", "yuv420p", "-preset", "fast"],
                                logger=None)
        except Exception as exc:
            print(f"   Parallaxe 2.5D : encodage clip {i + 1}/{n} echoue ({exc})")
            if clips:
                break
            return []
        clips.append(clip_path)
        print(f"   Parallaxe 2.5D : clip {i + 1}/{n} OK")
    return clips
