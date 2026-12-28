from __future__ import annotations

import math
import random
import re
import shutil
from pathlib import Path

import numpy as np
from moviepy import (
    AudioArrayClip,
    AudioFileClip,
    ColorClip,
    CompositeVideoClip,
    ImageClip,
    VideoClip,
    VideoFileClip,
    vfx,
)

from .audiofx import build_sound_design, master_video_audio
from PIL import Image
from .captions import (
    chunk_words_by_time,
    render_caption_png,
    render_karaoke_variants,
    render_karaoke_variants_blocky,
)
from .images import PALETTES, pick_blocky_motif, render_actor_sprite


def _scene_clip(image_path, size, start, duration, pan_sign, breath_phase=0.0):
    """Scene ANIMEE en continu : camera virtuelle qui accelere/ralentit
    (smoothstep), zoom lent permanent sur toute la duree + respiration.
    Aucune image n'est figee : le cadre bouge du premier au dernier frame."""
    scale = 1.26
    d = max(duration, 0.6)
    clip = (
        ImageClip(str(image_path))
        .resized(scale)
        .with_start(max(start, 0.0))
        .with_duration(d)
    )
    clip = clip.resized(
        lambda t, dur=d, ph=breath_phase: (
            1.0 + 0.055 * min(max(t / dur, 0.0), 1.0)
        )
        * (1.0 + 0.012 * math.sin(2 * math.pi * 0.25 * t + ph))
    )
    margin_x = (size[0] * scale - size[0]) / 2
    margin_y = (size[1] * scale - size[1]) / 2

    def frame(t, mx=margin_x, my=margin_y, dur=d, sign=pan_sign, ph=breath_phase):
        raw = min(max(t / dur, 0.0), 1.0)
        progress = raw * raw * (3 - 2 * raw)
        x = -mx / 2 + sign * mx * (progress - 0.5)
        y = -my / 2 + my * 0.22 * math.sin(2 * math.pi * 0.5 * progress + ph)
        return x, y

    return clip.with_position(frame)


