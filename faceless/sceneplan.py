"""Structured scene plans for deterministic, reproducible video direction.

The plan is deliberately renderer-agnostic: Blender, image-to-video providers and
the existing 2.5D renderer can consume the same scene descriptions.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

PLAN_VERSION = 1
ACTIONS = {"idle", "walk", "run", "talk", "dribble", "jump", "react", "celebrate", "point", "crouch", "wave", "think"}
CAMERAS = {"wide", "medium", "close", "tracking", "low_angle"}
ENVIRONMENTS = {"town", "street", "room", "park", "studio", "canyon", "ruins", "meadow", "forest", "temple"}
ACTION_RULES = (
    (r"cour|fuit|sprint|course|rapide|vite", "run"),
    (r"ballon|dribble|basket", "dribble"),
    (r"saute|bondit|saut", "jump"),
    (r"celebr|victoire|gagne|heureux|content|triomphe", "celebrate"),
    (r"accroup|se cache|cache derriere|se baisse", "crouch"),
    (r"fait signe|salue|au revoir|bonjour|agite la main", "wave"),
    (r"pointe|montre du doigt|indique|désigne", "point"),
    (r"reflechit|réfléchit|pense|hesite|hésite", "think"),
    (r"surpris|effray|choque|stupéfait|sursaut", "react"),
    (r"crie|parle|dit|demande|repond|répond|explique", "talk"),
)


@dataclass
class Scene:
    id: int
    start: float
    end: float
    narration: str
    environment: str = "town"
    time_of_day: str = "day"
    action: str = "walk"
    emotion: str = "neutral"
    camera: str = "medium"
    camera_motion: str = "slow_push"
    character: str = "blocky avatar, blue shirt, dark trousers"
    position: tuple[float, float, float] = (0.0, 0.0, 0.0)
    event: str = ""
    palette: str = "bright_saturated"


@dataclass
class ScenePlan:
    version: int = PLAN_VERSION
    width: int = 720
    height: int = 1280
    fps: int = 24
    scenes: list[Scene] = field(default_factory=list)
    style: str = "roblox_cartoon"

    def validate(self) -> list[str]:
        errors: list[str] = []
        if self.version != PLAN_VERSION:
            errors.append(f"unsupported scene-plan version: {self.version}")
        if self.width < 240 or self.height < 240:
            errors.append("render dimensions must be at least 240x240")
        if not 1 <= self.fps <= 60:
            errors.append("fps must be between 1 and 60")
        previous_end = 0.0
        for scene in self.scenes:
            if scene.id < 1:
                errors.append(f"scene {scene.id}: id must be positive")
            if scene.start < 0 or scene.end <= scene.start:
                errors.append(f"scene {scene.id}: invalid time range")
            if scene.start < previous_end - 0.05:
                errors.append(f"scene {scene.id}: scenes overlap or are out of order")
            if scene.action not in ACTIONS:
                errors.append(f"scene {scene.id}: unsupported action {scene.action!r}")
            if scene.camera not in CAMERAS:
                errors.append(f"scene {scene.id}: unsupported camera {scene.camera!r}")
            if scene.environment not in ENVIRONMENTS:
                errors.append(f"scene {scene.id}: unsupported environment {scene.environment!r}")
            if len(scene.position) != 3:
                errors.append(f"scene {scene.id}: position must contain 3 coordinates")
            previous_end = scene.end
        if not self.scenes:
            errors.append("scene plan is empty")
        return errors

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        errors = self.validate()
        if errors:
            raise ValueError("Invalid scene plan: " + "; ".join(errors))
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, source: str | Path) -> "ScenePlan":
        raw = Path(source).read_text(encoding="utf-8") if isinstance(source, Path) else source
        data = json.loads(raw)
        scene_data = data.pop("scenes", [])
        scenes = []
        for item in scene_data:
            item["position"] = tuple(item.get("position", (0.0, 0.0, 0.0)))
            scenes.append(Scene(**item))
        plan = cls(scenes=scenes, **data)
        errors = plan.validate()
        if errors:
            raise ValueError("Invalid scene plan: " + "; ".join(errors))
        return plan


def _action_for(text: str, index: int) -> str:
    lowered = text.lower()
    for pattern, action in ACTION_RULES:
        if re.search(pattern, lowered):
            return action
    return ("walk", "talk", "react")[index % 3]


def _environment_for(text: str, index: int) -> str:
    """Choose an environment from narrative cues, with deterministic variation."""
    lowered = text.lower()
    rules = (
        (r"canyon|gorge|falaise|ravin|désert|desert|rocher", "canyon"),
        (r"temple|sanctuaire|colonne|pilier|ruine|ancien", "temple"),
        (r"forêt|foret|bois|arbres|jungle", "forest"),
        (r"herbe|prairie|champ|pelouse|fleur", "meadow"),
        (r"parc|jardin", "park"),
        (r"chambre|maison|salon|intérieur|interieur|pièce", "room"),
        (r"rue|ville|route|porte|bâtiment|batiment|immeuble", "town"),
    )
    for pattern, environment in rules:
        if re.search(pattern, lowered):
            return environment
    return ("canyon", "ruins", "meadow", "town")[index % 4]


def _emotion_for(text: str, index: int) -> str:
    lowered = text.lower()
    rules = (
        (r"peur|effray|terrifi|angoiss|trembl|frissonn", "fear"),
        (r"surpris|choqué|choque|stupéfait|stupéfait|sursaut", "surprised"),
        (r"heureux|content|joie|célèbr|celebr|victoire|gagne|sourit", "happy"),
        (r"triste|pleure|regrette|perdu|seul", "sad"),
        (r"furieux|colère|colere|énervé|enerve|fâché|fache", "angry"),
        (r"curieux|intrigu|découvre|decouvre|trouve|observe|mystère|mystere", "curious"),
    )
    for pattern, emotion in rules:
        if re.search(pattern, lowered):
            return emotion
    return ("curious", "neutral", "determined")[index % 3]


def _time_of_day_for(text: str) -> str:
    lowered = text.lower()
    if re.search(r"nuit|minuit|tard|obscur|sombre|lune|3h|aube", lowered):
        return "night"
    if re.search(r"coucher du soleil|crépuscule|crepuscule|golden hour|fin de journée", lowered):
        return "golden_hour"
    return "day"


def _camera_for(action: str, emotion: str, index: int) -> str:
    if action in {"run", "dribble", "jump"}:
        return "tracking"
    if emotion in {"fear", "surprised", "angry"} or action == "react":
        return "close"
    return ("wide", "medium", "close")[index % 3]


def _camera_motion_for(action: str, emotion: str, index: int) -> str:
    if action in {"run", "dribble", "walk"}:
        return "tracking"
    if action in {"celebrate", "react", "jump"}:
        return "orbit"
    if emotion in {"fear", "surprised"}:
        return "push_in"
    return ("slow_push", "crane", "pull_out")[index % 3]


def _palette_for(emotion: str, time_of_day: str) -> str:
    if time_of_day == "night":
        return "cool_night"
    if time_of_day == "golden_hour":
        return "golden_hour"
    if emotion in {"happy", "determined"}:
        return "bright_saturated"
    if emotion in {"fear", "sad"}:
        return "cool_cinematic"
    return "cinematic_colorful"


def plan_from_sentences(
    sentences: list[tuple[float, float, str]],
    *,
    character: str = "blocky avatar, blue shirt, dark trousers",
    style: str = "roblox_cartoon",
    width: int = 720,
    height: int = 1280,
    fps: int = 24,
) -> ScenePlan:
    """Convert existing sentence timings into a stable, renderer-neutral shot plan."""
    scenes = []
    for index, (start, end, narration) in enumerate(sentences, start=1):
        text = str(narration).strip()
        scenes.append(
            Scene(
                id=index,
                start=float(start),
                end=float(end),
                narration=text,
                environment=_environment_for(text, index - 1),
                time_of_day=_time_of_day_for(text),
                action=_action_for(text, index - 1),
                emotion=_emotion_for(text, index - 1),
                camera=_camera_for(_action_for(text, index - 1), _emotion_for(text, index - 1), index - 1),
                camera_motion=_camera_motion_for(
                    _action_for(text, index - 1), _emotion_for(text, index - 1), index - 1
                ),
                character=character,
                event=text,
                palette=_palette_for(_emotion_for(text, index - 1), _time_of_day_for(text)),
            )
        )
    plan = ScenePlan(width=width, height=height, fps=fps, scenes=scenes, style=style)
    errors = plan.validate()
    if errors:
        raise ValueError("Cannot build scene plan: " + "; ".join(errors))
    return plan


def save_scene_plan(plan: ScenePlan, path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(plan.to_json() + "\n", encoding="utf-8")
    return target
