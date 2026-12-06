from __future__ import annotations

from pathlib import Path

DEFAULT_ALIGN_MODEL = "small"


def _clean(word: str) -> str:
    return word.strip().strip(".,!?…;:\"«»()").strip()


def _decode_16k(audio_path: str | Path) -> Path:
    """Décodage ffmpeg en WAV 16 kHz mono — fiable et déterministe pour Whisper."""
    import subprocess
    import tempfile

    import imageio_ffmpeg

    wav_path = Path(tempfile.gettempdir()) / f"faceless_align_{abs(hash(str(audio_path)))}.wav"
    result = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-hide_banner", "-loglevel", "error",
         "-i", str(audio_path), "-ar", "16000", "-ac", "1", str(wav_path)],
        capture_output=True, text=True, timeout=300,
    )
    if result.returncode != 0:
        raise RuntimeError(f"Décodage audio échoué: {result.stderr[-200:]}")
    return wav_path


def align_words(audio_path: str | Path, language: str = "fr", model_size: str = DEFAULT_ALIGN_MODEL, text: str | None = None):
    """Timings mot-à-mot réels via faster-whisper (analyse audio locale, MIT).

    Retourne une liste [(start, end, mot)] ou None si faster-whisper est absent
    ou si l'alignement échoue — l'appelant garde alors son estimation.
    """
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return None
    try:
        wav_path = _decode_16k(audio_path)
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
        segments, _info = model.transcribe(
            str(wav_path),
            language=language,
            word_timestamps=True,
        )
        words = []
        for segment in segments:
            for word in segment.words:
                cleaned = _clean(word.word)
                if cleaned:
                    words.append((float(word.start), float(word.end), cleaned))
        return words or None
    except Exception:
        return None
