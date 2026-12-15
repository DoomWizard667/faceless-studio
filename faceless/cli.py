from __future__ import annotations

import argparse
import os
import random
import re
import sys
from pathlib import Path

from .config import (
    DEFAULT_STYLE,
    HORIZONTAL,
    MJ_STYLE_PRESETS,
    VERTICAL,
    load_env,
)
from .images import fit_image, render_placeholder
from .render import render_video
from .stories import GENRES, generate_story
from .tts import synthesize

TOPIC_SEEDS = [
    "Mon voisin laissait sa lumière allumée tous les soirs à 3h12. Un soir, j'ai compris pourquoi.",
    "L'agenda que j'ai trouvé dans la maison de ma grand-mère expliquait toutes ses absences.",
    "Je suis chauffeur de nuit. Ce que sécurité m'a montré sur la caméra m'a fait démissionner.",
    "Mon patron a viré tout le monde par mail. Il ignorait que j'avais un accès admin.",
    "On m'a offert une maison en héritage. Le notaire a refusé d'entrer avec moi.",
    "L'ascenseur de mon immeuble s'arrête au sous-sol. Il n'y a pas de sous-sol.",
    "J'ai acheté un téléphone d'occasion. L'ancien propriétaire m'envoie encore des messages.",
    "La baby-sitter a filmé la chambre de mon enfant. Je n'aurais jamais dû regarder.",
    "Ce colis est arrivé sans expéditeur. Il contenait des photos de mon salon.",
    "Le restaurant n'avait jamais de clients. Un soir, j'ai demandé pourquoi.",
]


def _pick_seed(args) -> int:
    """Seed explicite : --seed pour reproduire, sinon une graine fraiche a chaque run
    (chaque generation raconte donc une histoire nouvelle, meme hors LLM)."""
    return args.seed if getattr(args, "seed", None) is not None else random.randint(0, 2**31 - 1)


