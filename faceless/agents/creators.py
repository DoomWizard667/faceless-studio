from __future__ import annotations

import re
from pathlib import Path

from ..config import VERTICAL, HORIZONTAL
from ..images import fit_image, render_placeholder
from ..render import render_video
from ..stories import Story, generate_story
from ..tts import synthesize
from .base import Agent, AgentResult


class Scripteur(Agent):
    name = "Scripteur"
    role = "écrit l'histoire (hook, tension, chute)"

    def run(self, context: dict) -> AgentResult:
        feedback = context.get("revision_feedback") or []
        feedback_text = " ".join(
            issue for item in feedback for issue in item.get("issues", [])
        ).lower()
        # A retry creates a new candidate and adapts length to the QA finding.
        seed_offset = sum(ord(char) for char in feedback_text)
        seed = context.get("attempt", 0) + (context.get("seed") or 0) + seed_offset
        length = context.get("length", "court")
        if "trop court" in feedback_text or "viser ≥" in feedback_text:
            length = "1min"
        elif "histoire longue" in feedback_text or "viser ≤" in feedback_text:
            length = "court"
        story = generate_story(
            context["topic"],
            genre=context.get("genre", "horreur"),
            use_llm=context.get("use_llm", False),
            seed=seed,
            length=length,
        )
        revised_sentences = list(story.sentences)
        if "hook" in feedback_text and "viser ≤ 16" in feedback_text and revised_sentences:
            hook_words = re.findall(r"\S+", revised_sentences[0])
            if len(hook_words) > 16:
                revised_sentences[0] = " ".join(hook_words[:16]).rstrip(" ,;:") + "."
        if "hook sans ponctuation finale" in feedback_text and revised_sentences:
            hook = revised_sentences[0].rstrip()
            if hook and not hook.endswith((".", "!", "?", "…")):
                revised_sentences[0] = hook + "."
        replacements = {
            "un jour sombre et orageux": "ce soir-là, le ciel grondait",
            "il était une fois": "tout a commencé",
            "je ne pouvais pas croire mes yeux": "la scène m'a laissé sans voix",
            "la réalité m'a frappé de plein fouet": "j'ai compris trop tard ce qui se passait",
        }
        for phrase, replacement in replacements.items():
            if phrase in feedback_text:
                revised_sentences = [
                    re.sub(re.escape(phrase), replacement, sentence, flags=re.IGNORECASE)
                    for sentence in revised_sentences
                ]
        if revised_sentences != story.sentences:
            story = Story(
                topic=story.topic, genre=story.genre, title=story.title,
                sentences=revised_sentences,
            )
        words = len(re.findall(r"\S+", story.text))
        sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+", story.text) if s.strip()]
        return AgentResult(
            ok=True,
            artifacts={"story": story, "text": story.text, "word_count": words, "sentences": sentences},
            notes=[f"{len(sentences)} phrases, {words} mots", *([f"Révision appliquée : nouvelle variante, longueur « {length} »"] if feedback else [])],
        )


class VoixOff(Agent):
    name = "VoixOff"
    role = "génère la voix off et les timings mot à mot"

    def run(self, context: dict) -> AgentResult:
        out_dir = Path(context["out_dir"])
        voice_path = Path(context.get("voice_path") or out_dir / "voice.mp3")
        text = context["text"]
        feedback = context.get("revision_feedback") or []
        # Do not reuse rejected audio after a QA revision request.
        force_tts = context.get("force_tts") or bool(feedback)
        if voice_path.exists() and not force_tts:
            from moviepy import AudioFileClip

            with AudioFileClip(str(voice_path)) as clip:
                duration = float(clip.duration)
            from ..tts import _estimate_segments

            segments = _estimate_segments(voice_path, text)
            note = f"voix existante réutilisée ({duration:.1f}s), timings estimés"
        else:
            segments = synthesize(text, voice_path, voice=context.get("voice_name"),
                                  engine=context.get("tts_engine"))
            duration = segments["sentences"][-1][1] if segments["sentences"] else 0.0
            note = f"voix générée ({duration:.1f}s), timings alignés"
        audio_duration = context.get("audio_duration") or duration
        return AgentResult(
            ok=True,
            artifacts={
                "voice_path": str(voice_path),
                "segments": segments,
                "audio_duration": audio_duration,
            },
            notes=[note, *([f"Révision audio relancée après {sum(len(item.get('issues', [])) for item in feedback)} retour(s) QA"] if feedback else [])],
        )


