# puzzli_coleco
Puzzli pour ColecoVision

## Compiler

Il faut Python 3 (et, pour les outils de test, `pip install pillow skoolkit`).

- Lancer `build.bat` (ou `python tools/build.py`).
- La cartouche est créée dans `build/puzzli.rom` (32 Ko). Elle se joue dans n'importe quel émulateur ColecoVision.
- `python tools/build.py --run` la lance directement dans openMSX.

Le compilateur est le SDCC 3.0 du dossier `SDCC`. Il ne supporte pas les espaces dans les chemins : le script le copie une fois pour toutes dans `%LOCALAPPDATA%\puzzli-build` et compile là-bas.

## Organisation

| Fichier | Rôle |
|---|---|
| `Puzzli RC1.4b/crt0.s` | En-tête de cartouche, démarrage, NMI (manette, son, compteur de trames) |
| `Puzzli RC1.4b/vdp.s` | Accès au VDP sans le BIOS, copie de l'aire de jeu en RAM |
| `Puzzli RC1.4b/main.c` | Le jeu |
| `Puzzli RC1.4b/sound.c` | Pilote du SN76489 : musique 3 voix et bruitages |
| `Puzzli RC1.4b/music.c` | Morceaux, générés par `tools/music.py` |
| `Puzzli RC1.4b/splash0.c` | Écran de présentation, généré par `tools/gen_splash.py` (textes et grosses lettres modifiables dans le script) |
| `Puzzli RC1.4b/levels.c` | Niveaux, et leur ordre dans le jeu |
| autres `.c` | Graphismes (RLE) et textes |

Les bibliothèques d'origine (`crtcv.rel`, `cvlib.lib`, `getput.lib`...) ne sont plus utilisées. Le jeu n'appelle plus le BIOS.

## Principes

- **La NMI n'est jamais coupée.** Elle tourne à chaque trame, même pendant les chargements d'écran : la musique ne s'arrête plus.
- **Écritures VRAM sûres.** Seule l'écriture d'une adresse au VDP est protégée (`_vdp_busy`). Si la NMI tombe à ce moment-là, elle ne lit pas l'état du VDP, et c'est `vdp_addr_hl` qui le lit juste après.
- **Écritures VRAM espacées.** Elles sont toujours espacées d'au moins 30 cycles (8 µs), ce qui permet d'écrire pendant l'affichage.
- **L'aire de jeu est dessinée en RAM.** Les colonnes 3 à 20 sont dessinées dans une copie (`shadow`), envoyée au VDP au retour de trame par `show()`. L'image ne montre jamais un dessin à moitié fait.
- **La logique est celle d'origine.** Les bugs corrigés sont listés ci-dessous.

## Musique

Les morceaux sont écrits en notation lisible dans `tools/music.py` (notes, durées en doubles croches, percussions). `python tools/music.py` régénère `music.c`. La musique peut être coupée dans le menu (MUSIC ON/OFF).

## Tests

- `python tools/scenarios.py` : parties scriptées dans un simulateur (déplacements, lâchers, flottaison, pause, fin de niveau, fin de jeu, game over, menu). Vérifie les accès au VDP, une NMI par trame, la pile, et que l'écran reflète la copie en RAM.
- `python tools/logic_test.py` : compare la logique de la ROM à un modèle du code d'origine, sur des grilles tirées au hasard.
- `python tools/nmi_stress.py` : force le retour de trame sur chaque instruction des routines VDP, pendant une partie, pendant les changements d'écran et juste après un RESET à chaud. Vérifie qu'aucune NMI ne coupe une écriture d'adresse, qu'aucune NMI n'est perdue et que les registres du VDP restent justes.
- `python tools/omsx_play.py` : partie scriptée dans openMSX, avec captures et enregistrement du son.

Le simulateur (`tools/cvsim.py`) a besoin du BIOS ColecoVision. Son chemin se règle avec la variable `COLECO_BIOS`.

## Corrections par rapport à la RC1.4b

- Le niveau 9 chargeait le niveau 8.
- `baisse_flotaison` lisait et écrivait hors de la grille (boucles sur 9 colonnes au lieu de 6).
- Les bulles comptaient double dans le score.
- `go_nextLevel` dépendait d'un `char` signé (boucle infinie si le `char` devient non signé).
- Le menu et l'écran de game over pouvaient être validés par le bouton encore enfoncé.
- Les étoiles de l'écran de fin débordaient de la table des noms.

## Version Amstrad CPC 6128

Le portage CPC est dans [`cpc/`](cpc/README.md) : `build_cpc.bat` crée `build/puzzli_cpc.dsk`.
