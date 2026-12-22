# Faceless Studio

Pipeline complet pour créer une chaîne TikTok / YouTube Shorts "faceless" d'histoires
vampirisantes, sans montrer votre visage ni utiliser votre voix.

De l'idée au MP4 : **histoire → voix off → images → sous-titres → vidéo**.

## Installation

```bash
pip install -r requirements.txt
```

Tout fonctionne **gratuitement** (voix Edge-TTS, images générées localement, ffmpeg inclus via pip).
Options payantes optionnelles : voir `.env.example`.

## Utilisation

### 1. Trouver des idées

```bash
python -m faceless.cli ideas --count 10
```

### 2. Générer une histoire + prompts Midjourney

```bash
python -m faceless.cli story --topic "Le voisin qui allumait sa lumière à 3h12" --genre horreur
```

Genres : `horreur`, `revanche`, `mystere`, `malaise`, `in_this_town` (format viral « In This Town » :
règle énoncée → petit exemple → exemple énorme → « Sauf moi » → twist, calibré TikTok).
Avec `.env` configuré (`LLM_API_KEY`), ajoutez `--llm` pour des histoires uniques via API.

### 3. Pipeline complet (histoire → 2 MP4)

```bash
python -m faceless.cli pipeline --topic "L'agenda de ma grand-mère" --formats vh
```

### 4. Mode équipe d'agents (recommandé)

```bash
python -m faceless.cli agents --topic "L'agenda de ma grand-mère" --formats vh
```

Pour des vidéos d'**1 minute** (~160 mots, le format TikTok optimal) :

```bash
python -m faceless.cli pipeline --topic "..." --length 1min --formats v
```

