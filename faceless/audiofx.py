from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 44100


def _write_wav(path: Path, stereo: np.ndarray, sr: int = SR) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(stereo, -1.0, 1.0)
    pcm = (clipped * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(2)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sr)
        wav_file.writeframes(pcm.tobytes())
    return path


def _brown_noise(n: int, rng: np.random.Generator) -> np.ndarray:
    white = rng.normal(0, 1, n)
    brown = np.cumsum(white)
    brown -= brown[0]
    t = np.arange(n)
    brown -= brown[0] + (brown[-1] - brown[0]) * t / max(n - 1, 1)
    peak = np.max(np.abs(brown)) or 1.0
    return brown / peak


def _whoosh(duration: float, rng: np.random.Generator) -> np.ndarray:
    n = int(duration * SR)
    t = np.arange(n) / SR
    noise = _brown_noise(n, rng)
    envelope = np.sin(np.pi * t / duration) ** 1.6
    sweep = np.sin(2 * np.pi * (180 + 320 * t / duration) * t)
    return (noise * 0.75 + sweep * 0.25) * envelope


def _boom(duration: float = 1.0) -> np.ndarray:
    n = int(duration * SR)
    t = np.arange(n) / SR
    envelope = np.exp(-t * 4.5)
    low = np.sin(2 * np.pi * 46 * t) + 0.5 * np.sin(2 * np.pi * 92 * t)
    rumble = _brown_noise(n, np.random.default_rng(7)) * 0.25
    return (low * 0.8 + rumble) * envelope


def _huss_breath(rng) -> np.ndarray:
    """Souffle 'huss huss huss' : 3 bouffees de bruit passe-bande, expire fort.
    Signature sonore du format viral In This Town."""
    pieces = []
    for k in range(3):
        dur = 0.13 + 0.01 * k
        m = int(dur * SR)
        tt = np.arange(m) / SR
        env = np.sin(np.pi * tt / dur) ** 1.5
        noise = rng.standard_normal(m)
        # passe-bande grossier : difference + moyenne glissante
        noise = np.convolve(noise, np.ones(6) / 6, mode="same")
        noise = np.diff(noise, prepend=0.0)
        piece = noise * env
        pieces.append(piece)
        if k < 2:
            pieces.append(np.zeros(int(0.07 * SR)))
    return np.concatenate(pieces).astype(np.float32)


def build_sound_design(total: float, scene_starts: list, out_path: Path, seed: int = 11,
                       breath_starts: list | None = None) -> Path:
    rng = np.random.default_rng(seed)
    n = int(total * SR)
    t = np.arange(n) / SR

    amb = _brown_noise(n, rng) * (0.55 + 0.45 * np.sin(2 * np.pi * 0.07 * t + 1.0))
    drone = 0.5 * np.sin(2 * np.pi * 55.0 * t) + 0.3 * np.sin(2 * np.pi * 110.7 * t)
    track = amb * 0.30 + drone * 0.05

    stereo = np.zeros((n, 2), dtype=np.float32)
    stereo[:, 0] = track
    stereo[:, 1] = np.roll(track, 90)

    def add(sample: np.ndarray, at: float, gain: float) -> None:
        start = int(at * SR)
        end = min(start + len(sample), n)
        if start < 0 or end <= start:
            return
        piece = sample[: end - start] * gain
        stereo[start:end, 0] += piece
        stereo[start:end, 1] += piece

    whoosh = _whoosh(0.45, rng)
    for scene_start in scene_starts:
        if scene_start > 0.8:
            add(whoosh, scene_start - 0.35, 0.16)

    if breath_starts:
        huss = _huss_breath(rng)
        for scene_start in breath_starts:
            if 0.8 < scene_start < total - 2.0:
                add(huss, scene_start + 0.10, 0.22)

    add(_boom(1.1), 0.05, 0.34)
    if total > 8:
        add(_boom(0.9), total - 1.4, 0.26)

    peak = np.max(np.abs(stereo)) or 1.0
    stereo = stereo * (0.55 / peak)
    return _write_wav(Path(out_path), stereo)


def _ffmpeg() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def _measure_loudness(video_path: Path, lufs: float, tp: float) -> dict | None:
    """Passe 1 du loudnorm deux passes : renvoie les mesures du flux audio."""
    import json
    import re
    import subprocess

    cmd = [
        _ffmpeg(), "-hide_banner", "-nostats", "-i", str(video_path),
        "-map", "0:a", "-af", f"loudnorm=I={lufs}:TP={tp}:LRA=9:print_format=json",
        "-f", "null", "-",
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    except Exception:
        return None
    match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", result.stderr, re.S)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except Exception:
        return None


def master_video_audio(video_path: str | Path, lufs: float = -14.0, tp: float = -2.0) -> bool:
    """Mastering type TikTok/Instagram : -14 LUFS integrates, true peak limite a tp.

    Deux passes loudnorm (mesure puis application lineaire) + re-encodage AAC.
    Renvoie True si le master a ete applique, False sinon (repli silencieux).
    """
    import subprocess
    from pathlib import Path as _Path

    video_path = _Path(video_path)
    measures = _measure_loudness(video_path, lufs, tp)
    tmp = video_path.with_suffix(".master.mp4")
    if measures:
        filter_str = (
            f"loudnorm=I={lufs}:TP={tp}:LRA=9:"
            f"measured_I={measures.get('input_i', lufs)}:"
            f"measured_TP={measures.get('input_tp', tp)}:"
            f"measured_LRA={measures.get('input_lra', 7)}:"
            f"measured_thresh={measures.get('input_thresh', -30)}:"
            f"offset={measures.get('target_offset', 0)}:linear=true"
        )
    else:
        filter_str = f"loudnorm=I={lufs}:TP={tp}:LRA=9"
    # limiteur dur : loudnorm seul laisse parfois passer 1 dB au-dessus de la cible
    limit = round(10 ** (tp / 20.0), 4)
    filter_str += f",alimiter=limit={limit}:level=false:asc=1"
    cmd = [
        _ffmpeg(), "-y", "-loglevel", "error", "-i", str(video_path),
        "-map", "0:v", "-c:v", "copy",
        "-map", "0:a", "-af", filter_str,
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
        str(tmp),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        if result.returncode != 0 or not tmp.exists():
            tmp.unlink(missing_ok=True)
            return False
        tmp.replace(video_path)
        return True
    except Exception:
        tmp.unlink(missing_ok=True)
        return False
