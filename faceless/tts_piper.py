from __future__ import annotations

import subprocess
import sys
import wave
from pathlib import Path

from .config import ASSETS_DIR

PIPER_DIR = ASSETS_DIR / "piper"
DEFAULT_PIPER_VOICE = "fr_FR-tom-medium"


def ensure_voice(voice: str = DEFAULT_PIPER_VOICE) -> Path:
    PIPER_DIR.mkdir(parents=True, exist_ok=True)
    model_path = PIPER_DIR / f"{voice}.onnx"
    if not model_path.exists():
        result = subprocess.run(
            [sys.executable, "-m", "piper.download_voices", voice,
             "--download-dir", str(PIPER_DIR)],
            capture_output=True, text=True, timeout=600,
        )
        if result.returncode != 0 or not model_path.exists():
            raise RuntimeError(f"Impossible de télécharger la voix Piper {voice}: {result.stderr[-300:]}")
    return model_path


def piper_speak(text: str, out_path: Path, voice: str = DEFAULT_PIPER_VOICE) -> Path:
    """Synthèse locale (offline, licence MIT) — retourne le fichier, SANS timings mot-à-mot.

    Le timing est récupéré ensuite par faceless.timing.align_words (faster-whisper).
    """
    try:
        from piper import PiperVoice
    except ImportError as error:
        raise RuntimeError("piper-tts n'est pas installé (pip install -r requirements-local.txt)") from error

    model_path = ensure_voice(voice)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wav_path = out_path.with_suffix(".wav")

    piper_voice = PiperVoice.load(str(model_path))
    with wave.open(str(wav_path), "wb") as wav_file:
        piper_voice.synthesize_wav(text, wav_file)

    if out_path.suffix.lower() == ".wav":
        return wav_path
    _wav_to_mp3(wav_path, out_path)
    wav_path.unlink(missing_ok=True)
    return out_path


def _wav_to_mp3(wav_path: Path, mp3_path: Path) -> None:
    import imageio_ffmpeg

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    result = subprocess.run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
         "-i", str(wav_path), "-codec:a", "libmp3lame", "-b:a", "128k", str(mp3_path)],
        capture_output=True, text=True, timeout=300,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Conversion WAV→MP3 échouée: {result.stderr[-300:]}")
