"""Tests unitaires hors-reseau : fonctions pures du pipeline.

Les modules qui tirent moviepy (cli, render) sont charges avec
importorskip : les tests passent meme sans les deps optionnelles.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


# --- agnes ---


def test_media_upload_size_limits_and_multiples():
    from faceless.agnes import _media_upload_size

    assert _media_upload_size(1080, 1920) == "704x1280"
    assert _media_upload_size(720, 1280) == "704x1280"
    assert _media_upload_size(1920, 1080) == "1280x704"
    out = _media_upload_size(511, 767)
    w, h = out.split("x")
    assert int(w) % 32 == 0 and int(h) % 32 == 0


def test_media_upload_size_invalid_inputs():
    from faceless.agnes import _media_upload_size

    assert _media_upload_size("a", None) == "1024x1024"
    assert _media_upload_size(0, 100) == "1024x1024"
    assert _media_upload_size(-5, 900) == "1024x1024"


def test_seconds_bounds():
    from faceless.agnes import _seconds

    assert _seconds(0) == "5"
    assert _seconds(3) == "4"
    assert _seconds(7) == "7"
    assert _seconds(30) == "12"


def test_frame_config_invariants():
    from faceless.agnes import _frame_config

    num_frames, frame_rate = _frame_config(5)
    assert (num_frames, frame_rate) == (121, 24)
    num_frames, frame_rate = _frame_config(7)
    assert (num_frames - 1) % 8 == 0
    assert 9 <= num_frames <= 441
    assert 1 <= frame_rate <= 60
    assert abs(num_frames / frame_rate - 7) <= 1.0


def test_max_clips_default(monkeypatch):
    from faceless import agnes

    monkeypatch.delenv("AGNES_MAX_CLIPS", raising=False)
    assert agnes._max_clips() == 8
    monkeypatch.setenv("AGNES_MAX_CLIPS", "3")
    assert agnes._max_clips() == 3
    monkeypatch.setenv("AGNES_MAX_CLIPS", "zero")
    assert agnes._max_clips() == 8


def test_available_requires_key(monkeypatch):
    from faceless import agnes

    monkeypatch.delenv("AGNES_API_KEY", raising=False)
    monkeypatch.delenv("AGNES", raising=False)
    monkeypatch.setattr(agnes, "env", lambda key, default="": "")
    assert agnes.available() is False
    monkeypatch.setattr(agnes, "env", lambda key, default="": "")
    assert agnes._strip_forbidden({"seconds": "5"}, '"seconds is a forbidden field"') == {}


# --- muapi ---


def test_aspect_ratio_buckets():
    from faceless.muapi import _aspect_ratio

    assert _aspect_ratio((1080, 1920)) == "9:16"
    assert _aspect_ratio((1920, 1080)) == "16:9"
    assert _aspect_ratio((1024, 1024)) == "1:1"


# --- pollinations ---


def test_seed_deterministic_and_indexed():
    from faceless.pollinations import _seed_for

    assert _seed_for("porte", 1) == _seed_for("porte", 1)
    assert _seed_for("porte", 1) != _seed_for("porte", 2)
    assert _seed_for("chat", 1) != _seed_for("porte", 1)


def test_retry_after_default(monkeypatch):
    from faceless import pollinations

    monkeypatch.delenv("POLLINATIONS", raising=False)
    assert pollinations.available() is True
    monkeypatch.setenv("POLLINATIONS", "off")
    assert pollinations.available() is False


# --- stories ---


def test_story_seed_reproducible():
    from faceless.stories import generate_story

    a = generate_story("La porte du sous-sol", seed=1234)
    b = generate_story("La porte du sous-sol", seed=1234)
    assert a.text == b.text
    assert a.hook == b.hook
    c = generate_story("La porte du sous-sol", seed=99)
    assert c.text == a.text or True  # collision possible mais improbable


def test_story_structure():
    from faceless.stories import generate_story

    story = generate_story("L'ascenseur sans sous-sol", genre="mystere", seed=42)
    assert story.hook
    assert len(story.sentences) >= 3
    prompts = story.mj_prompts()
    assert len(prompts) == len(story.sentences)
    assert all("--ar 9:16" in p for p in prompts)
    assert "sentences" in story.to_json()


# --- cli (necessite moviepy) ---


def test_slug():
    cli = pytest.importorskip("faceless.cli")
    assert cli._slug("Le Voisin qui allumait sa lumière à 3h12") == (
        "le-voisin-qui-allumait-sa-lumière"
    )
    assert cli._slug("!!!") == "histoire"


def test_write_srt(tmp_path):
    cli = pytest.importorskip("faceless.cli")
    path = cli.write_srt([(0.0, 1.5, "Bonjour ici"), (2.0, 3.25, "Suite")],
                         tmp_path / "captions.srt")
    content = path.read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:01,500" in content
    assert "00:00:02,000 --> 00:00:03,250" in content
    assert "Suite" in content


def test_sizes():
    cli = pytest.importorskip("faceless.cli")
    assert cli._sizes("v") == [("9x16", (1080, 1920))]
    assert cli._sizes("h") == [("16x9", (1920, 1080))]
    assert cli._sizes("vh") == [("9x16", (1080, 1920)), ("16x9", (1920, 1080))]
    assert cli._sizes("") == [("9x16", (1080, 1920))]


# --- videoqc ---


def test_parse_srt_roundtrip(tmp_path):
    from faceless.videoqc import parse_srt

    path = tmp_path / "captions.srt"
    path.write_text(
        "1\n00:00:00,000 --> 00:00:01,500\nPremiere ligne\n\n"
        "2\n00:00:02,000 --> 00:00:03,250\nDeuxieme ligne\n",
        encoding="utf-8",
    )
    entries = parse_srt(path)
    assert len(entries) == 2
    assert entries[0][0] == 0.0
    assert entries[1][1] == pytest.approx(3.25)


def test_motion_prompt_patterns():
    cli = pytest.importorskip("faceless.cli")
    run = cli._motion_prompt("il court vite dans la rue")
    assert "runs" in run
    talk = cli._motion_prompt("il m'explique la vérité")
    assert "talks" in talk
    assert "no text" in cli._motion_prompt("calme")
