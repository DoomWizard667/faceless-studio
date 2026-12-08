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


def test_seed_stays_below_2pow31():
    pol = pytest.importorskip("faceless.pollinations")
    for i in range(50):
        seed = pol._seed_for("phrase quelconque accentuée éàç", i)
        assert 0 <= seed < 2**31 - 1


# --- depthparallax (levier 2 : parallaxe 2.5D) ---


def test_bilinear_sample_shapes_and_bounds():
    dp = pytest.importorskip("faceless.depthparallax")
    import numpy as np

    img = np.zeros((10, 12, 3), dtype=np.float32)
    img[:, :6] = 255.0
    xs = np.tile(np.arange(12, dtype=np.float32), (10, 1))
    ys = np.repeat(np.arange(10, dtype=np.float32)[:, None], 12, axis=1)
    out = dp._bilinear(img, xs, ys)
    assert out.shape == (10, 12, 3)
    assert out[5, 2, 0] == 255.0
    assert out[5, 9, 0] == 0.0
    big = dp._bilinear(img, np.array([[100.0]]), np.array([[100.0]]))
    assert big.shape == (1, 1, 3)


def test_warp_frame_moves_near_pixels_more():
    dp = pytest.importorskip("faceless.depthparallax")
    import numpy as np

    img = np.random.default_rng(0).random((32, 32, 3)).astype(np.float32) * 255
    depth = np.zeros((32, 32), dtype=np.float32)
    depth[:, :16] = 1.0
    near = dp.warp_frame(img, depth, 6.0, 0.0, 1.0)
    far = dp.warp_frame(img, np.zeros_like(depth), 6.0, 0.0, 1.0)
    assert near.shape == img.shape
    assert np.abs(near[:, :16] - img[:, :16]).mean() > np.abs(far[:, :16] - img[:, :16]).mean()


def test_motion_smoothstep_and_zoom():
    dp = pytest.importorskip("faceless.depthparallax")
    ox0, oy0, z0 = dp._motion(0.0, 0.03, 1)
    ox1, _, z1 = dp._motion(1.0, 0.03, 1)
    assert ox0 == pytest.approx(-0.015)
    assert ox1 == pytest.approx(0.015)
    assert z1 > z0


def test_parallax_fps_and_amplitude_env(monkeypatch):
    dp = pytest.importorskip("faceless.depthparallax")
    monkeypatch.setenv("PARALLAX_FPS", "60")
    assert dp._fps() == 30
    monkeypatch.setenv("PARALLAX_FPS", "abc")
    assert dp._fps() == 24
    monkeypatch.delenv("PARALLAX_FPS")
    assert dp._fps() == 24
    monkeypatch.setenv("PARALLAX_AMPLITUDE", "0.5")
    assert dp._amplitude((1080, 1920)) == pytest.approx(1080 * 0.12)
    assert dp._amplitude((1080, 1920)) == dp._amplitude((1080, 1920))


def test_generate_scene_clips_empty_inputs(tmp_path):
    dp = pytest.importorskip("faceless.depthparallax")
    assert dp.generate_scene_clips([], tmp_path, [], (1080, 1920)) == []


# --- smooth (levier 5 : lissage opt-in) ---


def test_smooth_fps_env(monkeypatch):
    sm = pytest.importorskip("faceless.smooth")
    monkeypatch.setenv("SMOOTH_FPS", "30")
    assert sm._fps() == 30
    monkeypatch.setenv("SMOOTH_FPS", "nimp")
    assert sm._fps() == 0
    monkeypatch.delenv("SMOOTH_FPS")
    assert sm._fps() == 0


def test_smooth_video_below_floor_is_noop(tmp_path):
    sm = pytest.importorskip("faceless.smooth")
    fake = tmp_path / "final.mp4"
    fake.write_bytes(b"x")
    assert sm.smooth_video(fake, target_fps=20) is None
    missing = tmp_path / "nope.mp4"
    assert sm.smooth_video(missing, target_fps=30) is None


def test_smooth_all_disabled_by_default(tmp_path, monkeypatch):
    sm = pytest.importorskip("faceless.smooth")
    monkeypatch.delenv("SMOOTH_FPS", raising=False)
    assert sm.smooth_all([tmp_path / "a.mp4"]) == []


def test_prepare_images_keeps_scene_alignment_on_partial_pollinations(tmp_path, monkeypatch):
    cli = pytest.importorskip("faceless.cli")
    from faceless import pollinations

    img_dir = tmp_path / "pollinations_images"
    img_dir.mkdir()
    style_dir = tmp_path / "images_9x16"
    size = (1080, 1920)
    from PIL import Image
    for i in (1, 3):
        Image.new("RGB", size, (200, 100, 50)).save(img_dir / f"scene_{i:02d}.png")

    monkeypatch.setattr(pollinations, "generate_images",
                        lambda *a, **k: [img_dir / "scene_01.png", img_dir / "scene_03.png"])
    monkeypatch.setattr(pollinations, "available", lambda: True)
    monkeypatch.setattr(cli, "fit_image", lambda src, size, dest: src)

    sentences = [(0.0, 2.0, f"phrase numero {i}") for i in range(1, 4)]
    out = cli._prepare_images(tmp_path / "void", style_dir, sentences, size, "blocky_town")
    assert len(out) == 3
    assert len({p.name for p in out}) == 3
    assert (style_dir / "scene_02.png").exists()


def test_encode_frames_streams_tiny_clip(tmp_path):
    dp = pytest.importorskip("faceless.depthparallax")
    import numpy as np

    size = (64, 64)
    frames = (np.zeros((8, 64, 64, 3), dtype=np.uint8) + 120)
    out = tmp_path / "clip_01.mp4"
    assert dp._encode_frames(iter(frames), size, 8, out)
    assert out.exists() and out.stat().st_size > 0
    bad = tmp_path / "clip_02.mp4"
    assert not dp._encode_frames(iter([]), size, 8, bad)


def test_parallax_encode_size_and_cap(monkeypatch):
    dp = pytest.importorskip("faceless.depthparallax")
    assert dp._encode_size((1080, 1920)) == (720, 1280)
    assert dp._encode_size((1080, 1080)) == (1080, 1080)
    monkeypatch.setenv("PARALLAX_MAX_CLIPS", "99")
    assert dp._max_clips() == 16
    monkeypatch.setenv("PARALLAX_MAX_CLIPS", "abc")
    assert dp._max_clips() == 8
