# Faceless Studio — notes techniques

Le pipeline va de l'idée au MP4 : histoire → voix off → images → sous-titres → vidéo.

## Installation

```bash
pip install -r requirements.txt
```

## Commandes utiles

```bash
python -m faceless.cli ideas --count 10
python -m faceless.cli story --topic "Sujet" --genre horreur
python -m faceless.cli pipeline --topic "Sujet" --formats vh
python -m faceless.cli agents --topic "Sujet" --formats vh
python -m faceless.cli qcvideo --dir examples/demo
```

## Documentation du dépôt

- `README.md` : installation, utilisation et personnalisation.
- `references/README.md` : ajout de références visuelles.
- `references/REFERENCES.md` : références et synthèse d'analyse.

## Sorties

Les fichiers générés sont écrits dans `out/<slug>/` : histoire, prompts, voix, sous-titres, images, rapport qualité et MP4.
