"""Tests des briques ajoutees en PR #2 : comfyvid, tts_kokoro, cohérence personnage."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


# --- comfyvid ---


def test_frames_for_invariants():
    from faceless.comfyvid import FRAME_RATE, MAX_FRAMES, _frames_for

    frames = _frames_for(5)
    assert (frames - 1) % 8 == 0
    assert 9 <= frames <= MAX_FRAMES
    assert abs(frames / FRAME_RATE - 5) <= 0.5
    assert _frames_for(0) == 25  # duree minimale -> 1 s de clip
    assert _frames_for(60) == MAX_FRAMES  # plafonne


def test_default_workflow_graph():
    from faceless.comfyvid import _default_workflow

    wf = _default_workflow("une rue la nuit", "in.png", 704, 1280, 121, seed=7)
    assert wf["1"]["class_type"] == "CheckpointLoaderSimple"
    assert wf["4"]["inputs"]["image"] == "in.png"
    assert wf["5"]["inputs"]["length"] == 121
    sampler = wf["8"]
    assert sampler["inputs"]["seed"] == 7
    assert sampler["inputs"]["latent"] == ["5", 2]
    save = wf["10"]
    assert save["class_type"] == "SaveVideo"
    assert save["inputs"]["video"] == ["9", 0]


def test_find_output_prefers_video(tmp_path):
    from faceless.comfyvid import _default_workflow, _find_output

    wf = _default_workflow("p", "in.png", 704, 1280, 121, 1)
    entry = {"outputs": {
        "9": {"images": [{"filename": "frame.webp", "subfolder": "", "type": "temp"}]},
        "10": {"gifs": [{"filename": "clip.mp4", "subfolder": "video", "type": "output"}]},
    }}
    found = _find_output(wf, entry)
    assert found["filename"] == "clip.mp4"
    assert found["subfolder"] == "video"
    assert _find_output(wf, {"outputs": {}}) is None


def test_custom_workflow_tokens(tmp_path, monkeypatch):
    from faceless.comfyvid import _custom_workflow

    template = {
        "1": {"class_type": "SaveVideo",
              "inputs": {"video": ["0", 0], "filename_prefix": "{{PROMPT}}-{{SEED}}"}},
    }
    path = tmp_path / "wf_api.json"
    path.write_text(json.dumps(template), encoding="utf-8")
    monkeypatch.setenv("COMFY_I2V_WORKFLOW", str(path))
    wf = _custom_workflow("rue", "img.png", 704, 1280, 97, 42)
    assert wf["1"]["inputs"]["filename_prefix"] == "rue-42"


# --- cli : personnage + prompts ---


def test_resolve_character(monkeypatch):
    cli = pytest.importorskip("faceless.cli")
    monkeypatch.delenv("CHARACTER", raising=False)
    assert cli.resolve_character(None) == ""
    assert cli.resolve_character("un garcon en hoodie") == "un garcon en hoodie"
    monkeypatch.setenv("CHARACTER", "depuis .env")
    assert cli.resolve_character(None) == "depuis .env"
    monkeypatch.setenv("CHARACTER", "depuis .env")
    assert cli.resolve_character("flag") == "flag"


def test_scene_prompts_with_character():
    cli = pytest.importorskip("faceless.cli")
    sentences = [(0.0, 1.0, "Il descend au sous-sol.")]
    base = cli._scene_prompts(sentences, "dark_cinematic")
    assert len(base) == 1
    assert "sous-sol" in base[0]
    assert "cinematic" in base[0]
    with_char = cli._scene_prompts(sentences, "dark_cinematic", "un garcon en hoodie bleu")
    assert "hoodie" in with_char[0]


def test_motion_prompt_character_substitution():
    cli = pytest.importorskip("faceless.cli")
    plain = cli._motion_prompt("il marche")
    assert "the blocky character" in plain
    custom = cli._motion_prompt("il marche", "le garcon en hoodie")
    assert "le garcon en hoodie" in custom
    assert "the blocky character" not in custom
    assert "no text" in custom


def test_write_mj_prompts_character(tmp_path):
    cli = pytest.importorskip("faceless.cli")
    cli._write_mj_prompts([(0.0, 1.0, "Scene une.")], "dark_cinematic", tmp_path,
                          "un garcon en hoodie")
    content = (tmp_path / "midjourney_prompts.txt").read_text(encoding="utf-8")
    assert "hoodie" in content
    assert "--ar 9:16" in content


def test_prepare_scene_clips_without_engines(monkeypatch, tmp_path):
    cli = pytest.importorskip("faceless.cli")
    from faceless import agnes, muapi

    monkeypatch.setattr(muapi, "available", lambda: False)
    monkeypatch.setattr(agnes, "available", lambda: False)
    result = cli._prepare_scene_clips(
        [tmp_path / "a.png"], tmp_path, [(0.0, 1.0, "phrase")], (1080, 1920), True,
        comfy=False,
    )
    assert result is None  # repli avatar procedural, jamais de crash


def test_prepare_scene_clips_off():
    cli = pytest.importorskip("faceless.cli")
    assert cli._prepare_scene_clips([], Path("/tmp/x"), [], (1080, 1920), False) is None


# --- tts_kokoro ---


def test_kokoro_voice_env(monkeypatch):
    from faceless import tts_kokoro

    monkeypatch.delenv("KOKORO_VOICE", raising=False)
    assert tts_kokoro.kokoro_voice() == "ff_siwis"
    monkeypatch.setenv("KOKORO_VOICE", "af_bella")
    assert tts_kokoro.kokoro_voice() == "af_bella"


def test_kokoro_speak_raises_cleanly_without_package():
    pytest.importorskip("faceless.tts_kokoro")
    from faceless.tts_kokoro import kokoro_speak

    try:
        import kokoro  # noqa: F401

        pytest.skip("kokoro installe : test d'echec d'import non applicable")
    except ImportError:
        pass
    with pytest.raises(RuntimeError, match="kokoro n'est pas installe"):
        kokoro_speak("bonjour", Path("/tmp/kokoro_test.mp3"))
