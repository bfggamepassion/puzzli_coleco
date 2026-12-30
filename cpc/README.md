# Puzzli pour Amstrad CPC 6128

Portage de la version ColecoVision : mêmes niveaux, même logique, en mode 0 (16 couleurs),
avec double tampon, 128 Ko, sur disquette.

## Jouer

Avec Caprice32 : lancer `jouer_cpc.bat` (à la racine du dépôt). Sinon :

Insérer `build/puzzli_cpc.dsk`, puis sous BASIC :

    RUN"DISC

| Action | Clavier | Manette |
|---|---|---|
| Se déplacer, menu | flèches | directions |
| Valider, lâcher le poisson (type 1) | Espace ou Entrée | feu principal |
| Échanger le poisson | flèche haut (ou X, COPY en type 1) | haut (ou second bouton) |
| Pause | P ou ESC | |

Les types de contrôle 2 et 3 du menu inversent les boutons, ou lâchent vers le bas
(le type 3 se joue avec une manette à un seul bouton).

## Compiler

`build_cpc.bat` (ou `python cpc/tools/build.py`). Il faut Python 3 et Pillow ; le SDCC du dépôt est utilisé.

## Organisation

| Fichier | Rôle |
|---|---|
| `src/main.c` | Le jeu (repris de la version ColecoVision) |
| `src/crt0.s` | Démarrage, interruption, clavier, AY, copies depuis les banques |
| `src/video.s` | Table des noms 32 x 24 et double tampon |
| `src/sound.c` | Musique et bruitages (AY-3-8912) |
| `src/loader.s` | `DISC.BIN` : charge les trois autres fichiers |
| `src/levels.c`, `src/textes.c` | Copies des fichiers d'origine |
| `tools/convert.py` | Convertit les graphismes ColecoVision |
| `tools/build.py` | Compile et écrit la disquette ; la musique vient de `tools/music.py` |

## Principes

- **Écran** : 32 x 24 tuiles de 4 x 8 pixels (CRTC R1 = 32, R6 = 24), soit les proportions d'origine.
  La police est redessinée en 3 x 7.
- **Double tampon** : écrans en `#8000` et `#C000`. Seules les cases changées sont redessinées
  dans le tampon caché, échangé au retour de trame.
- **128 Ko** : le logo est en banque 4, les tuiles et les écrans en banque 5.
- **50 Hz** : les durées de la version 60 Hz sont converties.

## État

Essayé dans Caprice32 seulement. Pas essayé : une vraie machine, une manette, et le son à
l'oreille (les registres de l'AY ont été contrôlés).