class Artiste(Agent):
    name = "Artiste"
    role = "crée les visuels de chaque scène (placeholders ou images fournies)"

    def run(self, context: dict) -> AgentResult:
        out_dir = Path(context["out_dir"])
        style = context.get("style", "dark_cinematic")
        character = context.get("character", "")
        sentences = context["segments"]["sentences"]
        images = {}
        label_map = {"v": "9x16", "h": "16x9"}
        labels = [label_map[c] for c in context["formats"] if c in label_map] or ["9x16"]
        for label in labels:
            target = VERTICAL if label == "9x16" else HORIZONTAL
            images_dir = Path("/nonexistent")
            custom = context.get("images_dir")
            if custom:
                images_dir = Path(custom)
            files = sorted(images_dir.glob("*.png")) + sorted(images_dir.glob("*.jpg")) if images_dir.exists() else []
            scene_dir = out_dir / f"images_{label}"
            scene_dir.mkdir(parents=True, exist_ok=True)
            paths = []
            if files:
                paths = [fit_image(p, target, scene_dir / p.name) for p in files]
            else:
                from .. import muapi
                if muapi.available() and not context.get("blender"):
                    prompts = _scene_prompts_agent(sentences, style, character)
                    generated = muapi.generate_images(
                        prompts, out_dir / f"muapi_{label}", target, style_suffix=""
                    )
                    if generated:
                        paths = [fit_image(p, target, scene_dir / p.name) for p in generated]
            if not paths and context.get("comfy") and not context.get("blender"):
                from ..imggen import generate_images

                prompts = _scene_prompts_agent(sentences, style, character)
                generated = generate_images(prompts, out_dir / f"comfy_{label}", target, style_suffix="")
                if generated:
                    paths = [fit_image(p, target, scene_dir / p.name) for p in generated]
            if not paths:
                for i, (_, _, sentence) in enumerate(sentences):
                    paths.append(
                        render_placeholder(
                            sentence, i + 1, len(sentences), target,
                            scene_dir / f"scene_{i + 1:02d}.png", style=style,
                        )
                    )
            images[label] = [str(p) for p in paths]

        feedback = context.get("revision_feedback") or []
        visual_issues = [
            issue.lower()
            for item in feedback
            if item.get("quality_agent") == "QualitéVisuels"
            for issue in item.get("issues", [])
        ]
        revision_notes = []
        if visual_issues:
            # Apply a deterministic image-level correction instead of merely
            # regenerating the same prompts on every visual-QA retry.
            from PIL import Image, ImageEnhance, ImageOps

            corrected = 0
            for paths in images.values():
                for raw_path in paths:
                    path = Path(raw_path)
                    with Image.open(path) as source:
                        image = ImageOps.autocontrast(source.convert("RGB"), cutoff=1)
                        if any("plate" in issue or "contraste" in issue for issue in visual_issues):
                            image = ImageEnhance.Contrast(image).enhance(1.35)
                        image.save(path)
                        corrected += 1
            revision_notes.append(
                f"Correction visuelle appliquée : contraste/luminosité ajustés sur {corrected} image(s)"
            )

        return AgentResult(
            ok=True,
            artifacts={"images": images},
            notes=[f"{len(sentences)} scènes × {len(images)} format(s)", *revision_notes],
        )


def _scene_prompts_agent(sentences, style: str, character: str = "") -> list:
    """Prompts par scene avec style + personnage fixe (miroir de cli._scene_prompts)."""
    from ..config import MJ_STYLE_PRESETS

    base = MJ_STYLE_PRESETS.get(style, "").split(" -- ")[0]
    prompts = [s.strip().strip(".") for _, _, s in sentences]
    suffix = " ".join(part for part in (base, character) if part)
    return [f"{p} {suffix}".strip() for p in prompts] if suffix else prompts


class Monteur(Agent):
    name = "Monteur"
    role = "assemble la vidéo finale (Ken Burns, fondus, karaoké)"

    def run(self, context: dict) -> AgentResult:
        out_dir = Path(context["out_dir"])
        style = context.get("style", "dark_cinematic")
        genre = context.get("genre", "horreur")
        outputs = {}
        scene_videos = None
        feedback = context.get("revision_feedback") or []
        sync_issues = [
            issue.lower()
            for item in feedback
            if item.get("quality_agent") == "QualitéSynchro"
            for issue in item.get("issues", [])
        ]
        if sync_issues:
            from ..tts import _build_segments, _estimate_words

            words = context["segments"].get("caption_words") or []
            if any(
                marker in " ".join(sync_issues)
                for marker in ("timings non monotones", "scènes non monotones")
            ):
                words = sorted(words, key=lambda word: (word[0], word[1]))
            if not words or any("désalignement sous-titres/texte" in issue for issue in sync_issues):
                duration = float(context.get("audio_duration") or 0.0)
                words = _estimate_words(duration, context["text"])
            context["segments"] = _build_segments(context["text"], words)
        if context.get("animate"):
            from ..cli import _prepare_scene_clips  # partage la meme logique

            first_label, first_paths = next(iter(context["images"].items()))
            first_size = VERTICAL if first_label == "9x16" else HORIZONTAL
            sentences = context["segments"]["sentences"]
            scene_videos = _prepare_scene_clips(
                first_paths, out_dir / "clips_9x16", sentences, first_size, True,
                character=context.get("character", ""), comfy=context.get("comfy", False),
                blender=context.get("blender", False),
            )
        for label, paths in context["images"].items():
            size = VERTICAL if label == "9x16" else HORIZONTAL
            output = out_dir / f"final_{label}.mp4"
            render_video(
                context["voice_path"],
                context["segments"],
                paths,
                size,
                output,
                captions_on=not context.get("no_captions"),
                style=style,
                sfx_on=not context.get("no_sfx"),
                music_path=context.get("music"),
                bg_video=context.get("bg_video"),
                huss_on=(genre == "in_this_town"),
                scene_videos=scene_videos if label == "9x16" else None,
            )
            outputs[label] = str(output)
        revision_notes = []
        if sync_issues:
            revision_notes.append("Correction de synchronisation appliquée avant le nouveau rendu")
        if any(
            item.get("quality_agent") == "QualitéRendu"
            for item in feedback
        ):
            revision_notes.append("Rendu relancé après retour du contrôle qualité vidéo")
        return AgentResult(
            ok=True,
            artifacts={"outputs": outputs},
            notes=[", ".join(f"{k} → {v}" for k, v in outputs.items()), *revision_notes],
        )
