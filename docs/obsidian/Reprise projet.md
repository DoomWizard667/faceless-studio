# Reprise projet — Faceless Studio

> Document unique de contexte pour une IA qui reprend le projet.
> Dépôt GitHub : [DoomWizard667/faceless-studio](https://github.com/DoomWizard667/faceless-studio)
> Base mergée de référence : `aab7024`.
> Sources : code du dépôt au commit `6497c08`, README et PDF `info-projet.pdf` fourni par l'utilisateur.
> Les sections « actuel » décrivent le code ; les sections « cible » décrivent un souhait, pas une implémentation.

## 1. Vision et objectifs

### Objectif actuel

Faceless Studio est un pipeline Python qui transforme une idée en vidéo faceless pour TikTok, YouTube Shorts et Reels :

```text
histoire → voix off → images → sous-titres → montage → MP4
```

Il produit des formats verticaux `9:16` et horizontaux `16:9`, avec voix off, visuels générés ou procéduraux, sous-titres, musique, effets sonores et contrôles qualité.

### Objectif final souhaité

Faire de Faceless Studio une véritable petite entreprise de production audiovisuelle composée d'agents IA spécialisés, plutôt qu'une succession de scripts :

- produire automatiquement des vidéos réellement animées, visuellement cohérentes et publiables ;
- séparer les agents exécutants, les directeurs de département et les IA managers indépendantes ;
- donner à chaque agent une mission précise, des critères mesurables et un pouvoir de décision clairement défini ;
- permettre la correction automatique après contrôle et une validation finale obligatoire ;
- conserver un rendu Blender fonctionnel, sous réserve de vérifier son état actuel ;
- utiliser une architecture hybride : contrôles déterministes gratuits, modèles IA gratuits lorsque disponibles et fournisseurs interchangeables.

### Contraintes et principes

- La machine de l'utilisateur dispose de 8 Go de RAM : les modèles visuels locaux lourds sont à éviter par défaut.
- Multiplier les IA ne garantit pas la qualité : chaque rôle doit être distinct et mesurable.
- Une anomalie technique bloquante ne doit pas être annulée par des avis artistiques positifs.
- Aucun agent ne doit modifier le travail d'un autre sans traçabilité.
- Le dépôt est public : ne jamais committer de clés API, de `.env` ou de notes sensibles.

## 2. État actuel du dépôt

### Stack technique

| Couche | Technologie actuelle |
| --- | --- |
| Langage | Python, version non fixée par un fichier de packaging |
| CLI | `argparse`, appelée avec `python -m faceless.cli` |
| Montage vidéo | MoviePy et imageio-ffmpeg |
| Images | Pillow, décors procéduraux et services d'images IA |
| Voix off | Edge-TTS, Piper local optionnel, ElevenLabs optionnel |
| Alignement des mots | faster-whisper optionnel, sinon timings estimés |
| Histoires LLM | API compatible OpenAI via Ollama, FreeLLMAPI ou Mistral |
| CI | GitHub Actions, workflow manuel |

### Architecture actuelle

```text
faceless/cli.py
├── pipeline : generate_story → synthesize → images → render_video
├── agents : Realisateur → Scripteur → VoixOff → Artiste → Monteur
│            avec contrôles qualité après chaque étape
├── video : texte ou fichier existant → voix/images → MP4
├── qcvideo : audit des final_*.mp4 et des SRT
└── llmsetup / llmcheck / muapi : utilitaires de configuration et de génération
```

### Agents actuellement implémentés

| Agent | Responsabilité actuelle |
| --- | --- |
| `Scripteur` | Génère l'histoire, le hook et les phrases |
| `VoixOff` | Génère ou réutilise la voix et produit les segments/timings |
| `Artiste` | Prépare les images des scènes dans les formats demandés |
| `Monteur` | Assemble les MP4 avec sous-titres, musique et effets |
| `Realisateur` | Orchestre les étapes et les contrôles, avec reprises automatiques |

### Contrôles qualité actuellement implémentés

| Contrôle | Vérifications |
| --- | --- |
| `ControleHistoire` | Hook, longueur, phrases, clichés |
| `ControleVoix` | Débit, durée et cohérence audio |
| `ControleVisuels` | Luminosité, contraste et variété des images |
| `ControleSynchro` | Cohérence texte, timings et sous-titres |
| `ControleRendu` | Durée, résolution, FPS et poids des MP4 |
| `qcvideo` | Audit séparé des MP4, frames, SRT et audio |

Ces contrôles sont majoritairement déterministes et basés sur des règles programmées.

### Commandes principales

```bash
pip install -r requirements.txt
# Dépendances optionnelles locales :
pip install -r requirements-local.txt

python -m faceless.cli ideas --count 10
python -m faceless.cli story --topic "Sujet" --genre horreur
python -m faceless.cli video --file out/<slug>/story.txt --images mon_dossier --formats vh
python -m faceless.cli pipeline --topic "Sujet" --formats vh
python -m faceless.cli agents --topic "Sujet" --formats vh
python -m faceless.cli qcvideo --dir examples/demo
python -m faceless.cli llmsetup --api-key "cle"
python -m faceless.cli llmcheck
python -m faceless.cli muapi --prompt "prompt" --out image.png
```

### Flux de données et livrables

```text
topic
  → story.txt / story.json
  → voice.mp3 + segments de phrases et de mots
  → images_9x16/ et images_16x9/
  → final_9x16.mp4 et final_16x9.mp4
  → qc_report.json avec la commande agents
  → qc_report_demo.json avec la commande qcvideo
```

### Fallbacks actuellement implémentés

- **Voix** : Piper si disponible en mode `auto`, sinon Edge-TTS ; ElevenLabs si configuré. Alignement réel via faster-whisper si disponible, sinon estimation.
- **Images dans `pipeline` et `video`** : images personnalisées → MuAPI → ComfyUI si demandé → Pollinations → placeholders procéduraux.
- **Images dans `agents`** : images personnalisées → MuAPI → ComfyUI si demandé → placeholders procéduraux ; Pollinations n'est pas utilisé par ce chemin.
- **Animation IA** : MuAPI Kling → Agnes AI → avatar procédural animé.
- **Histoire LLM** : repli sur le générateur hors-ligne si le LLM est indisponible.

Les commandes `pipeline` et `agents` ne suivent donc pas exactement le même parcours ni les mêmes artefacts.

## 3. Architecture cible souhaitée

Source : PDF `info-projet.pdf` fourni par l'utilisateur.

### Niveaux d'organisation

```text
Conseil de supervision multi-IA
├── IA Manager stratégique
├── IA Critique visuel
├── IA Critique narratif
├── IA Auditeur technique
└── IA Arbitre final

Directeur de production
├── Direction artistique
├── Direction narrative
├── Direction technique
├── Direction audiovisuelle
└── Agents exécutants par département
    Scénario, Storyboard, Visuels, Animation, Son, Montage, Technique
```

### Agents exécutants souhaités

| Département | Agents spécialisés souhaités |
| --- | --- |
| Scénario | Créateur de hooks, scénariste, dialoguiste, vérificateur narratif |
| Storyboard | Découpage des scènes, choix des plans, continuité |
| Visuels | Créateur de personnages, créateur de décors, éclairage, composition |
| Animation | Animateur de personnages, mouvements de caméra, interactions physiques |
| Son | Génération de voix, effets sonores, musique, synchronisation |
| Montage | Transitions, rythme, sous-titres, export |
| Technique | Génération Blender, optimisation, détection des erreurs |

### Directeurs souhaités

- **Directeur artistique** : apparence générale, style, personnages et ambiance.
- **Directeur narratif** : cohérence du scénario, du storyboard et des scènes.
- **Directeur technique** : méthodes de génération et supervision de Blender.
- **Directeur audiovisuel** : coordination du son, des animations et du montage.
- **Directeur de production** : coordination de tous les départements et gestion des dépendances.

### Conseil de supervision multi-IA

| IA | Mission souhaitée |
| --- | --- |
| Manager stratégique | Objectifs, priorités, ressources et résultats des départements |
| Critique visuel | Images et vidéos, cohérence des personnages, décors, cadrages et qualité artistique |
| Critique narratif | Cohérence du scénario, du storyboard et des scènes |
| Auditeur technique | Rendus, fichiers, erreurs, performances et synchronisation |
| Arbitre final | Comparaison des rapports, désaccords et décision de validation ou correction |

### Contrat de tâche et rapports structurés

Chaque tâche doit avoir :

- un responsable ;
- un objectif précis ;
- des instructions ;
- un livrable ;
- des critères d'acceptation ;
- un historique des corrections ;
- un statut : en attente, en cours, validé ou rejeté.

Exemple de rapport attendu :

```json
{
  "agent": "visual_critic",
  "score": 62,
  "status": "needs_revision",
  "issues": [
    {
      "scene": 3,
      "problem": "Décor trop similaire à la scène précédente",
      "severity": "high",
      "correction": "Changer le lieu et le cadrage"
    }
  ]
}
```

L'arbitre compare les rapports. Les anomalies techniques bloquantes restent bloquantes même si plusieurs avis artistiques sont positifs.

### Technologies envisagées

| Technologie | Fonction envisagée |
| --- | --- |
| LangGraph | Orchestration des agents et gestion des états |
| Ollama | Modèles locaux lorsque le matériel le permet |
| Hugging Face | Accès à des modèles ouverts |
| OpenRouter | Plusieurs fournisseurs via une interface commune |
| GitHub Actions | Exécution automatisée du projet |

Ces technologies sont **envisagées**, pas implémentées dans l'état inspecté.

## 4. Écarts entre l'existant et la cible

| Sujet | Actuel | Cible |
| --- | --- | --- |
| Orchestration | `Realisateur` centralisé | Moteur de missions, dépendances, états et communications |
| Directeurs | Un réalisateur unique | Directeurs spécialisés par département |
| Supervision multi-IA | Absente | Plusieurs modèles indépendants avec rapports structurés |
| Contrôle qualité | Règles déterministes | Contrôles déterministes + critiques IA indépendants |
| Contrôle visuel IA | Heuristiques sur images/frames | Analyse IA comparant les frames à le storyboard |
| Corrections | Reprises automatiques par étape | Corrections structurées avec historique |
| Validation finale | `agents` bloque si les QA échouent | Validation finale obligatoire avant livraison |
| Commandes | `pipeline` et `agents` différents | Parcours unifié ou explicitement documenté |

## 5. Progression recommandée

1. Formaliser le fonctionnement global du système multi-agents.
2. Construire le moteur d'orchestration : agents, missions, dépendances, communications et rapports.
3. Créer les directeurs spécialisés.
4. Créer le conseil multi-IA indépendant.
5. Ajouter le véritable contrôle visuel IA sur les frames extraites.
6. Mettre en place la correction automatique avec historique.
7. Créer la validation finale obligatoire.

Avant toute refonte, conserver les commandes et le rendu existants lorsque c'est possible, et valider le plan avec l'utilisateur.

## 6. Conventions et workflow Git

- Python en `snake_case`, classes d'agents en français, dataclasses et type hints.
- CLI basée sur `argparse`.
- Documentation en Markdown français, avec wikilinks Obsidian.
- Branches de travail `vibe/`, pull requests et fusion uniquement sur demande explicite de l'utilisateur.
- Ne pas supprimer de branche distante et ne pas faire de force-push sans accord.
- Historique Git shallow : les conventions sont déduites de quelques commits seulement.
- La branche par défaut observée était `vibe/faceless-studio-534698` ; la vérifier avant de créer une PR.

## 7. Points à vérifier avant de modifier le code

- Aucun test automatisé n'a été détecté dans l'inspection.
- Aucun `pyproject.toml` ou `setup.py` n'a été détecté, alors que le workflow utilise `pip install -e .`.
- Le workflow mentionne `--blender`, mais l'option n'apparaît pas dans le parser CLI inspecté : vérifier l'état du rendu Blender.
- Les dépendances n'étaient pas installées dans l'environnement d'inspection : les commandes n'ont pas été exécutées.
- Les quotas et conditions des API externes doivent être revérifiés avant un usage commercial massif.

## 8. Instructions pour une IA qui reprend le projet

1. Lire ce fichier, puis `README.md`, `faceless/cli.py` et `faceless/agents/`.
2. Ne pas présenter l'architecture multi-IA comme déjà implémentée.
3. Distinguer systématiquement les contrôles déterministes des critiques IA.
4. Proposer un plan avant une refonte architecturale importante.
5. Ajouter des tests pour le moteur d'orchestration, les missions et les rapports structurés.
6. Ne jamais committer de secrets et demander une validation avant les changements structurants.

## Notes Obsidian liées

- [[Tableau de bord]]
- [[Technique/Faceless Studio]]
- [[Références de style]]
- [[Contrôle qualité]]
