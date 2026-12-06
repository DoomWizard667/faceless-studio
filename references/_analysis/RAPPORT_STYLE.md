# Rapport d'analyse des 6 videos de reference (In This Town / Roblox)

Genere automatiquement a partir des MP4 telecharges (frames extraites
1/10 s, analyse audio ffmpeg loudnorm/astats). Voir les grilles
ref_0X_*_grid.png dans ce dossier.

## 1. Technique

| Metric | Valeurs observees |
|---|---|
| Resolution | 720x1280 (9:16) pour les 6 |
| FPS | 30 |
| Duree | 1:31 a 2:39 (moyenne ~2 min) |
| Bitrate video | 884 a 2555 kb/s |
| Audio | AAC HE, 44.1/48 kHz stereo, 45-61 kb/s |

## 2. Audio (le plus gros ecart avec notre pipeline actuel)

- Integrated loudness : -14.1 a -14.2 LUFS sur TOUTES les videos
  (= standard TikTok/Instagram, cible de mastering a adopter).
- True peak : -0.3 a -2.7 dBTP (fortement compresse, son "plein").
- LRA 2.0-6.8 : dynamique tres serree, le son ne retombe JAMAIS
  (musique permanente sous la voix, SFX raccords sur les cuts).
- RMS par tranches de 5 s : quasi constant, variations < 2 dB.
  -> pas de silences, pas de creux : mur de son continu.

## 3. Visuel

- Rendu Roblox blocky, eclairage UNIFORME et lumineux (jour), aucune
  ambiance sombre/horreur : la niche est un CONTRASTE (histoire inquietante
  sur un visuel enfantin ensoleille).
- Couleurs tres saturees : bleus de ciel, verts de pelouse, maisons colorees.
- Personnages blocky, proportions exagerees, actions lisible de loin :
  marcher, courir, porter des objets, dormir, interagir a 2-3.
- Decors recurrences : rue/ville (city hall, magasins), interieur maison
  (table, lit), ecole, stade/piste, prison, labo.
- Angles : niveau des yeux legerement plongee, personnages centres,
  alternance plans larges / serrés toutes les ~3-8 s.
- Effets de monstre (ref_05) : grande silhouette noire yeux jaunes
  lumineux = seul element sombre de l'image, tres efficace.

## 4. Sous-titres (le 2e gros ecart)

- Position : bas-centre, dans le tiers inferieur.
- Style : SANS-serif gras, MINUSCULES, couleur JAUNE vif, contour noir
  epais (+ legere ombre portee). Une variante blanc/contour noir existe
  (ref_06, fond semi-transparent).
- Un mot cle par chunk ressort : mot-plus-gros ou mot different
  ("huss", "golden", "can't", "Jerome"...).
- Pas de karaoke progressif : chunks de 3-5 mots, changement net.

## 5. Structure narrative (fond)

Toutes suivent le meme gabarit :
1. REGLE annoncée a la 1re seconde ("In this town, everybody must...")
2. MONTAGE des infractions par des personnages nommes (Jerome, etc.)
3. REFRAIN "Sauf moi" / "Except me" en episode recurrent
4. ESCALADE (choses bizarres, monstre, interdits)
5. CLIMAX + TWIST final (l'avatar "moi" transgresse ou revele un secret)
6. CTA "Want to make videos like these" (ref 01-05 = comptes qui vendent)

## 6. Actions pour notre pipeline

1. Mastering audio a -14 LUFS, limiteur -2 dBTP, musique de fond permanente
2. Sous-titres jaunes contour noir minuscules + mot accentue par chunk
3. Palettes jour saturees + personnage sombre unique pour le monstre/climax
4. Durees cibles 90-120 s (pas 60 s)
5. Gabarit 6 temps ci-dessus dans stories.py (deja proche, a renommer)
