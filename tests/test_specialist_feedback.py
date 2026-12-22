from pathlib import Path

import numpy as np
from PIL import Image

from faceless.agents.creators import Artiste, Monteur


def test_artiste_applies_visual_qa_feedback(tmp_path):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    source = source_dir / "scene.png"
    pixels = np.tile(np.linspace(100, 110, 64, dtype=np.uint8), (64, 1))
    Image.fromarray(pixels).save(source)

    context = {
        "out_dir": str(tmp_path / "artiste"),
        "images_dir": str(source_dir),
        "formats": ["v"],
        "segments": {"sentences": [(0.0, 1.0, "Une scène test.") ]},
        "revision_feedback": [{
            "quality_agent": "QualitéVisuels",
            "issues": ["image trop plate (contraste faible)"],
            "attempt": 1,
        }],
    }

    result = Artiste().run(context)
    output = Path(result.artifacts["images"]["9x16"][0])

    assert output.exists()
    assert any("Correction visuelle appliquée" in note for note in result.notes)
    original_contrast = np.asarray(Image.open(source).convert("L")).std()
    corrected_contrast = np.asarray(Image.open(output).convert("L")).std()
    assert corrected_contrast > original_contrast * 2


def test_monteur_reorders_non_monotonic_caption_timings(tmp_path, monkeypatch):
    captured = {}

    def fake_render_video(voice_path, segments, image_paths, size, out_path, **kwargs):
        captured["segments"] = segments
        return Path(out_path)

    # Monteur imports render_video into its own module namespace.
    monkeypatch.setattr("faceless.agents.creators.render_video", fake_render_video)
    context = {
        "out_dir": str(tmp_path),
        "voice_path": str(tmp_path / "voice.mp3"),
        "text": "Bonjour tout le monde.",
        "audio_duration": 1.0,
        "segments": {
            "sentences": [(0.5, 1.0, "Bonjour tout le monde.")],
            "caption_words": [
                (0.5, 0.7, "tout"),
                (0.0, 0.2, "Bonjour"),
                (0.2, 0.4, "le"),
                (0.4, 0.5, "monde"),
            ],
            "captions": [],
        },
        "images": {"9x16": ["scene.png"]},
        "revision_feedback": [{
            "quality_agent": "QualitéSynchro",
            "issues": ["timings non monotones"],
            "attempt": 1,
        }],
    }

    result = Monteur().run(context)
    starts = [word[0] for word in captured["segments"]["caption_words"]]

    assert starts == sorted(starts)
    assert any("Correction de synchronisation" in note for note in result.notes)



def test_scripteur_shortens_hook_when_qa_requests_it(monkeypatch):
    from faceless.agents.creators import Scripteur
    from faceless.stories import Story

    monkeypatch.setattr(
        "faceless.agents.creators.generate_story",
        lambda *args, **kwargs: Story(
            topic="test", genre="horreur", title="test",
            sentences=[
                "Voici un hook vraiment beaucoup trop long qui dépasse largement la limite stricte de seize mots demandée par le contrôle qualité.",
                "Une deuxième phrase.",
                "Une troisième phrase.",
            ],
        ),
    )
    result = Scripteur().run({
        "topic": "test",
        "revision_feedback": [{
            "quality_agent": "QualitéHistoire",
            "issues": ["hook un peu long (20 mots, viser ≤ 16)"],
            "attempt": 2,
        }],
    })

    assert len(result.artifacts["story"].hook.split()) <= 16



def test_scripteur_adds_punctuation_when_hook_qa_requests_it(monkeypatch):
    from faceless.agents.creators import Scripteur
    from faceless.stories import Story

    monkeypatch.setattr(
        "faceless.agents.creators.generate_story",
        lambda *args, **kwargs: Story(
            topic="test", genre="horreur", title="test",
            sentences=["La porte s'est ouverte sans bruit", "Une deuxième phrase."],
        ),
    )
    result = Scripteur().run({
        "topic": "test",
        "revision_feedback": [{
            "quality_agent": "QualitéHistoire",
            "issues": ["hook sans ponctuation finale"],
            "attempt": 2,
        }],
    })

    assert result.artifacts["story"].hook.endswith(".")


def test_monteur_rebuilds_non_monotonic_scene_timings(tmp_path, monkeypatch):
    captured = {}

    def fake_render_video(voice_path, segments, image_paths, size, out_path, **kwargs):
        captured["segments"] = segments
        return Path(out_path)

    monkeypatch.setattr("faceless.agents.creators.render_video", fake_render_video)
    context = {
        "out_dir": str(tmp_path),
        "voice_path": str(tmp_path / "voice.mp3"),
        "text": "Bonjour. Salut.",
        "audio_duration": 1.0,
        "segments": {
            "sentences": [(0.7, 0.9, "Salut."), (0.0, 0.2, "Bonjour.")],
            "caption_words": [(0.0, 0.2, "Bonjour"), (0.2, 0.4, "Salut")],
            "captions": [],
        },
        "images": {"9x16": ["scene.png"]},
        "revision_feedback": [{
            "quality_agent": "QualitéSynchro",
            "issues": ["scènes non monotones"],
            "attempt": 1,
        }],
    }

    result = Monteur().run(context)
    starts = [sentence[0] for sentence in captured["segments"]["sentences"]]

    assert starts == sorted(starts)
    assert any("Correction de synchronisation" in note for note in result.notes)
