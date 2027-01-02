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

@pytest.mark.parametrize(
    ("narration", "expected"),
    [
        ("Il célèbre sa victoire.", "celebrate"),
        ("Il se cache derrière le mur.", "crouch"),
        ("Elle fait signe de la main.", "wave"),
        ("Il pointe la porte rouge.", "point"),
        ("Il réfléchit à une solution.", "think"),
        ("Il est surpris par le bruit.", "react"),
    ],
)
def test_scene_plan_selects_expressive_actions_from_narration(narration, expected):
    plan = plan_from_sentences([(0.0, 2.0, narration)])
    assert plan.scenes[0].action == expected


@pytest.mark.parametrize(
    ("narration", "expected"),
    [
        ("Le héros traverse un canyon de rochers.", "canyon"),
        ("Il découvre un ancien temple et ses piliers.", "temple"),
        ("Elle entre dans une forêt dense.", "forest"),
        ("Il court dans une prairie.", "meadow"),
        ("Il arrive dans une maison.", "room"),
    ],
)
def test_scene_plan_selects_richer_environment_from_narration(narration, expected):
    plan = plan_from_sentences([(0.0, 2.0, narration)])
    assert plan.scenes[0].environment == expected


@pytest.mark.parametrize(
    ("narration", "environment", "time_of_day", "emotion", "action"),
    [
        ("La nuit, il fuit dans un canyon, terrifié.", "canyon", "night", "fear", "run"),
        ("Au coucher du soleil, elle célèbre sa victoire dans la prairie.", "meadow", "golden_hour", "happy", "celebrate"),
        ("Il découvre un ancien temple et reste surpris.", "temple", "day", "surprised", "react"),
    ],
)
def test_scene_plan_contains_directable_visual_metadata(narration, environment, time_of_day, emotion, action):
    scene = plan_from_sentences([(0.0, 2.0, narration)]).scenes[0]
    assert scene.environment == environment
    assert scene.time_of_day == time_of_day
    assert scene.emotion == emotion
    assert scene.action == action
    assert scene.camera_motion in {"tracking", "orbit", "crane", "pull_out", "push_in", "slow_push"}


def test_scene_plan_changes_camera_motion_for_running_scene():
    scene = plan_from_sentences([(0.0, 2.0, "Il court rapidement vers la sortie.")]).scenes[0]
    assert scene.camera == "tracking"
    assert scene.camera_motion == "tracking"
