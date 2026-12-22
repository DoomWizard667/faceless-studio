"""Structured scene plans for deterministic, reproducible video direction.

Scene direction is derived from narration with deterministic fallbacks, so a
story produces varied but repeatable shots without requiring a paid model.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

PLAN_VERSION = 1
ACTIONS = {"idle", "walk", "run", "talk", "dribble", "jump", "react"}
CAMERAS = {"wide", "medium", "close", "tracking", "low_angle"}
ENVIRONMENTS = {"town", "street", "room", "park"}
ACTION_RULES = (
    (r"cour|fuit|sprint|course|rapide|vite", "run"),
    (r"ballon|dribble|basket", "dribble"),
    (r"saute|bondit|saut", "jump"),
    (r"crie|parle|dit|demande|repond|répond|explique|murmure", "talk"),
    (r"surpris|effray|terrif|aperçoit|decouvre|découvre|voit soudain", "react"),
)
ENVIRONMENT_RULES = (
    (r"chambre|maison|salon|cuisine|porte|entrée|interieur|intérieur|couloir", "room"),
    (r"foret|forêt|bois|arbre|parc|jardin|herbe", "park"),
    (r"route|rue|trottoir|voiture|carrefour|avenue|parking", "street"),
    (r"ville|village|quartier|immeuble|boutique|magasin", "town"),
)
TIME_RULES = (
    (r"nuit|minuit|soir|sombre|obscur|noir|3h|03h", "night"),
    (r"matin|aube|lever du soleil|soleil se leve|soleil se lève", "sunrise"),
    (r"coucher|crépuscule|crepuscule|fin de journée", "sunset"),
)
EMOTION_RULES = (
    (r"peur|effray|terrif|angoiss|panique|menace|monstre|obscur|sombre", "fear"),
    (r"surpris|stupefait|stupéfait|incroyable|soudain|choc", "surprise"),
    (r"triste|pleure|solitude|désesp|desesp", "sad"),
    (r"heureux|sourit|joie|rire|amus", "happy"),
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


def _match(text: str, rules: tuple[tuple[str, str], ...], default: str) -> str:
    lowered = text.lower()
    for pattern, value in rules:
        if re.search(pattern, lowered):
            return value
    return default


def _action_for(text: str, index: int) -> str:
    if re.search(r"porte|entrée|entree|serrure|clé|cle", text.lower()):
        return "react"
    return _match(text, ACTION_RULES, "walk" if index % 2 == 0 else "talk")


def _environment_for(text: str, index: int) -> str:
    # Prefer explicit story evidence. Only use a rotating fallback when a
    # sentence gives no location at all; this prevents every shot being a town.
    return _match(text, ENVIRONMENT_RULES, ("town", "street", "room", "park")[index % 4])


def _time_for(text: str, index: int) -> str:
    return _match(text, TIME_RULES, ("day", "sunset", "night", "sunrise")[index % 4])


def _emotion_for(text: str) -> str:
    return _match(text, EMOTION_RULES, "neutral")


def _camera_for(text: str, index: int, action: str) -> str:
    lowered = text.lower()
    # Story-critical objects need an establishing shot, not a close-up that
    # crops the prop out of the vertical frame.
    if re.search(r"porte|entrée|entree|serrure", lowered):
        return "wide"
    if re.search(r"visage|yeux|regard|main|cle|clé|detail|détail", lowered):
        return "close"
    if action == "run":
        return "tracking"
    if re.search(r"immense|ville|foret|forêt|paysage|loin|horizon", lowered):
        return "wide"
    return ("wide", "medium", "close", "low_angle")[index % 4]


def _palette_for(time_of_day: str, emotion: str) -> str:
    if emotion == "fear" or time_of_day == "night":
        return "midnight_blue"
    if emotion == "surprise":
        return "high_contrast"
    if emotion == "sad":
        return "muted_cool"
    if time_of_day == "sunset":
        return "warm_dusk"
    if time_of_day == "sunrise":
        return "soft_dawn"
    return "bright_saturated"


def plan_from_sentences(
    sentences: list[tuple[float, float, str]],
    *,
    character: str = "blocky avatar, blue shirt, dark trousers",
    style: str = "roblox_cartoon",
    width: int = 720,
    height: int = 1280,
    fps: int = 24,
) -> ScenePlan:
    """Convert sentence timings into a varied, deterministic shot plan."""
    scenes = []
    for index, (start, end, narration) in enumerate(sentences):
        text = str(narration).strip()
        action = _action_for(text, index)
        environment = _environment_for(text, index)
        time_of_day = _time_for(text, index)
        emotion = _emotion_for(text)
        camera = _camera_for(text, index, action)
        scenes.append(
            Scene(
                id=index + 1,
                start=float(start),
                end=float(end),
                narration=text,
                environment=environment,
                time_of_day=time_of_day,
                action=action,
                emotion=emotion,
                camera=camera,
                camera_motion="tracking" if action in {"run", "dribble"} else ("slow_push" if camera in {"close", "medium"} else "dolly"),
                character=character,
                event=text,
                palette=_palette_for(time_of_day, emotion),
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
