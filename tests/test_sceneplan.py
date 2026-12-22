from __future__ import annotations

import pytest

from faceless.sceneplan import Scene, ScenePlan, plan_from_sentences


def test_plan_from_sentences_assigns_actions_and_camera():
    plan = plan_from_sentences([
        (0.0, 2.0, "Le personnage court dans la rue."),
        (2.0, 4.0, "Il parle au voisin."),
    ])
    assert plan.scenes[0].action == "run"
    assert plan.scenes[1].action == "talk"
    assert plan.width == 720
    assert plan.height == 1280
    assert plan.validate() == []


def test_scene_plan_rejects_overlapping_scenes():
    plan = ScenePlan(scenes=[
        Scene(id=1, start=0, end=3, narration="A"),
        Scene(id=2, start=2, end=4, narration="B"),
    ])
    assert any("overlap" in issue for issue in plan.validate())


def test_scene_plan_json_round_trip(tmp_path):
    plan = plan_from_sentences([(0.0, 1.5, "Il saute.")])
    path = tmp_path / "plan.json"
    path.write_text(plan.to_json(), encoding="utf-8")
    loaded = ScenePlan.from_json(path)
    assert loaded.scenes[0].action == "jump"
    assert loaded.to_dict() == plan.to_dict()


def test_scene_plan_rejects_unknown_action():
    plan = ScenePlan(scenes=[Scene(id=1, start=0, end=1, narration="x", action="fly")])
    with pytest.raises(ValueError):
        plan.to_json()

def test_scene_plan_derives_story_environment_time_and_emotion():
    plan = plan_from_sentences([
        (0.0, 2.0, "La porte rouge apparaît dans une maison obscure."),
        (2.0, 4.0, "Il court dans la rue au coucher du soleil."),
        (4.0, 6.0, "Il découvre un arbre dans le parc."),
    ])
    first, second, third = plan.scenes
    assert first.environment == "room"
    assert first.time_of_day == "night"
    assert first.emotion == "fear"
    assert first.palette == "midnight_blue"
    assert first.action == "react"
    assert first.camera == "wide"
    assert second.environment == "street"
    assert second.action == "run"
    assert second.camera == "tracking"
    assert second.time_of_day == "sunset"
    assert third.environment == "park"


def test_scene_plan_uses_deterministic_varied_defaults():
    sentences = [(float(i), float(i + 1), "Le personnage avance.") for i in range(4)]
    first = plan_from_sentences(sentences)
    second = plan_from_sentences(sentences)
    assert [s.environment for s in first.scenes] == ["town", "street", "room", "park"]
    assert [s.camera for s in first.scenes] == [s.camera for s in second.scenes]
    assert [s.time_of_day for s in first.scenes] == [s.time_of_day for s in second.scenes]
    assert len({s.environment for s in first.scenes}) == 4