def _fog_drift_clips(size, total, seed=7):
    """Brouillard volumetrique ANIME : volutes floutees qui traversent
    reellement la scene en continu (mouvement interne, pas un panoramique)."""
    from PIL import Image as PILImage
    from PIL import ImageDraw as PILDraw
    from PIL import ImageFilter
    import tempfile

    rng = random.Random(seed)
    width, height = size
    clips = []
    for i in range(10):
        pw = int(width * rng.uniform(0.40, 0.75))
        ph = int(pw * rng.uniform(0.22, 0.40))
        layer = PILImage.new("RGBA", (pw, ph), (0, 0, 0, 0))
        draw = PILDraw.Draw(layer)
        draw.ellipse(
            (int(pw * 0.06), int(ph * 0.22), int(pw * 0.94), int(ph * 0.78)),
            fill=(226, 229, 238, 88),
        )
        layer = layer.filter(ImageFilter.GaussianBlur(max(pw // 5, 14)))
        path = Path(tempfile.gettempdir()) / f"faceless_fog_{i}.png"
        layer.save(path)
        sprite = ImageClip(str(path), transparent=True)
        speed = rng.uniform(0.020, 0.045) * (1 if i % 2 == 0 else -1)
        cx = rng.uniform(0.16, 0.84) * width
        drift = rng.uniform(0.10, 0.17) * width * speed
        y0 = rng.uniform(0.30, 0.88) * height
        amp = rng.uniform(6, 22)
        phase = rng.uniform(0, 6.28)
        clip = (
            sprite.with_duration(total)
            .with_start(0)
            .with_position(
                lambda t, y0=y0, amp=amp, phase=phase, cx=cx, drift=drift,
                pw=pw, ph=ph, w=width: (
                    cx + drift * math.sin(2 * math.pi * speed * t + phase) - pw / 2,
                    y0 + amp * math.sin(2 * math.pi * 0.11 * t + phase) - ph / 2,
                )
            )
            .with_opacity(float(0.10 + 0.08 * rng.random()))
        )
        clips.append(clip)
    return clips


def _ambient_light_clip(size, total):
    """Voile d'ambiance VIVANT : la lumiere generale respire lentement
    (nuages qui passent, lampadaires) — masque recalcule a chaque frame."""
    w, h = size

    def mframe(t):
        v = (
            0.05
            + 0.05 * (0.5 + 0.5 * math.sin(2 * math.pi * 0.07 * t + 1.3))
            + 0.03 * math.sin(2 * math.pi * 0.023 * t)
        )
        return np.full((h, w), min(max(v, 0.0), 1.0), dtype=np.float64)

    dark = ColorClip(size=size, color=(6, 8, 14)).with_duration(total)
    mask = VideoClip(mframe, is_mask=True, duration=total)
    return dark.with_mask(mask).with_start(0)


def _particles(size, total, accent):
    rng = random.Random(3)
    clips = []
    from PIL import Image, ImageDraw, ImageFilter

    radius = max(int(min(size) * 0.005), 3)
    layer = Image.new("RGBA", (radius * 2 + 4, radius * 2 + 4), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.ellipse(
        (2, 2, 2 + radius * 2, 2 + radius * 2),
        fill=(235, 232, 226, 70),
    )
    import tempfile

    tmp = Path(tempfile.gettempdir()) / "faceless_dot.png"
    layer.save(tmp)
    sprite = ImageClip(str(tmp), transparent=True)
    width, height = size
    sprite_w = sprite.size[0]
    for i in range(14):
        phase = rng.uniform(0, 6.28)
        speed = rng.uniform(20, 44)
        x0 = rng.uniform(0.05, 0.95) * width
        amp = rng.uniform(10, 40)
        y0 = rng.uniform(0, 1.0)
        clip = (
            sprite.with_duration(total)
            .with_start(0)
            .with_position(
                lambda t, x0=x0, phase=phase, amp=amp, speed=speed, y0=y0, h=height, sw=sprite_w, w=width: (
                    max(0, min(x0 + amp * math.sin(0.5 + phase + 0.35 * t), w - sw)),
                    (y0 * h - speed * t) % max(h - sw, 1),
                )
            )
            .with_opacity(0.55)
        )
        clips.append(clip)
    big = layer.filter(ImageFilter.GaussianBlur(6))
    big_path = Path(tempfile.gettempdir()) / "faceless_dot_big.png"
    big.save(big_path)
    sprite_big = ImageClip(str(big_path), transparent=True)
    for i in range(6):
        phase = rng.uniform(0, 6.28)
        speed = rng.uniform(10, 22)
        x0 = rng.uniform(0.08, 0.9) * width
        y0 = rng.uniform(0, 1.0)
        clip = (
            sprite_big.with_duration(total)
            .with_start(0)
            .with_position(
                lambda t, x0=x0, phase=phase, speed=speed, y0=y0, h=height, sw=sprite_w, w=width: (
                    max(0, min(x0 + 30 * math.sin(0.3 + phase + 0.25 * t), w - sw)),
                    (y0 * h - speed * t) % max(h - sw, 1),
                )
            )
            .with_opacity(0.4)
        )
        clips.append(clip)
    return clips
    bar_h = 6
    bar = ColorClip(size=(size[0], bar_h), color=accent).with_start(0).with_duration(total)
    bar = bar.resized(lambda t: (max(int(size[0] * t / total), 2), bar_h))
    return bar.with_position((0, 0))


STICKER_STYLES = {"blocky_town", "roblox_cartoon"}

# Codes viraux In This Town : le personnage fait toujours une action (courir,
# dribbler, parler) ; mots-cles de phrase -> action de l'avatar.
MOTION_KEYWORDS = [
    (r"cour|fuit|sprint|course|rapide|vite|derive", "run"),
    (r"ballon|dribble|basket|sport|pratique|entraine", "dribble"),
    (r"dit|dire|expli|demand|repond|r[eé]pond|parle|crie|murmure|compris", "talk"),
]


def _animated_scene_clip(mp4_path: Path, size: tuple, start: float, duration: float,
                         readers: dict | None = None):
    """Clip i2v (MuAPI/Kling) recadre cover a la taille cible et boucle s'il est
    plus court que la scene — la scene entiere BOUGE (codes viraux).

    `readers` partage UN lecteur ffmpeg par fichier de clip : ouvrir 25 lecteurs
    simultanes fait exploser la RAM (un OOM-kill par scene video)."""
    clip = None if readers is None else readers.get(mp4_path)
    if clip is None:
        clip = VideoFileClip(str(mp4_path))
        if readers is not None:
            readers[mp4_path] = clip
    scale = max(size[0] / clip.w, size[1] / clip.h)
    clip = clip.resized(scale)
    x0 = max(0, (clip.w - size[0]) / 2)
    y0 = max(0, (clip.h - size[1]) / 2)
    if clip.w > size[0] or clip.h > size[1]:
        clip = clip.with_effects([
            vfx.Crop(x1=min(clip.w, x0 + size[0]), y1=min(clip.h, y0 + size[1]))
        ])
    if clip.duration < duration:
        clip = clip.with_effects([vfx.Loop(duration=duration)])
    else:
        clip = clip.subclipped(0, duration)
    return clip.with_start(start).with_duration(duration)


def _actor_action(text: str, index: int) -> str:
    lowered = text.lower()
    for pattern, action in MOTION_KEYWORDS:
        if re.search(pattern, lowered):
            return action
    return "walk" if index % 2 == 0 else "talk"


def _actor_clip(sentence_text: str, index: int, duration: float, size: tuple,
                palette: dict, seed: int, t_offset: float, h_ratio: float = 0.36,
                speed_scale: float = 1.0, floor_ratio: float = 0.76,
                dim: float = 1.0, force_action: str | None = None):
    """Overlay VideoClip : l'avatar "moi" anime (marche/course/dribble/gestes)
    traverse la scene, pieds ancrés au sol, pop d'entree, ombre de contact.
    h_ratio/floor_ratio/dim permettent aussi des passants en arriere-plan."""
    action = force_action or _actor_action(sentence_text, index)
    if dim != 1.0:
        palette = {
            k: (tuple(int(c * dim) for c in v)
                if isinstance(v, tuple) and len(v) in (3, 4)
                and all(isinstance(c, (int, float)) for c in v) else v)
            for k, v in palette.items()
        }
    h_px = int(size[1] * h_ratio)
    w_px = int(h_px * 0.95)
    cache = {"t": None, "rgba": None}

    def _draw(t):
        if cache["t"] != t:
            arr = np.asarray(render_actor_sprite(action, t, h_px, palette, seed))
            cache["t"] = t
            cache["rgba"] = arr
        return cache["rgba"]

    def frame(t):
        return _draw(t)[..., :3].copy()

    def mframe(t):
        return _draw(t)[..., 3].astype(np.float64) / 255.0

    clip = VideoClip(frame, duration=duration).with_mask(
        VideoClip(mframe, is_mask=True, duration=duration)
    )
    floor_y = size[1] * floor_ratio
    if action in ("walk", "run"):
        direction = 1 if index % 2 == 0 else -1
        speed = (1.0 if action == "walk" else 1.7) * speed_scale

        def pos(t):
            prog = min(1.0, t * speed / max(duration, 0.1))
            x = (size[0] + w_px) * prog - w_px if direction > 0 else size[0] - (size[0] + w_px) * prog
            return (x, floor_y - h_px + 2 * math.sin(2 * math.pi * 0.8 * t))
    else:
        x0 = size[0] * (0.58 if index % 2 == 0 else 0.16)

        def pos(t):
            return (x0, floor_y - h_px + 3 * math.sin(2 * math.pi * 0.7 * t))

    return clip.with_start(t_offset).with_duration(duration).with_position(pos)
STICKER_POOL = ["???", "!!!", "+1", "?!", "NO WAY", "3H DU MATIN"]


def _sticker_png(text: str, height_ratio: float, rotate: float, accent) -> Image.Image:
    """Sticker style CapCut : gros texte, contour encre, rotation legerement inclinee."""
    from PIL import Image as PILImage
    from PIL import ImageDraw as PILDraw

    font_size = 96
    font = None
    try:
        from .config import FONT_PATH, FONT_PATH_FALLBACK
        from PIL import ImageFont

        for candidate in (FONT_PATH, FONT_PATH_FALLBACK):
            try:
                font = ImageFont.truetype(str(candidate), font_size)
                break
            except Exception:
                continue
    except Exception:
        font = None
    if font is None:
        from PIL import ImageFont

        font = ImageFont.load_default()
    tmp = PILImage.new("RGBA", (10, 10))
    tdraw = PILDraw.Draw(tmp)
    bbox = tdraw.textbbox((0, 0), text, font=font, stroke_width=14)
    tw, th = bbox[2] - bbox[0] + 28, bbox[3] - bbox[1] + 28
    img = PILImage.new("RGBA", (tw, th), (0, 0, 0, 0))
    draw = PILDraw.Draw(img)
    draw.text(
        (14 - bbox[0], 14 - bbox[1]),
        text,
        font=font,
        fill=(255, 255, 255, 255),
        stroke_width=14,
        stroke_fill=(22, 26, 38, 255),
    )
    # petite etoile accent pour les stickers questions
    if "?" in text:
        draw.ellipse((tw - 30, 2, tw - 6, 26), fill=accent + (255,))
    return img.rotate(rotate, expand=True, resample=PILImage.BICUBIC)


def _sticker_clips(sentences, size, tmp_dir, accent, rng):
    """Stickers synchronises : apparaissent au milieu des scenes impaires (hors ouverture)."""

    clips = []
    for i, (start, end, _) in enumerate(sentences):
        if i == 0 or i % 2 == 0:
            continue
        duration = max(end - start, 0.6)
        text = STICKER_POOL[(i // 2) % len(STICKER_POOL)]
        rotate = rng.uniform(-7.0, 7.0)
        png = _sticker_png(text, size[1] * 0.06, rotate, accent)
        png_path = Path(tmp_dir) / f"sticker_{i:02d}.png"
        png.save(png_path)
        w_ratio = png.width / png.height
        h_px = int(size[1] * 0.06)
        w_px = int(h_px * w_ratio)
        pos_x = size[0] * (0.62 if i % 4 == 1 else 0.16)
        base_y = size[1] * (0.13 + 0.02 * (i % 3))
        clip = (
            ImageClip(str(png_path))
            .resized((w_px, h_px))
            .with_start(start + duration * 0.3)
            .with_duration(duration * 0.55)
        )
        d = max(clip.duration, 0.01)
        clip = clip.resized(lambda t, d=d: 1.0 + 0.38 * math.exp(-t / 0.07))
        clip = clip.with_position(
            lambda t, px=pos_x, py=base_y, h=h_px: (
                px - (w_px * (1.0 + 0.38 * math.exp(-t / 0.07)) - w_px) / 2,
                py + 6 * math.sin(2 * math.pi * 0.9 * t),
            )
        )
        clips.append(clip)
    return clips


def _bg_loop_clip(bg_path, size, total):
    """Fond gameplay (technique MoneyPrinter) : boucle, recadre, assombri."""
    clip = VideoFileClip(str(bg_path))
    if clip.duration < total:
        clip = clip.with_effects([vfx.Loop(duration=total + 1.0)])
    clip = clip.with_duration(total)
    scale = max(size[0] / clip.w, size[1] / clip.h)
    clip = clip.resized(scale)
    if clip.w > size[0] or clip.h > size[1]:
        clip = clip.cropped(
            x_center=clip.w / 2,
            y_center=clip.h / 2,
            width=min(size[0], clip.w),
            height=min(size[1], clip.h),
        )
    if clip.size != list(size):
        clip = clip.resized(size)
    clip = clip.with_effects([vfx.MultiplyColor(0.72)])
    return clip.with_start(0).with_duration(total)


def _progress_bar(total, size, accent):
    bar_h = 6
    bar = ColorClip(size=(size[0], bar_h), color=accent).with_start(0).with_duration(total)
    bar = bar.resized(lambda t: (max(int(size[0] * t / total), 2), bar_h))
    return bar.with_position((0, 0))


def _karaoke_clips(words, size, tmp_dir, accent, blocky=False):
    chunks = chunk_words_by_time(words, 3)
    clips = []
    if blocky:
        # sous-titres plus gros sur les reels viraux blocky
        font_size = max(int(min(size) * 0.070), 34)
    else:
        font_size = max(int(min(size) * 0.062), 30)
    top = int(size[1] * (0.66 if size[1] > size[0] else 0.74))
    max_width = int(size[0] * 0.84)
    for chunk_index, chunk in enumerate(chunks):
        if blocky:
            variants = render_karaoke_variants_blocky(chunk["words"], tmp_dir, max_width, font_size)
        else:
            variants = render_karaoke_variants(chunk["words"], tmp_dir, max_width, font_size, accent)
        chunk_words = chunk["words"]
        next_chunk_start = chunks[chunk_index + 1]["start"] if chunk_index + 1 < len(chunks) else None
        for i, (w_start, w_end, _) in enumerate(chunk_words):
            visible_end = w_end
            if i + 1 < len(chunk_words):
                visible_end = max(visible_end, chunk_words[i + 1][0])
            elif next_chunk_start is not None:
                visible_end = max(visible_end, next_chunk_start)
            clip = (
                ImageClip(str(variants[i]), transparent=True)
                .with_start(max(w_start, 0.0))
                .with_duration(max(visible_end - w_start, 0.12))
                .with_position(("center", top))
            )
            clip = clip.resized(lambda t, dur=clip.duration: 1.0 + 0.17 * math.exp(-t / 0.05))
            clip = clip.with_position(
                lambda t, base_top=top: (
                    "center",
                    base_top + 7 * math.sin(2 * math.pi * 0.7 * t),
                )
            )
            clips.append(clip)
    return clips


def _fallback_caption_clips(segments, size, tmp_dir):
    clips = []
    font_size = max(int(min(size) * 0.062), 30)
    top = int(size[1] * (0.66 if size[1] > size[0] else 0.74))
    max_width = int(size[0] * 0.84)
    for i, (start, end, text) in enumerate(segments["captions"]):
        png = render_caption_png(text, tmp_dir / f"cap_{i:03d}.png", max_width, font_size)
        clip = (
            ImageClip(str(png), transparent=True)
            .with_start(max(start, 0.0))
            .with_duration(max(end - start, 0.2))
            .with_position(("center", top))
        )
        clips.append(clip)
    return clips


def _mixed_audio(voice_clip, total, scene_starts, sfx_on, out_dir, music_path=None,
                 breath_starts: list | None = None):
    layers = [voice_clip] if voice_clip is not None else []
    music = None
    if music_path is not None:
        from .music import build_music_layer

        music_file = build_music_layer(music_path, total, Path(out_dir) / "music.wav")
        music = AudioFileClip(str(music_file))
        layers.append(music)
    if not sfx_on and music is not None:
        return _merge_layers(layers, total)
    if not sfx_on:
        return voice_clip
    sfx_path = Path(out_dir) / "sfx.wav"
    build_sound_design(total, scene_starts, sfx_path, breath_starts=breath_starts)
    layers.append(AudioFileClip(str(sfx_path)))
    return _merge_layers(layers, total)


def _merge_layers(layers, total):
    fps = 44100
    arrays = []
    for layer in layers:
        arr = layer.to_soundarray(fps=fps)
        if arr.ndim == 1:
            arr = np.stack([arr, arr], axis=1)
        arrays.append(arr)
    n = max(len(arr) for arr in arrays)
    arrays = [np.pad(arr, ((0, n - len(arr)), (0, 0))) for arr in arrays]
    mixed = np.clip(sum(arrays), -1.0, 1.0)
    return AudioArrayClip(mixed, fps=fps)


def _select_scene_media(index: int, scene_count: int, scene_videos, image_paths):
    """Sélectionne la source d'une scène sans repli silencieux en mode vidéo."""
    if scene_videos is not None:
        if len(scene_videos) != scene_count:
            raise ValueError(
                f"Expected {scene_count} animated scene clips, got {len(scene_videos)}"
            )
        path = Path(scene_videos[index])
        if not path.is_file():
            raise FileNotFoundError(f"Animated scene clip is missing: {path}")
        return "video", path
    if not image_paths:
        raise ValueError("At least one image is required when no animated scene clips are provided")
    return "image", Path(image_paths[index % len(image_paths)])


def render_video(
    voice_path: str | Path,
    segments: dict,
    image_paths: list,
    size: tuple,
    out_path: str | Path,
    captions_on: bool = True,
    style: str = "dark_cinematic",
    sfx_on: bool = True,
    music_path: str | Path | None = None,
    bg_video: str | Path | None = None,
    huss_on: bool = False,
    scene_videos: list | None = None,
) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    accent = PALETTES.get(style, PALETTES["dark_cinematic"])["accent"]

    if voice_path:
        audio = AudioFileClip(str(voice_path))
        total = float(audio.duration)
    else:
        total = float(segments["sentences"][-1][1]) if segments.get("sentences") else 8.0
    sentences = segments["sentences"]
    if not sentences:
        sentences = [(0.0, total, "")]

    scene_readers: dict = {}
    if scene_videos is not None and len(scene_videos) != len(sentences):
        raise ValueError(
            f"Expected {len(sentences)} Blender clips for {len(sentences)} scenes, "
            f"got {len(scene_videos)}"
        )
    if scene_videos is None and not image_paths:
        raise ValueError("No scene images or animated clips were provided")
    caption_dir = out_path.parent / "tmp_captions"
    shutil.rmtree(caption_dir, ignore_errors=True)
    caption_dir.mkdir(parents=True, exist_ok=True)

    starts = [max(s[0], 0.0) for s in sentences]
    layers = []
    if bg_video:
        layers.append(_bg_loop_clip(bg_video, size, total))
    for i, (start, end, _) in enumerate(sentences):
        if bg_video:
            break
        scene_start = starts[i]
        scene_end = starts[i + 1] if i + 1 < len(sentences) else total
        duration = max(scene_end - scene_start, 0.6)
        media_kind, media_path = _select_scene_media(
            i, len(sentences), scene_videos, image_paths
        )
        if media_kind == "video":
            clip = _animated_scene_clip(media_path, size, scene_start, duration,
                                        readers=scene_readers)
        else:
            clip = _scene_clip(
                media_path,
                size,
                scene_start,
                duration,
                pan_sign=1 if i % 2 == 0 else -1,
                breath_phase=0.9 * i,
            )
        if i == 0:
            d0 = max(clip.duration, 0.01)
            clip = clip.resized(lambda t, d0=d0: 1.0 + 0.22 * math.exp(-t / 0.35))
        elif i > 0:
            # transitions fondues LONGUES partout : plus aucune coupure seche,
            # la video est un flot continu (pas un diaporama)
            clip = clip.with_effects([vfx.CrossFadeIn(0.5)])
        layers.append(clip)

    if not bg_video and scene_videos is None:
        layers += _particles(size, total, accent)
        # vie permanente de l'image : brouillard qui traverse + lumiere qui respire
        layers += _fog_drift_clips(size, total, seed=17 + (len(sentences) % 5))
        layers.append(_ambient_light_clip(size, total))

    if style in STICKER_STYLES and not bg_video and scene_videos is None:
        rng_stickers = random.Random(f"stickers-{out_path}")
        layers += _sticker_clips(sentences, size, caption_dir, accent, rng_stickers)
        # avatar "moi" anime dans chaque scene (sauf gros plan visage) — codes viraux
        rng_actors = random.Random(f"actors-{out_path}")
        palette_style = PALETTES.get(style, PALETTES["dark_cinematic"])
        for i, (start, end, text) in enumerate(sentences):
            if pick_blocky_motif(text, i + 1, rng_actors) == "blocky_face":
                continue
            scene_start = max(start, 0.0)
            scene_end = starts[i + 1] if i + 1 < len(sentences) else total
            dur = max(scene_end - scene_start, 0.6)
            # passant en arriere-plan (plus petit, plus haut, plus lent, assombri)
            if i % 2 == 0:
                seed_crowd = random.Random(f"crowd-{out_path}-{i}").randint(0, 2**31)
                layers.append(
                    _actor_clip(text, i + 1, dur, size, palette_style,
                                seed_crowd, scene_start, h_ratio=0.20,
                                speed_scale=0.55, floor_ratio=0.66, dim=0.55,
                                force_action="walk")
                )
            seed_actors = random.Random(f"avatar-{out_path}-{i}").randint(0, 2**31)
            layers.append(
                _actor_clip(text, i, dur, size, palette_style,
                            seed_actors, scene_start)
            )

    if captions_on:
        words = segments.get("caption_words")
        if words:
            layers += _karaoke_clips(words, size, caption_dir, accent, blocky=style in STICKER_STYLES)
        elif segments["captions"]:
            layers += _fallback_caption_clips(segments, size, caption_dir)

    layers.append(_progress_bar(total, size, accent))

    mixed = _mixed_audio(
        audio if voice_path else None, total, [s for s in starts], sfx_on, out_path.parent, music_path,
        breath_starts=[s for s in starts[1:]] if huss_on else None,
    )
    final = CompositeVideoClip(layers, size=size).with_duration(total).with_audio(mixed)
    final = final.with_effects([vfx.FadeIn(0.4), vfx.FadeOut(0.7)])
    final.write_videofile(
        str(out_path),
        fps=24,
        codec="libx264",
        audio_codec="aac",
        audio_bitrate="192k",
        preset="medium",
        threads=2,
        logger=None,
    )
    final.close()
    for reader in scene_readers.values():
        try:
            reader.close()
        except Exception:  # noqa: BLE001
            pass
    if voice_path:
        audio.close()
        if mixed is not audio:
            mixed.close()
    elif mixed is not None:
        mixed.close()
    # mastering type TikTok : -14 LUFS / -2 dBTP (standard mesure sur les reels viraux)
    try:
        master_video_audio(out_path)
    except Exception:
        pass
    shutil.rmtree(caption_dir, ignore_errors=True)
    music_file = out_path.parent / "music.wav"
    music_file.unlink(missing_ok=True)
    return out_path
