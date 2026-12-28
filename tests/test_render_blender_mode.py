from pathlib import Path

import pytest

from faceless.render import _select_scene_media


def test_blender_scene_media_uses_video_instead_of_still_image(tmp_path):
    clip = tmp_path / "clip_01.mp4"
    clip.write_bytes(b"video")
    still = tmp_path / "slideshow.png"
    still.write_bytes(b"image")

    kind, path = _select_scene_media(0, 1, [str(clip)], [str(still)])

    assert kind == "video"
    assert path == clip


def test_blender_scene_media_does_not_fall_back_when_clip_is_missing(tmp_path):
    still = tmp_path / "slideshow.png"
    still.write_bytes(b"image")
    missing_clip = tmp_path / "missing_clip.mp4"

    with pytest.raises(FileNotFoundError, match="Animated scene clip is missing"):
        _select_scene_media(0, 1, [str(missing_clip)], [str(still)])


def test_blender_scene_media_requires_one_clip_per_scene(tmp_path):
    clip = tmp_path / "clip_01.mp4"
    clip.write_bytes(b"video")

    with pytest.raises(ValueError, match="Expected 2 animated scene clips"):
        _select_scene_media(1, 2, [str(clip)], [])


def test_still_image_mode_requires_at_least_one_image():
    with pytest.raises(ValueError, match="at least one image"):
        _select_scene_media(0, 1, None, [])