Options autonomes : `--tts auto|edge|piper|elevenlabs` (Piper = voix locale offline,
licence MIT, commerciale), `--comfy` (images via un serveur ComfyUI local si lancé),
`--bg-video video.mp3|mp4` (fond type gameplay en boucle, style split-screen « brainrot » :
recadré cover, assombri sous la voix et les sous-titres — le texte reste le héros de l'écran)
et la **clé MuAPI** dans `.env` (visuels IA cloud type Flux — voir « Écosystème »).

**Priorité des moteurs d'images** : vos images custom (`--images`) → MuAPI (si `MUAPI_API_KEY`)
→ ComfyUI (si lancé + `--comfy`) → placeholders procéduraux intégrés. Sans aucune clé ni serveur,
tout reste 100 % gratuit et fonctionnel.

**Histoires toujours inédites** : chaque run `pipeline` / `agents` tire une graine fraîche
(la graine s'affiche, et `--seed N` permet de reproduire une histoire à l'identique). Via
FreeLLMAPI/Ollama (`--llm`), le scripteur écrit en plus une histoire réellement unique à chaque fois.

Chaque vidéo est produite par une équipe spécialisée, supervisée par un `Réalisateur` :

| Agent | Rôle |
|---|---|
| **Scripteur** | écrit l'histoire (hook, tension, chute) — régénérée automatiquement si refusée |
| **VoixOff** | voix off + timings mot à mot |
| **Artiste** | visuels de chaque scène (placeholders procéduraux ou vos images Midjourney) |
| **Monteur** | assemblage final (Ken Burns, fondus, karaoké, barre de progression, stickers, fond gameplay) |

| Contrôle qualité | Sécurité vérifiée |
|---|---|
| **QualitéHistoire** | hook ≤ 16 mots, ≥ 120 mots, pas de clichés, structure |
| **QualitéVoix** | débit 110-210 mots/min, durée cohérente |
| **QualitéVisuels** | aucune scène vide/invisible, contraste suffisant |
| **QualitéSynchro** | timings monotones, texte ↔ sous-titres alignés |
| **QualitéRendu** | durée = audio, résolution exacte, fps 24, poids minimal |

Un échec déclenche une reprise (l'histoire est régénérée avec une nouvelle graine, jusqu'à 3 essais).
Le rapport complet est écrit dans `out/<slug>/qc_report.json`.

Sorties dans `out/<slug>/` :

| Fichier | Description |
|---|---|
| `story.txt` / `story.json` | Histoire (texte brut + données structurées) |
| `midjourney_prompts.txt` | Un prompt par scène, style cohérent, `--ar 9:16` |
| `voice.mp3` | Voix off |
| `captions.srt` / `sentences.srt` | Sous-titres importables ailleurs |
| `images_9x16/` `images_16x9/` | Visuels de chaque scène |
| `final_9x16.mp4` | TikTok / Shorts / Reels |
| `final_16x9.mp4` | YouTube classique |

### Utiliser vos propres images Midjourney

1. Générez l'histoire (`story`) puis les images dans Midjourney avec `midjourney_prompts.txt`
2. Placez-les dans un dossier nommées `01.png`, `02.png`…
3. Lancez :

```bash
python -m faceless.cli video --file out/<slug>/story.txt --images mon_dossier --formats vh
```

Les images sont automatiquement recadrées (cover) aux deux formats.

## Rendu visuel et sonore inclus

Chaque vidéo est composée automatiquement par un **moteur de décors procéduraux avancé** :
scènes en perspective (sols avec lignes de fuite, murs à moulures, couloirs à portes latérales,
escaliers avec rambarde, maisons à fumée de cheminée, skylines sur 3 plans de profondeur),
**atmosphère volumétrique** (brouillard bruité multi-bandes, rayons de lumière, halos, voiles
de brume au sol), **étalonnage cinéma** (split-toning ombres/lumière, courbe en S, bloom sur les
hautes lumières, aberration chromatique, grain, vignette), **motifs choisis selon le contenu de
chaque phrase** (porte, escaliers, fenêtre, maison, téléphone, couloir, skyline, yeux,
silhouettes…) et **personnages construits** : silhouettes à épaules, bras et jambes avec double
rim light d'intensité contrastée, ombre portée au sol, paires face-à-face, yeux détaillés
(iris, reflet, obscurité ambiante), smartphone avec bulles de messages et pouce — le karaoké
reste le seul bloc de texte à l'écran.

Du mouvement partout pour accrocher l'œil : effet Ken Burns renforcé (zoom 1,24×, pan latéral
alterné **combiné à une dérive verticale sinusoïdale** et une respiration d'échelle),
**transitions variées** (fondu, zoom punch, slide), double couche de **particules flottantes**
(fines + gros points flous), punch d'échelle d'ouverture, barre de progression, et sous-titres
karaoké avec mot actif surligné, **pop d'échelle** et flottement vertical (style CapCut).

### Calage sur les reels viraux (mesures issues de 6 vidéos de référence)

Le rendu applique désormais les standards **mesurés** sur les vidéos « In This Town » qui
marchent (voir `references/REFERENCES.md` et `references/_analysis/RAPPORT_STYLE.md`) :

- **Mastering audio -14 LUFS / plafond -2 dBTP** (loudnorm ffmpeg 2 passes + limiteur) —
  la même loudness intégrée que les 6 références (-14.1/-14.2 LUFS), mur de son continu
  grâce à la musique CC0 permanente sous la voix ;
- **Sous-titres jaunes vifs contour noir épais** en minuscules, mot-clé en **blanc**
  (style blocky : jaune `#FFDE31`, sans karaoké progressif, chunks nets de 3 mots) ;
- **Durée cible 90-110 s** pour le genre `in_this_town` (`--length 1min` ajoute 5 beats
  d'escalade au lieu de 2 — les références durent 1:31 à 2:39, pas 60 s) ;
- **Palette `blocky_town` saturée** (×1.22) : plein jour, ciel bleu, herbe verte — le
  contraste histoire inquiétante / visuel enfantin qui fait le sel de la niche.

### Personnages qui bougent (codes viraux « In This Town »)

En styles blocky/cartoon, **le même avatar « moi » traverse chaque scène** en action réelle :
marche, course, dribble de basket ou gestes de parole selon les mots de la phrase — foulée
alternée, respiration, clignement, pop d'entrée (squash), **ombre de contact** au sol, pieds
ancrés. C'est ce que font les reels viraux : la caméra glisse comme un drone et le personnage
agit en permanence. En genre `in_this_town`, le **souffle « huss, huss, huss »** (signature
sonore du format) est synthétisé entre les scènes.

**Niveau au-dessus avec une clé** : `--animate` envoie chaque scène à un modèle
image-to-video (Kling 2.1 via MuAPI — protocole d'[Open-Generative-AI](https://github.com/Anil-matcha/Open-Generative-AI))
pour de **vrais clips 3D animés** (caméra drone, personnage qui court/dribble), recadrés cover
et bouclés sur la durée de la scène.

**Chaîne i2v gratuite à 3 étages** (`--animate`, repli automatique à chaque étage) :
MuAPI Kling (payant, si clé) → **Agnes AI** (gratuit, `AGNES_API_KEY`) → **ComfyUI local**
(gratuit, sans clé, `--comfy` + serveur lancé) → avatar procédural animé (gratuit, intégré).

#### Clips i2v 100 % locaux via ComfyUI (LTX-Video)

Si un serveur [ComfyUI](https://github.com/comfyanonymous/ComfyUI) tourne avec un checkpoint
image-to-video (LTX-Video recommandé, Apache-2.0), `--comfy --animate` génère les clips
**en local, gratuitement et sans aucune clé** :

1. Placez le checkpoint dans `ComfyUI/models/checkpoints/` (ex. `ltx-video-2b-v0.9.safetensors`)
2. Lancez ComfyUI, puis :

```bash
python -m faceless.cli pipeline --topic "..." --animate --comfy --formats v
```

Le workflow LTX (noeuds natifs `LTXVImgToVideo`/`LTXVSampler` → `CreateVideo`/`SaveVideo`)
est construit automatiquement. Pour un workflow custom : exportez-le depuis l'interface
ComfyUI (format API), remplacez les valeurs par les jetons `{{PROMPT}}`, `{{IMAGE}}`,
`{{SEED}}`, `{{WIDTH}}`, `{{HEIGHT}}`, `{{FRAMES}}` puis pointez `COMFY_I2V_WORKFLOW` dessus
(voir `.env.example`). Autre checkpoint : `COMFY_I2V_CHECKPOINT`.

#### Cohérence du personnage (`--character`)

Les modèles t2i/i2v ne réutilisent pas spontanément le même personnage d'une scène à l'autre.
`--character "un garçon de 12 ans en hoodie bleu et jean"` (ou `CHARACTER` dans `.env`)
**injecte cette description dans tous les prompts** — images de scènes, prompts Midjourney
du dossier et clips i2v — pour un même avatar reconnaissable sur toute la vidéo.

#### Voix off : Kokoro local (optionnel)

Troisième moteur de voix 100 % local en plus de Piper et Edge-TTS :
[Kokoro-82M](https://github.com/hexgrad/kokoro) (Apache-2.0, ultra-léger, voix `ff_siwis`) :

```bash
pip install 'faceless-studio[kokoro]'   # ou pip install kokoro soundfile
python -m faceless.cli pipeline --topic "..." --tts kokoro
```

En `--tts auto`, la chaîne est : Piper → Kokoro → Edge-TTS (premier disponible).

Le tout avec un **design sonore synthétisé** : ambiance sombre continue, whoosh à chaque
transition de scène, boom d'impact à l'ouverture et à la chute (désactivable avec `--no-sfx`),
et une **musique de fond libre de droits (CC0)** sélectionnée automatiquement selon le sujet
et mixée sous la voix avec fondu entrée/sortie : deux pistes fournies dans `assets/music/`
(crédits dans [`assets/music/CREDITS.md`](assets/music/CREDITS.md)) — déposez-y vos propres
fichiers .mp3/.ogg/.wav pour les utiliser ; `--music none` désactive, `--music fichier.mp3`
impose une piste (choix automatique par défaut via le hash du sujet).

#### Parallaxe 2.5D : profondeur réelle (anti-diaporama, local, gratuit)

Moteur de secours **nouveau** dans la chaîne `--animate` (après Agnes/ComfyUI) :
[`Depth-Anything-V2`](https://github.com/DepthAnything/Depth-Anything-V2) (Apache-2.0)
estime la **profondeur de chaque scène** en local (CPU, modèle Small ~100 Mo auto-téléchargé),
puis `faceless/depthparallax.py` re-rend la scène par **warp inverse** : les pixels proches
bougent plus que les lointains + zoom lent → une vraie sensation de volume et de caméra libre
au lieu d'un panoramique plat sur image fixe.

```bash
python -m faceless.cli pipeline --topic "..." --animate --formats v   # s'active tout seul si Agnes/ComfyUI absents
# PARALLAX_FPS=16   (défaut 24 ; moins de frames = rendu plus rapide en CPU)
# PARALLAX_AMPLITUDE=0.03  (amplitude du parallaxe, fraction de la largeur)
```

#### Lissage opt-in : interpolation de frames (30 fps)

`faceless/smooth.py` interpole des frames intermédiaires via **ffmpeg minterpolate** (mci)
pour supprimer la dernière impression de diaporama. **Opt-in** (`SMOOTH_FPS=30`) car le rendu
par défaut reste 24 fps (gate QC ≥ 23 fps, 30 fps reste valide) et le coût CPU est important :

```bash
SMOOTH_FPS=30 python -m faceless.cli pipeline --topic "..." --animate --formats v
```

Alternative GPU nettement supérieure (non intégrée, voir roadmap ci-dessous) :
[hzwer/Practical-RIFE](https://github.com/hzwer/Practical-RIFE) (1.1k★).

#### Roadmap qualité « animation 3D » (leviers GPU — non exécutables sans GPU)

- **Levier 3 — personnages animés par pose** : [fudan-generative-vision/champ](https://github.com/fudan-generative-vision/champ) (4.3k★),
  [fudan-generative-vision/mimicmotion](https://github.com/fudan-generative-vision/mimicmotion) (2.7k★),
  [MusePose](https://github.com/TMElyralab/MusePose) (2.7k★), [MDM](https://github.com/GuyTevet/motion-diffusion-model) (4.2k★) :
  un squelette/pose anime le personnage cohérent `--character` scène par scène. Prérequis : GPU ≥ 12 Go.
- **Levier 4 — vraie 3D (Blender + Blockbench)** : [bpy, Blender headless](https://docs.blender.org/api/current/)
  + [Blockbench](https://github.com/JannisX11/blockbench) (6.3k★) pour des scènes Roblox blocky rendues en
  véritable 3D (caméra libre, personnages articulés) ; alternative scènes complètes générées :
  [microsoft/TRELLIS](https://github.com/microsoft/TRELLIS) (14.5k★). Prérequis : GPU + plusieurs Go de modèles.

### 5. Auditer des vidéos déjà rendues

```bash
python -m faceless.cli qcvideo --dir examples/demo
```

Un auditeur analyse chaque MP4 : durée vs audio, résolution, fps, frames échantillonnées
(luminosité, présence des sous-titres aux instants où un mot est prononcé), cohérence des SRT
(monotonie, trous entre scènes). Le verdict et le rapport détaillé sont écrits dans
`qc_report_demo.json` à côté des vidéos.

## Personnalisation

- **Voix** : `--voice-name fr-FR-VivienneMultilingualNeural` (liste complète : `edge-tts --list-voices`), ou ElevenLabs via `.env`
- **Style visuel** : `--style dark_cinematic | office_revanche | liminal_night | ember | night_pov | roblox_cartoon | blocky_town` (night_pov = POV nuit froide VHS ; roblox_cartoon = couleurs vives type Roblox/3D cartoon ; blocky_town = ville cubique ensoleillée style « In This Town », personnages cubiques à visages dessinés)
- **Stickers réaction** : activés automatiquement en `blocky_town` et `roblox_cartoon` — gros stickers CapCut (« ??? », « NO WAY », « 3H DU MATIN »…) qui poppent sur les scènes d'action, rotation légère et flottement
- **Fond gameplay** : `--bg-video mon_gameplay.mp4` sur `video`, `pipeline` et `agents`
- **Scènes 3D animées** : `--animate` (MuAPI i2v — Kling 2.1 ; sans clé, avatar procédural animé)
- **Cohérence personnage** : `--character "description"` — même personnage injecté dans tous les prompts (images + clips i2v)
- **Sous-titres** : désactivables avec `--no-captions` — police virale intégrée (Luckiest Guy), remplaçable via `assets/fonts/` (voir `assets/fonts/CREDITS.md`)
- **Musique** : `--music auto | none | fichier.mp3` (pistes CC0 incluses dans `assets/music/`)
- **Steps suivants conseillés** : remplacer les placeholders par des images Midjourney (voir ci-dessus) pour un rendu pro

## Écosystème open source intégré

Le pipeline est modulaire et s'appuie sur des projets open source, avec repli automatique :

| Brique | Projet | Licence | Rôle | Activer |
|---|---|---|---|---|
| Voix locale | [rhasspy/piper](https://github.com/rhasspy/piper) (11k★) | MIT | TTS offline commercialement safe, `--tts piper` | `pip install -r requirements-local.txt` (voix auto-téléchargée dans `assets/piper/`) |
| Alignement sous-titres | [m-bain/WhisperX](https://github.com/m-bain/whisperX) via faster-whisper (26k★) | BSD-2 | Timings mot-à-mot **réels** mesurés sur l'audio (Piper, ElevenLabs, voix réutilisées) | idem |
| Histoires LLM local | [ollama/ollama](https://github.com/ollama/ollama) (189k★) | MIT | Histoires uniques 100 % offline | `ollama pull mistral` puis `.env` (voir `.env.example`) |
| Scripteur LLM gratuit massif | [tashfeenahmed/freellmapi](https://github.com/tashfeenahmed/freellmapi) (62k★) | MIT | Agrège les **tiers gratuits** de 87 providers (~10 Md tokens/mois) derrière **un seul endpoint OpenAI-compatible** : routing automatique, failover 429/5xx, rotation de clés | Installer (Docker), ajouter ses clés providers gratuites, `.env` (voir ci-dessous) |
| Images IA cloud | [Anil-matcha/Open-Generative-AI](https://github.com/Anil-matcha/Open-Generative-AI) (MIT) | MIT | Studio self-hosté 800+ modèles (Flux, Kling, Sora, Veo…) ; son protocole MuAPI est **réimplémenté en Python** dans `faceless/muapi.py` : une clé `MUAPI_API_KEY` suffit pour générer les visuels de chaque scène | clé dans `.env` (sinon ComfyUI/placeholders) |
| Images IA locales | [comfyanonymous/ComfyUI](https://github.com/comfyanonymous/ComfyUI) (150k★) | GPL-3.0 | Génération d'images (style cartoon/roblox) via `--comfy` | Lancer ComfyUI puis `--comfy` |
| Vidéo IA locale | [Lightricks/LTX-Video](https://github.com/Lightricks/LTX-Video) (11.6k★) | Apache-2.0 | Clips i2v 100 % locaux via les noeuds natifs ComfyUI (`--comfy --animate`) — workflow construit automatiquement dans `faceless/comfyvid.py` | Checkpoint LTX dans ComfyUI + `--comfy --animate` |
| Voix locale légère | [hexgrad/kokoro](https://github.com/hexgrad/kokoro) (10.7k★) | Apache-2.0 | TTS local 82 M params, voix fr `ff_siwis`, `--tts kokoro` | `pip install 'faceless-studio[kokoro]'` |
| Images IA gratuites sans clé | [Pollinations.ai](https://pollinations.ai) (Flux) | MIT (service) | Images IA générées **gratuitement, sans clé ni GPU** — tier libre 1 image/45 s par IP, le connecteur respecte le délai et retente patiemment | déjà actif par défaut (`POLLINATIONS=off` pour désactiver ; `POLLINATIONS_TOKEN` = accès sans limite) |
| **Vidéo IA gratuite** | [lcy362/vimax-agnes](https://github.com/lcy362/vimax-agnes) + [agnes-video-generator](https://github.com/lcy362/agnes-video-generator) (MIT) → API **Agnes AI** | MIT | **Vrais clips vidéo IA (image-vidéo, 5-20 s) 100 % gratuits, sans GPU ni carte bancaire** — protocole réimplémenté dans `faceless/agnes.py` (submit `/videos` + polling, retries 429/5xx) ; servi par `--animate` en repli gratuit de MuAPI Kling | clé gratuite sur [platform.agnes-ai.com](https://platform.agnes-ai.com) → `AGNES_API_KEY` dans `.env`, puis `--animate` |
| Profondeur 2.5D | [DepthAnything/Depth-Anything-V2](https://github.com/DepthAnything/Depth-Anything-V2) (9.3k★) | Apache-2.0 | Estimation de profondeur locale (CPU) → moteur parallaxe 2.5D anti-diaporama (`faceless/depthparallax.py`), repli gratuit de `--animate` | automatique si Agnes/ComfyUI indisponibles (`PARALLAX_FPS`, `PARALLAX_AMPLITUDE`) |
| Lissage opt-in | ffmpeg `minterpolate` (via [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg)) | BSD-2 | Interpolation de frames 24→30 fps anti-diaporama (`faceless/smooth.py`) ; alternative GPU : [hzwer/Practical-RIFE](https://github.com/hzwer/Practical-RIFE) (1.1k★) | `SMOOTH_FPS=30` |
| Style « In This Town » | [vladgermanyuk/in-this-town](https://github.com/vladgermanyuk/in-this-town) | MIT | Référence du format 1 phrase → short blocky 1080×1920 : structure rule-story et cadence reproduites dans le genre `in_this_town` et le style `blocky_town` (code original, aucune copie) | déjà intégré |
| Bible de réalisation reels | [playlikemen/roblox-reels-skill](https://github.com/playlikemen/roblox-reels-skill) | MIT | Règles mesurées sur des reels viraux Roblox (1 plan/phrase, aucun plan statique, stickers synchronisés au mot, visage réservé au climax) → transposées dans `MOTIF_CYCLE`, `_sticker_clips` et `_blocky_face_scene` | déjà intégré |
| Fond gameplay | [FujiwaraChoki/MoneyPrinter](https://github.com/FujiwaraChoki/MoneyPrinter) (14k★) | MIT | Technique « fond de gameplay + sous-titres par-dessus » (split-screen brainrot) réimplémentée en MoviePy via `--bg-video` | déjà intégré (`--bg-video`) |

Projets étudiés comme **références d'architecture** (aucun code copié, licences incompatibles) :
[OpenMontage](https://github.com/OpenMontageInc/OpenMontage) (AGPL-3.0, 86k★ — orchestration agentique,
storyboard → clips → timeline), [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo)
(MIT, 148k★ — génération par lot, providers), [ShortGPT](https://github.com/RayVentura/ShortGPT)
(MIT, 8k★), [0xS4N4TG/kinetograph](https://github.com/0xS4N4TG/kinetograph) (Apache-2.0, 570★ —
montage text-to-video). Prochaines briques candidates avec GPU : LTX-Video (Apache-2.0,
image-to-video) et MusicGen (MIT, musique générée locale).

### Scripteur LLM gratuit : FreeLLMAPI

[FreeLLMAPI](https://github.com/tashfeenahmed/freellmapi) (MIT, 62k★) empile les **tiers gratuits**
des grands fournisseurs (Google AI Studio, Groq, Mistral, OpenRouter, Cerebras, Cloudflare…) derrière
un unique endpoint OpenAI-compatible. Votre projet (`llm.py`) parle déjà ce protocole : aucune
modification de code nécessaire, il suffit de pointer le `.env` dessus.

```bash
# 1) Installer le routeur local (Docker requis)
curl -fsSL https://freellmapi.co/install.sh | bash
# 2) Ouvrir http://localhost:3001 → page "Keys" : coller vos clés providers gratuites
#    (Google AI Studio, Groq et Mistral offrent des quotas généreux sans carte bancaire)
#    puis copier la clé unifiée "freellmapi-…"
# 3) Configurer le .env automatiquement (le routeur local est auto-détecté) :
python -m faceless.cli llmsetup --api-key freellmapi-votre-cle-unifiee
python -m faceless.cli llmcheck   # vérifie /models + une complétion de test
python -m faceless.cli pipeline --topic "..." --llm --length 1min --tts piper

Le routeur est aussi **auto-détecté** au lancement : si un serveur FreeLLMAPI tourne sur
`localhost:3001` (ou `:31415`, app bureau) et que `LLM_API_KEY` est vide, `--llm` l'utilise
automatiquement avec le modèle `auto`. Hors-ligne ou en cas d'échec, repli silencieux sur
le générateur d'histoires intégré (jamais de crash).
```

Limites honnêtes (documentées par le projet lui-même) : pas de modèles frontière, latence variable,
quotas journaliers qui s'épuisent en fin de journée et se réinitialisent, usage **personnel**
(expérimentation) — les CGU de chaque provider restent applicables. Pour une production sérieuse,
gle Swap vers une API payante reste conseillé ; pour générer des scripts d'histoires gratuitement
et à grande échelle, c'est aujourd'hui la meilleure option sans rien payer.

## Workflow recommandé (chaîne)

1. 3-5 vidéos/semaine, hooks variés, testez 2-3 voix avant de trancher
2. Publiez le même MP4 9:16 sur TikTok ET YouTube Shorts (double audience)
3. Utilisez le MP4 16:9 pour compilations YouTube longues (= monétisation)
4. Ne changez pas de style visuel : la reconnaissance est votre marque

## Avertissements

- Voix Edge-TTS : usage personnel OK, vérifiez les conditions pour un usage commercial massif
- Contenu 100 % IA sans retouche : ajoutez toujours une relecture et une retouche personnelle
- Les plateformes exigent de déclarer le contenu généré (synthetic media) lors de la publication


## Moteur 3D procédural Blender (optionnel)

Le pipeline conserve ses moteurs actuels. Pour générer des scènes 3D animées sans dépendre d'un service vidéo payant, installez Blender séparément et rendez-le accessible dans le PATH (commande `blender --version`). Blender fonctionne sur CPU, mais le rendu peut être lent sur une machine avec 8 Go de RAM et un GPU Intel intégré : commencez par des vidéos courtes, 720×1280 et 8 échantillons.

```bash
# Pipeline complet : histoire, voix, scènes 3D Blender, sous-titres et MP4
faceless pipeline --topic "Une journée dans une ville étrange" --genre in_this_town \
  --style blocky_town --blender --formats v --music none

# Même moteur sur un texte déjà écrit
faceless video --file histoire.txt --style roblox_cartoon --blender --formats v

# Contrôle heuristique du mouvement sur les vidéos rendues
faceless qcvisual --dir out/mon-histoire --samples 12
```

`--blender` active automatiquement l'animation. Il produit un plan structuré `scene_plan.json`, un clip MP4 par scène et un journal `blender.log`. Le moteur principal de montage continue d'ajouter la voix, les sous-titres, les effets et la musique. Si Blender échoue, le pipeline affiche l'erreur puis reprend les moteurs d'animation existants.

Le format de plan est documenté dans `faceless/sceneplan.py`. Le moteur Blender est dans `faceless/blender_render.py` et son lanceur dans `faceless/blender_engine.py`. Blender n'est pas une dépendance Python du projet.

**Limite actuelle :** le moteur construit des décors low-poly et un avatar cubique avec un petit ensemble d'actions procédurales. Il ne fait pas encore de lip-sync, ne reconstruit pas automatiquement des animations complexes depuis la narration et ne garantit pas une ressemblance exacte avec les références vidéo. Le score `qcvisual` est une mesure de changement entre images, pas un jugement artistique ni une validation de la cohérence du personnage.
