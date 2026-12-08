from __future__ import annotations

from pathlib import Path

from .config import env

DEFAULT_KOKORO_VOICE = "ff_siwis"


def kokoro_voice() -> str:
    return (env("KOKORO_VOICE") or DEFAULT_KOKORO_VOICE).strip() or DEFAULT_KOKORO_VOICE


def kokoro_speak(text: str, out_path: str | Path, voice: str | None = None) -> Path:
    """Synthese vocale locale Kokoro-82M (Apache-2.0, ~82 M params).

    Necessite l'extra : pip install 'faceless-studio[kokoro]' (kokoro + soundfile).
    Pas de timings mot-a-mot : ceux-ci sont recuperees ensuite par
    faceless.timing.align_words (faster-whisper), comme pour Piper.
    """
    try:
        from kokoro import KPipeline
    except ImportError as error:
        raise RuntimeError(
            "kokoro n'est pas installe (pip install 'faceless-studio[kokoro]')"
        ) from error

    import numpy as np
    import soundfile as sf

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pipeline = KPipeline(lang_code="f")
    chunks = [np.asarray(result.audio) for result in pipeline(text, voice=voice or kokoro_voice())]
    if not chunks:
        raise RuntimeError("Kokoro : aucun audio produit")
    wav_path = out_path.with_suffix(".wav")
    sf.write(str(wav_path), np.concatenate(chunks), 24000)

    if wav_path == out_path:
        return wav_path
    from .tts_piper import _wav_to_mp3

    _wav_to_mp3(wav_path, out_path)
    wav_path.unlink(missing_ok=True)
    return out_path