def _slug(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9àâäéèêëîïôöùûüç’' ]+", " ", text)
    text = text.replace("’", " ").replace("'", " ")
    words = re.findall(r"[a-z0-9àâäéèêëîïôöùûüç]+", text)
    return "-".join(words[:6]) or "histoire"


def _sizes(formats: str) -> list:
    sizes = []
    if "v" in formats:
        sizes.append(("9x16", VERTICAL))
    if "h" in formats:
        sizes.append(("16x9", HORIZONTAL))
    return sizes or [("9x16", VERTICAL)]


def write_srt(segments: list, path: Path) -> Path:
    def stamp(t: float) -> str:
        hours = int(t // 3600)
        minutes = int(t % 3600 // 60)
        seconds = int(t % 60)
        millis = int((t - int(t)) * 1000)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"

    lines = []
    for i, (start, end, text) in enumerate(segments, start=1):
        lines.append(str(i))
        lines.append(f"{stamp(start)} --> {stamp(end)}")
        lines.append(text)
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def save_story(story, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "story.txt").write_text(story.text, encoding="utf-8")
    (out_dir / "story.json").write_text(story.to_json(), encoding="utf-8")
    prompts = "\n".join(story.mj_prompts())
    (out_dir / "midjourney_prompts.txt").write_text(prompts, encoding="utf-8")
    return out_dir


MOTION_PROMPTS = [
    (r"cour|fuit|sprint|course|rapide|vite|derive", "the blocky character runs across the scene, camera follows"),
    (r"ballon|dribble|basket|sport|pratique|entraine", "the blocky character dribbles a basketball, camera slowly pushes in"),
    (r"dit|dire|expli|demand|repond|parle|crie|murmure|compris", "the blocky character talks with hand gestures, camera glides like a drone"),
]
_MOTION_DEFAULT = "the blocky character walks calmly, camera glides like a drone, slow push-in"


def resolve_character(explicit: str | None = None) -> str:
    """Description de personnage fixe (--character ou CHARACTER) — cohérence visuelle."""
    return (explicit or os.environ.get("CHARACTER") or "").strip()


def _motion_prompt(sentence: str, character: str = "") -> str:
    lowered = sentence.lower()
    for pattern, prompt in MOTION_PROMPTS:
        if re.search(pattern, lowered):
            return f"Blocky toy 3D Roblox style, {prompt}, no text, no logos"
    motion = f"Blocky toy 3D Roblox style, {_MOTION_DEFAULT}, no text, no logos"
    if character:
        motion = motion.replace("the blocky character", character, 1)
    return motion


def _prepare_scene_clips(image_paths: list, out_dir: Path, sentences, size, animate: bool,
                         character: str = "", comfy: bool = False, blender: bool = False) -> list | None:
    """Anime chaque scene en vrai clip video IA (--animate).
    Chaine : MuAPI Kling (payant, credits) -> Agnes AI (GRATUIT, cle gratuite
    sur platform.agnes-ai.com) -> ComfyUI local i2v (GRATUIT, sans cle) ->
    avatar procedural anime (gratuit)."""
    if not animate:
        return None
    prompts = [e[-1] if isinstance(e, tuple) else e for e in sentences]
    if blender:
        try:
            from .sceneplan import plan_from_sentences
            from .blender_engine import render_with_blender
            plan = plan_from_sentences(sentences, character=character or "blocky avatar, blue shirt, dark trousers",
                                       width=720 if size[1] > size[0] else 1280,
                                       height=1280 if size[1] > size[0] else 720)
            clips = render_with_blender(plan, out_dir / "blender", samples=int(os.environ.get("BLENDER_SAMPLES", "8")))
            print(f"   Blender : {len(clips)} clips 3D procéduraux générés")
            return clips
        except Exception as exc:
            print(f"   Blender indisponible/échec ({exc}) -> animation procédurale de secours, sans API distante")
            return None
    scenes = [image_paths[i % len(image_paths)] for i in range(len(prompts))]
    motions = [_motion_prompt(pp, character) for pp in prompts]
    from . import muapi
    if muapi.available():
        clips = muapi.generate_scene_clips(
            scenes,
            out_dir,
            motions,
            size,
        )
        if clips:
            return clips
        print("   MuAPI : 0 clip (credits ?) -> essai Agnes AI (gratuit)")
    from . import agnes
    if agnes.available():
        clips = agnes.generate_scene_clips(
            scenes,
            out_dir,
            motions,
            size,
        )
        if clips:
            print(f"   Agnes AI (gratuit) : {len(clips)} clips IA generes")
            return clips
        print("   Agnes : 0 clip -> essai ComfyUI local (gratuit)")
    if comfy:
        from . import comfyvid
        clips = comfyvid.generate_scene_clips(scenes, out_dir, motions, size)
        if clips:
            print(f"   ComfyUI i2v (local, gratuit) : {len(clips)} clips generes")
            return clips
        print("   ComfyUI i2v : 0 clip -> essai parallaxe 2.5D (gratuit, local)")
    from . import depthparallax
    if depthparallax.available():
        clips = depthparallax.generate_scene_clips(scenes, out_dir, motions, size)
        if clips:
            print(f"   Parallaxe 2.5D (profondeur reelle, local, gratuit) : {len(clips)} clips generes")
            return clips
        print("   Parallaxe 2.5D : 0 clip -> avatar anime procedural (gratuit)")
        return None
    if not muapi.available() and not agnes.available():
        print("   --animate : ni MUAPI_API_KEY, ni AGNES_API_KEY, ni serveur ComfyUI -> avatar anime procedural (gratuit)")
    return None


def _scene_prompts(sentences, style: str, character: str = "") -> list:
    """Prompt final par scene : phrase + style + personnage fixe (cohérence)."""
    from .config import MJ_STYLE_PRESETS

    base = MJ_STYLE_PRESETS.get(style, "").split(" -- ")[0]
    prompts = [e[-1] if isinstance(e, tuple) else e for e in sentences]
    prompts = [pp.strip().strip(".") for pp in prompts]
    suffix = " ".join(part for part in (base, character) if part)
    return [f"{pp} {suffix}".strip() for pp in prompts] if suffix else prompts


def _prepare_images(images_dir: Path, style_dir: Path, sentences, size, style: str,
                    comfy: bool = False, comfy_dir: Path | None = None,
                    character: str = "", local_only: bool = False) -> list:
    custom = sorted(images_dir.glob("*.png")) + sorted(images_dir.glob("*.jpg")) if images_dir.exists() else []
    if custom:
        return [fit_image(p, size, style_dir / p.name) for p in custom]
    prompts = _scene_prompts(sentences, style, character)
    from . import muapi
    if muapi.available() and not local_only:
        generated = muapi.generate_images(prompts, style_dir.parent / "muapi_images", size, style_suffix="")
        if generated:
            print(f"   MuAPI : {len(generated)} images generees")
            return [fit_image(p, size, style_dir / p.name) for p in generated]
    if comfy and comfy_dir is not None and not local_only:
        from .imggen import generate_images

        generated = generate_images(prompts, comfy_dir, size, style_suffix="")
        if generated:
            print(f"   ComfyUI : {len(generated)} images générées")
            return [fit_image(p, size, style_dir / p.name) for p in generated]
        print("   ComfyUI indisponible ou échec → moteur suivant")
    # Pollinations : images IA gratuites sans clé (tier libre 1 image / 45 s par IP)
    if not comfy and not local_only:
        from . import pollinations
        if pollinations.available():
            generated = pollinations.generate_images(prompts, style_dir.parent / "pollinations_images",
                                                     size, style_suffix="")
            if generated:
                print(f"   Pollinations (gratuit) : {len(generated)} images générées")
                fitted = {}
                for p in generated:
                    try:
                        fitted[int(p.stem.split("_")[-1])] = fit_image(p, size, style_dir / p.name)
                    except (IndexError, ValueError):
                        continue
                return [
                    fitted.get(i + 1)
                    or render_placeholder((sentences[i][-1] if isinstance(sentences[i], tuple) else sentences[i]),
                                          i + 1, len(sentences), size,
                                          style_dir / f"scene_{i + 1:02d}.png", style=style)
                    for i in range(len(sentences))
                ]
    paths = []
    for i, (_, _, sentence) in enumerate(sentences):
        paths.append(
            render_placeholder(
                sentence, i + 1, len(sentences), size, style_dir / f"scene_{i + 1:02d}.png", style=style
            )
        )
    return paths


def cmd_ideas(args):
    for i, topic in enumerate(TOPIC_SEEDS[: args.count], start=1):
        print(f"{i:02d}. {topic}")


def cmd_story(args):
    seed = _pick_seed(args)
    story = generate_story(args.topic, genre=args.genre, use_llm=args.llm, seed=seed,
                           length=getattr(args, "length", "court"))
    out_dir = save_story(story, Path(args.outdir) / _slug(args.topic))
    print(f"Histoire enregistrée dans {out_dir}")
    print("\n--- Histoire ---\n")
    print(story.text)
    print("\n--- Prompts Midjourney ---")
    for prompt in story.mj_prompts():
        print(prompt)


def _write_mj_prompts(sentences, style: str, out_dir: Path, character: str = "") -> None:
    base = MJ_STYLE_PRESETS.get(style, MJ_STYLE_PRESETS["dark_cinematic"])
    if character:
        base = f"{base}, {character}"
    lines = []
    for i, entry in enumerate(sentences):
        sentence = entry[-1] if isinstance(entry, tuple) else entry
        excerpt = sentence.strip().strip(".")
        if len(excerpt) > 90:
            excerpt = excerpt[:90].rsplit(" ", 1)[0]
        lines.append(f"{i + 1}. {base} -- {excerpt} --ar 9:16 --style raw --v 7")
    (out_dir / "midjourney_prompts.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _resolve_music(choice, slug):
    if not choice or choice == "none":
        return None
    if choice == "auto":
        from .music import pick_track

        return pick_track(slug)
    path = Path(choice)
    return path if path.exists() else None


def cmd_video(args):
    load_env()
    out_dir = Path(args.outdir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.file:
        text = Path(args.file).read_text(encoding="utf-8").strip()
    else:
        text = args.text
    voice_path = Path(args.voice) if args.voice else out_dir / "voice.mp3"
    if voice_path.exists() and not args.voice:
        voice_path = out_dir / "voice.mp3"
        print(f"Voix existante réutilisée : {voice_path}")
        segments = _estimate_from_audio(voice_path, text)
    elif voice_path.exists():
        print(f"Voix fournie : {voice_path}")
        segments = _estimate_from_audio(voice_path, text)
    else:
        print("Génération de la voix off...")
        segments = synthesize(text, voice_path, voice=args.voice_name, engine=getattr(args, "tts", None))
    write_srt(segments["captions"] or segments["sentences"], out_dir / "captions.srt")
    write_srt(segments["sentences"], out_dir / "sentences.srt")
    character = resolve_character(getattr(args, "character", None))
    _write_mj_prompts(segments["sentences"], args.style, out_dir, character)
    music_path = _resolve_music(args.music, out_dir.name)
    animate = getattr(args, "animate", False) or getattr(args, "blender", False)
    scene_clips_9x16 = None
    if animate:
        first_images = _prepare_images(Path(args.images) if args.images else Path("/nonexistent"),
                                       out_dir / "images_9x16", segments["sentences"], VERTICAL, args.style,
                                       comfy=getattr(args, "comfy", False), comfy_dir=out_dir / "comfy_9x16",
                                       character=character, local_only=getattr(args, "blender", False))
        scene_clips_9x16 = _prepare_scene_clips(first_images, out_dir / "clips_9x16",
                                                segments["sentences"], VERTICAL, animate,
                                                character=character, comfy=getattr(args, "comfy", False), blender=getattr(args, "blender", False))
        if scene_clips_9x16:
            print(f"   {len(scene_clips_9x16)} clips 3D animes (i2v)")
    for label, size in _sizes(args.formats):
        target = VERTICAL if size[1] > size[0] else HORIZONTAL
        output = out_dir / f"final_{label}.mp4"
        print(f"Rendu {label} → {output}")

        render_video(
            voice_path,
            segments,
            _prepare_images(Path(args.images) if args.images else Path("/nonexistent"),
                            out_dir / f"images_{label}", segments["sentences"], target, args.style,
                            comfy=getattr(args, "comfy", False), comfy_dir=out_dir / f"comfy_{label}",
                            character=character),
            target,
            output,
            captions_on=not args.no_captions,
            style=args.style,
            sfx_on=not args.no_sfx,
            music_path=music_path,
            bg_video=getattr(args, "bg_video", None),
            huss_on=(getattr(args, "genre", None) == "in_this_town"),
            scene_videos=scene_clips_9x16 if target == VERTICAL else None,
        )
        from . import smooth
        smooth.smooth_all([output])
    print(f"Terminé : {out_dir}")


def _estimate_from_audio(voice_path, text):
    from .timing import align_words
    from .tts import _build_segments, _estimate_segments

    words = align_words(Path(voice_path), text=text)
    if words:
        return _build_segments(text, words)
    return _estimate_segments(Path(voice_path), text)


def cmd_pipeline(args):
    load_env()
    seed = _pick_seed(args)
    story = generate_story(args.topic, genre=args.genre, use_llm=args.llm, seed=seed,
                           length=getattr(args, "length", "court"))
    out_dir = Path(args.outdir) / _slug(args.topic)
    save_story(story, out_dir)
    print(f"[1/4] Histoire inédite prête (seed {seed}) → {out_dir / 'story.txt'}")
    voice_path = out_dir / "voice.mp3"
    print("[2/4] Voix off...")
    segments = synthesize(story.text, voice_path, voice=args.voice_name, engine=getattr(args, "tts", None))
    write_srt(segments["captions"] or segments["sentences"], out_dir / "captions.srt")
    write_srt(segments["sentences"], out_dir / "sentences.srt")
    character = resolve_character(getattr(args, "character", None))
    _write_mj_prompts(segments["sentences"], args.style, out_dir, character)
    print("[3/4] Images + rendu...")
    music_path = _resolve_music(args.music, _slug(args.topic))
    animate = getattr(args, "animate", False) or getattr(args, "blender", False)
    scene_clips_9x16 = None
    if animate:
        first_images = _prepare_images(
            Path(args.images) if args.images else Path("/nonexistent"),
            out_dir / "images_9x16", segments["sentences"], VERTICAL, args.style,
            comfy=getattr(args, "comfy", False), comfy_dir=out_dir / "comfy_9x16",
            character=character,
            local_only=getattr(args, "blender", False),
        )
        scene_clips_9x16 = _prepare_scene_clips(first_images, out_dir / "clips_9x16",
                                                segments["sentences"], VERTICAL, animate,
                                                character=character, comfy=getattr(args, "comfy", False), blender=getattr(args, "blender", False))
        if scene_clips_9x16:
            print(f"   {len(scene_clips_9x16)} clips 3D animes (i2v)")
    for label, size in _sizes(args.formats):
        target = VERTICAL if size[1] > size[0] else HORIZONTAL
        output = out_dir / f"final_{label}.mp4"
        print(f"  Rendu {label} → {output}")
        render_video(
            voice_path,
            segments,
            _prepare_images(
                Path(args.images) if args.images else Path("/nonexistent"),
                out_dir / f"images_{label}",
                segments["sentences"],
                target,
                args.style,
                comfy=getattr(args, "comfy", False),
                comfy_dir=out_dir / f"comfy_{label}",
                character=character,
                local_only=getattr(args, "blender", False),
            ),
            target,
            output,
            captions_on=not args.no_captions,
            style=args.style,
            sfx_on=not args.no_sfx,
            music_path=music_path,
            bg_video=getattr(args, "bg_video", None),
            huss_on=(args.genre == "in_this_town"),
            scene_videos=scene_clips_9x16 if target == VERTICAL else None,
        )
        from . import smooth
        smooth.smooth_all([output])
    print(f"[4/4] Terminé : {out_dir}")


def cmd_agents(args):
    from .agents import Realisateur

    load_env()
    out_dir = Path(args.outdir) / _slug(args.topic)
    realisateur = Realisateur()
    print("🎬 Réalisateur : assemblement de l'équipe d'agents")
    print("   Créateurs : Scripteur · VoixOff · Artiste · Monteur")
    print("   Qualité  : Histoire · Voix · Visuels · Synchro · Rendu")
    seed = _pick_seed(args)
    print(f"   Graine : {seed} (histoire inédite à chaque run)")
    ok = realisateur.produce(
        {
            "topic": args.topic,
            "genre": args.genre,
            "seed": seed,
            "attempt": 0,
            "use_llm": args.llm,
            "formats": args.formats,
            "style": args.style,
            "voice_name": args.voice_name,
            "images_dir": args.images,
            "no_captions": args.no_captions,
            "no_sfx": args.no_sfx,
            "music": _resolve_music(args.music, _slug(args.topic)),
            "tts_engine": getattr(args, "tts", None),
            "length": getattr(args, "length", "court"),
            "comfy": getattr(args, "comfy", False),
            "bg_video": getattr(args, "bg_video", None),
            "animate": getattr(args, "animate", False) or getattr(args, "blender", False),
            "blender": getattr(args, "blender", False),
            "character": resolve_character(getattr(args, "character", None)),
        },
        out_dir,
    )
    if ok:
        print(f"\n✅ Production validée par le contrôle qualité : {out_dir}")
    else:
        print(f"\n❌ Production bloquée par le contrôle qualité — voir {out_dir / 'qc_report.json'}")
        raise SystemExit(1)


def cmd_qcvideo(args):
    from .videoqc import main_audit

    code = main_audit(args.dir, frames=args.frames)
    raise SystemExit(code)


def cmd_qcvisual(args):
    from .visual_qc import write_report

    report = write_report(args.dir, samples=args.samples)
    print(f"Rapport visuel heuristique enregistré : {report}")
    data = __import__("json").loads(report.read_text(encoding="utf-8"))
    for video in data["videos"]:
        print(f"  {Path(video['file']).name}: mouvement={video['motion_proxy_0_1']:.2f}, "
              f"intervalles statiques={video['static_interval_ratio']:.0%}")
        for issue in video["issues"]:
            print(f"    ⚠ {issue}")
    print("Attention : ces mesures ne jugent pas la cohérence du personnage ni la qualité artistique.")


def cmd_muapi(args):
    """Génère un asset image via MuAPI (test de clé ou visuel à l'unité)."""
    from . import muapi

    load_env()
    if not muapi.available():
        print("❌ MUAPI_API_KEY absente — ajoutez-la dans .env (voir .env.example)")
        raise SystemExit(1)
    w, h = (int(x) for x in str(args.size).lower().split("x"))
    aspect = args.ratio or muapi._aspect_ratio((w, h))
    endpoint = args.model or muapi.env("MUAPI_MODEL", muapi.DEFAULT_T2I)
    print(f"🎨 MuAPI {endpoint} ({aspect}) …")
    paths = muapi.generate_images(
        [args.prompt], Path(args.out).resolve().parent,
        (w, h), model=endpoint,
    )
    if not paths:
        print("❌ Génération échouée (voir message ci-dessus)")
        raise SystemExit(1)
    if str(args.out) != str(paths[0]):
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(paths[0]).replace(args.out)
    print(f"✅ Image écrite : {args.out}")


def _upsert_env_lines(updates: dict) -> Path:
    """Met à jour ou crée .env avec les couples clé=valeur donnés."""
    env_path = Path(".env")
    lines = []
    if env_path.exists():
        lines = [line for line in env_path.read_text(encoding="utf-8").splitlines()]
    new_keys = set(updates)
    kept = []
    for line in lines:
        stripped = line.strip()
        key = stripped.split("=", 1)[0].strip() if "=" in stripped else ""
        if key in new_keys:
            continue
        kept.append(line)
    for key, value in updates.items():
        kept.append(f"{key}={value}")
    env_path.write_text("\n".join(kept).rstrip("\n") + "\n", encoding="utf-8")
    return env_path


def cmd_llmsetup(args):
    """Configure le scripteur LLM (FreeLLMAPI, Ollama, Mistral…) et écrit .env."""
    from .llm import detect_router, llm_models, llm_smoke_test

    load_env()
    import os

    base_url = (args.url or os.environ.get("LLM_BASE_URL", "")).strip()
    api_key = (args.api_key or os.environ.get("LLM_API_KEY", "")).strip()
    if not base_url:
        print("🔎 Aucun LLM_BASE_URL fourni — détection d'un routeur FreeLLMAPI local…")
        base_url = detect_router() or ""
        if base_url:
            print(f"✅ Routeur détecté : {base_url}")
        else:
            print("❌ Aucun routeur local détecté (http://localhost:3001/v1, :31415).")
            print("   Installez FreeLLMAPI : curl -fsSL https://freellmapi.co/install.sh | bash")
            raise SystemExit(1)
    if not api_key:
        print("❌ Clé unifiée absente.")
        print("   FreeLLMAPI → http://localhost:3001, page 'Keys', copiez la clé 'freellmapi-…'")
        print("   Puis relancez : python -m faceless.cli llmsetup --api-key freellmapi-…")
        raise SystemExit(1)
    model = (args.model or "auto").strip()
    print(f"🔗 Endpoint : {base_url}  (modèle : {model})")
    try:
        models = llm_models(base_url, api_key)
        print(f"✅ /models OK — {len(models)} modèles exposés")
    except Exception as exc:
        print(f"❌ /models injoignable : {exc}")
        raise SystemExit(1)
    try:
        reply = llm_smoke_test(base_url, api_key, model)
        print(f"✅ Complétion de test (modèle '{model}') → {reply.strip()[:60]!r}")
    except Exception as exc:
        print(f"❌ /chat/completions en échec sur '{model}' : {exc}")
        raise SystemExit(1)
    env_path = _upsert_env_lines(
        {"LLM_API_KEY": api_key, "LLM_BASE_URL": base_url, "LLM_MODEL": model}
    )
    print(f"💾 Configuration écrite dans {env_path} :")
    print(f"   LLM_BASE_URL={base_url}")
    print(f"   LLM_MODEL={model}")
    print("🎉 Scripteur LLM opérationnel — utilisez --llm dans story / pipeline / agents.")


def cmd_llmcheck(args):
    """Vérifie que le scripteur LLM est joignable (FreeLLMAPI, Ollama, Mistral…)."""
    from .llm import llm_models, llm_smoke_test, resolve_llm

    load_env()
    base_url, api_key, model = resolve_llm()
    if not api_key:
        from .llm import detect_router

        detected = detect_router()
        if detected:
            print(f"❌ Routeur FreeLLMAPI détecté ({detected}) mais clé unifiée absente.")
            print("   Dashboard → page 'Keys' → copiez la clé 'freellmapi-…' puis :")
            print("   python -m faceless.cli llmsetup --api-key freellmapi-…")
        else:
            print("❌ Aucune clé LLM (LLM_API_KEY) et aucun routeur FreeLLMAPI local détecté.")
            print("   Configurez en une commande : python -m faceless.cli llmsetup --api-key freellmapi-…")
        raise SystemExit(1)
    origin = "auto-détecté" if "LLM_BASE_URL" not in __import__("os").environ else "configuré"
    print(f"🔗 Endpoint : {base_url} ({origin})  (modèle : {model})")
    try:
        models = llm_models(base_url, api_key)
    except Exception as exc:
        print(f"❌ /models injoignable : {exc}")
        print("   → serveur lancé ? clé unifiée correcte ? port ouvert ?")
        raise SystemExit(1)
    print(f"✅ /models OK — {len(models)} modèles exposés")
    shown = [m for m in models if m][: args.limit]
    for m in shown:
        print(f"   • {m}")
    if len(models) > args.limit:
        print(f"   … et {len(models) - args.limit} autres")
    target = model or ("auto" if "auto" in models else (models[0] if models else ""))
    if not args.no_call:
        try:
            reply = llm_smoke_test(base_url, api_key, target)
            print(f"✅ Complétion de test (modèle '{target}') → {reply.strip()[:60]!r}")
        except Exception as exc:
            print(f"❌ /chat/completions en échec sur '{target}' : {exc}")
            raise SystemExit(1)
    print("🎉 Scripteur LLM opérationnel — utilisez --llm dans story / pipeline / agents.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="faceless",
        description="Studio faceless : histoires IA → vidéos TikTok/YouTube sans montrer votre visage.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    ideas = sub.add_parser("ideas", help="Lister des idées de vidéos")
    ideas.add_argument("--count", type=int, default=10)
    ideas.set_defaults(func=cmd_ideas)

    story_p = sub.add_parser("story", help="Générer une histoire + prompts Midjourney")
    story_p.add_argument("--topic", required=True)
    story_p.add_argument("--genre", default="horreur", choices=GENRES)
    story_p.add_argument("--llm", action="store_true", help="Utiliser un LLM (clé API requise)")
    story_p.add_argument("--seed", type=int, default=None)
    story_p.add_argument("--length", default="court", choices=["court", "1min"], help="durée cible de l'histoire")
    story_p.add_argument("--outdir", default="out")
    story_p.set_defaults(func=cmd_story)

    video_p = sub.add_parser("video", help="Texte existant → vidéo (TTS + images + montage)")
    video_p.add_argument("--text", default=None)
    video_p.add_argument("--file", default=None, help="Fichier .txt du texte")
    video_p.add_argument("--voice", default=None, help="MP3 existant à réutiliser")
    video_p.add_argument("--voice-name", default=None, help="Voix Edge-TTS (ex: fr-FR-VivienneMultilingualNeural)")
    video_p.add_argument("--images", default=None, help="Dossier d'images (01.png, 02.png…) sinon placeholders")
    video_p.add_argument("--style", default=DEFAULT_STYLE)
    video_p.add_argument("--formats", default="v", help="v=9:16, h=16:9, vh=les deux")
    video_p.add_argument("--no-captions", action="store_true")
    video_p.add_argument("--no-sfx", action="store_true", help="Désactiver le design sonore")
    video_p.add_argument("--music", default="auto", help="auto (piste CC0 par défaut) / none / fichier audio")
    video_p.add_argument("--tts", default="auto", choices=["auto", "edge", "piper", "kokoro", "elevenlabs"], help="moteur de voix : auto (Piper/Kokoro locaux si dispo) / edge / piper / kokoro / elevenlabs")
    video_p.add_argument("--comfy", action="store_true", help="générer les images via un serveur ComfyUI local (COMFY_URL) sinon placeholders")
    video_p.add_argument("--animate", action="store_true", help="activer l'animation des scènes")
    video_p.add_argument("--blender", action="store_true", help="utiliser le moteur 3D procédural Blender (nécessite Blender installé) ; implique --animate")
    video_p.add_argument("--character", default=None, help="description fixe du personnage (cohérence visuelle entre scenes), ou CHARACTER dans .env")
    video_p.add_argument("--genre", default=None, choices=GENRES, help="genre du texte fourni (--file/--text) : active les effets du genre, ex. le souffle « huss » d'In This Town")
    video_p.add_argument("--bg-video", default=None, help="vidéo de fond type gameplay (split-screen brainrot) : boucle, recadrée, assombrie sous la voix et les sous-titres")
    video_p.add_argument("--length", default="court", choices=["court", "1min"], help="durée cible de l'histoire")
    video_p.add_argument("--outdir", default="out")
    video_p.set_defaults(func=cmd_video)

    pipe = sub.add_parser("pipeline", help="De l'idée au MP4 : histoire + voix + images + montage")
    pipe.add_argument("--topic", required=True)
    pipe.add_argument("--genre", default="horreur", choices=GENRES)
    pipe.add_argument("--llm", action="store_true")
    pipe.add_argument("--seed", type=int, default=None)
    pipe.add_argument("--voice-name", default=None)
    pipe.add_argument("--images", default=None)
    pipe.add_argument("--style", default=DEFAULT_STYLE)
    pipe.add_argument("--formats", default="vh")
    pipe.add_argument("--no-captions", action="store_true")
    pipe.add_argument("--no-sfx", action="store_true", help="Désactiver le design sonore")
    pipe.add_argument("--music", default="auto", help="auto (piste CC0 par défaut) / none / fichier audio")
    pipe.add_argument("--tts", default="auto", choices=["auto", "edge", "piper", "kokoro", "elevenlabs"], help="moteur de voix : auto (Piper/Kokoro locaux si dispo) / edge / piper / kokoro / elevenlabs")
    pipe.add_argument("--comfy", action="store_true", help="générer les images via un serveur ComfyUI local (COMFY_URL) sinon placeholders")
    pipe.add_argument("--animate", action="store_true", help="activer l'animation des scènes")
    pipe.add_argument("--blender", action="store_true", help="utiliser le moteur 3D procédural Blender (nécessite Blender installé) ; implique --animate")
    pipe.add_argument("--character", default=None, help="description fixe du personnage (cohérence visuelle entre scenes), ou CHARACTER dans .env")
    pipe.add_argument("--bg-video", default=None, help="vidéo de fond type gameplay (split-screen brainrot) : boucle, recadrée, assombrie sous la voix et les sous-titres")
    pipe.add_argument("--length", default="court", choices=["court", "1min"], help="durée cible de l'histoire")
    pipe.add_argument("--outdir", default="out")
    pipe.set_defaults(func=cmd_pipeline)

    agents_p = sub.add_parser("agents", help="Production par équipe d'agents avec contrôles qualité")
    agents_p.add_argument("--topic", required=True)
    agents_p.add_argument("--genre", default="horreur", choices=GENRES)
    agents_p.add_argument("--llm", action="store_true")
    agents_p.add_argument("--seed", type=int, default=None)
    agents_p.add_argument("--voice-name", default=None)
    agents_p.add_argument("--images", default=None)
    agents_p.add_argument("--style", default=DEFAULT_STYLE)
    agents_p.add_argument("--formats", default="vh")
    agents_p.add_argument("--no-captions", action="store_true")
    agents_p.add_argument("--no-sfx", action="store_true", help="Désactiver le design sonore")
    agents_p.add_argument("--music", default="auto", help="auto (piste CC0 par défaut) / none / fichier audio")
    agents_p.add_argument("--tts", default="auto", choices=["auto", "edge", "piper", "kokoro", "elevenlabs"], help="moteur de voix : auto (Piper/Kokoro locaux si dispo) / edge / piper / kokoro / elevenlabs")
    agents_p.add_argument("--comfy", action="store_true", help="générer les images via un serveur ComfyUI local (COMFY_URL) sinon placeholders")
    agents_p.add_argument("--animate", action="store_true", help="activer l'animation des scènes")
    agents_p.add_argument("--blender", action="store_true", help="utiliser le moteur 3D procédural Blender (nécessite Blender installé) ; implique --animate")
    agents_p.add_argument("--character", default=None, help="description fixe du personnage (cohérence visuelle entre scenes), ou CHARACTER dans .env")
    agents_p.add_argument("--bg-video", default=None, help="vidéo de fond type gameplay (split-screen brainrot) : boucle, recadrée, assombrie sous la voix et les sous-titres")
    agents_p.add_argument("--length", default="court", choices=["court", "1min"], help="durée cible de l'histoire")
    agents_p.add_argument("--outdir", default="out")
    agents_p.set_defaults(func=cmd_agents)

    qc_p = sub.add_parser("qcvideo", help="Auditer la qualité de vidéos déjà rendues (frames, SRT, audio)")
    qc_p.add_argument("--dir", required=True, help="Dossier contenant les MP4 (ex: examples/demo)")
    qc_p.add_argument("--frames", type=int, default=8)
    qc_p.set_defaults(func=cmd_qcvideo)

    visual_qc_p = sub.add_parser("qcvisual", help="Mesurer le mouvement et quelques indicateurs visuels des MP4")
    visual_qc_p.add_argument("--dir", required=True, help="Dossier contenant les MP4 à auditer")
    visual_qc_p.add_argument("--samples", type=int, default=12)
    visual_qc_p.set_defaults(func=cmd_qcvisual)

    llm_p = sub.add_parser("llmcheck", help="Tester la connexion au scripteur LLM (FreeLLMAPI, Ollama, Mistral…)")
    llm_p.add_argument("--limit", type=int, default=10, help="Nombre de modèles à afficher")
    llm_p.add_argument("--no-call", action="store_true", help="Lister les modèles sans complétion de test")
    llm_p.set_defaults(func=cmd_llmcheck)

    setup_p = sub.add_parser("llmsetup", help="Configurer le scripteur LLM et écrire .env (FreeLLMAPI, Ollama, Mistral…)")
    setup_p.add_argument("--url", default=None, help="Base URL OpenAI-compatible (défaut : auto-détection FreeLLMAPI)")
    setup_p.add_argument("--api-key", default=None, help="Clé API (clé unifiée 'freellmapi-…' ou 'ollama')")
    setup_p.add_argument("--model", default="auto", help="Modèle ('auto' laisse le routeur choisir)")
    setup_p.set_defaults(func=cmd_llmsetup)

    muapi_p = sub.add_parser("muapi", help="Générer un asset via MuAPI (images IA — protocole Open-Generative-AI)")
    muapi_p.add_argument("--prompt", required=True, help="Prompt de l'image")
    muapi_p.add_argument("--out", default="muapi_out.png", help="Fichier de sortie (.png)")
    muapi_p.add_argument("--model", default=None, help="Endpoint MuAPI (défaut : MUAPI_MODEL ou flux-dev-image)")
    muapi_p.add_argument("--ratio", default=None, choices=["9:16", "16:9", "1:1"], help="Ratio forcé (défaut : auto selon --size)")
    muapi_p.add_argument("--size", default="1080x1920", help="Taille cible WxH (déduit le ratio si --ratio absent)")
    muapi_p.set_defaults(func=cmd_muapi)

    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
