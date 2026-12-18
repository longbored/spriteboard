# How it fits together

This repo is two programs that share a set of files:

- **The board** is what you see on the panel: Mario, the enemies, the scenes and the clock. It runs on the
  Raspberry Pi, all day, on its own. It only reads files.
- **The studio** is how you make and change what the board shows: a local web app, with some command-line
  tools beside it. It runs on your computer while you're working. It writes the files.

You can run the board and never open the studio. The studio can't do without the board: its Live tab, and its
previews and checks, run the board's own code.

```
        YOUR COMPUTER                                             THE RASPBERRY PI

  sprite sheets and level maps
  (you download them)
          │
          ▼
  ┌────────────────┐  saves   ┌──────────────────┐   deploy    ┌──────────────────┐
  │     studio     │ ───────▶ │      files       │ ──────────▶ │ the same files,  │
  │ studio.py      │ ◀─────── │ JSON and sheets  │   (rsync)   │ less the maps    │
  │ studio/ tools/ │  reads   └──────────────────┘             └──────────────────┘
  └────────────────┘                   │                                │
          │ runs the board's code      │ reads                          │ reads, as it starts
          ▼                            ▼                                ▼
  ┌──────────────────────────────────────────┐              ┌──────────────────┐
  │ board, in the Live tab or an emulator    │              │ board: main.py   │──▶ LED panel
  └──────────────────────────────────────────┘              └──────────────────┘
```

The Live tab is a board of its own, not a view of the panel. Nothing you do in the studio shows on the panel
until you deploy and the board restarts.

## Where each part is

| Part | Where | What it may use |
|---|---|---|
| **The board** | `main.py`, `spriteboard/` | Nothing from the other two |
| **The studio** | `studio.py`, `studio/` | The board and the tools |
| **The tools** | `tools/`, `demo.py` | The board; a few are the studio's own work (the build, deploying), run by it or by hand |
| **The tests** | `tests/` | Everything |

That first row is the rule to keep: nothing in `spriteboard/` or `main.py` imports from `studio/` or `tools/`.
If the two ever became separate projects, that's the line they'd split on, and the files below are what they'd
have to agree about.

[DEVELOPING.md](DEVELOPING.md) goes through the code of each.

## The files between them

Some files are the repo's, the same for everyone. Others are yours: they aren't committed, and where both
exist, yours are read over the repo's. That way an update to the repo doesn't undo your changes.

| What it says | The repo's | Yours | Changed in the studio's |
|---|---|---|---|
| Which image is which sheet | `sheets.example.json` | `sheets.json` | Sheets tab |
| Each game's worlds, levels and groups, and the places on a map | `games.example.json` | `games.json` | Games and Sheets tabs |
| Heroes: where their frames are | `characters.json` | `sprites.json` | Sprites tab |
| Enemies: their frames and how they behave | `mario.json` (`enemies`) | `sprites.json` | Sprites tab |
| How each game moves: speeds, jumps, gravity | `spriteboard/mario/games.py`, then `mario.json` (`games`) | `tuning.json` | Moves tab |
| Which pieces of which levels are scenes, and who turns up | `mario.json` (`levels`) | (none: it's the repo's) | Scenes tab; doors, pipes and nets in the Sheets tab |
| The scenes, worked out tile by tile | `scenes.json` | | **Built, never edited**: Build scenes, or `tools/build_scenes.py` |
| The clock, the panel, which games | `config.example.json` (to copy) | `config.json` | Settings |
| Where the Pi is | `.env.example` (to copy) | `.env` | Settings |

`characters.json`, `mario.json` and `scenes.json` are in `spriteboard/sprites/`, which is also where the sprite
sheets go. The rest are at the top of the repo. [DATA.md](DATA.md) says what's in them.

The images are a third kind: the sheets and level maps you download, which are never in the repo, and a few the
build makes from them (`SMW/scenes.png`, `SMW/scene-tiles.png`, `SMW/scene-water.png`, `SMB3/scene-tiles.png`).

## From a download to the panel

1. **You download** a game's sprite sheets and level maps, and put them in `spriteboard/sprites/`.
2. **The Sheets tab** ties each image to the name the board knows it by (`smw/characters/mario`). An image that's
   already where `sheets.example.json` says needs nothing.
3. **The Scenes tab** shows a level's map with boxes over it, each a scene 64×32 pixels big. The repo
   comes with scenes already picked; yours are added to `mario.json`.
4. **Build scenes** (`tools/build_scenes.py`) looks at each box and finds every 16×16 tile in it on the game's
   tileset sheet. It writes the positions to `scenes.json`, and the few pictures that need making beside the
   sheets. After this the maps aren't needed. [BUILDING.md](BUILDING.md) has the details.
5. **Live** plays the result on your computer.
6. **Deploy** (Settings, or `tools/site_settings.py deploy --restart`) copies the repo, your files and the sheets
   to the Pi, leaving the maps behind, and restarts the board.
7. **The board** (`main.py`) reads the settings, the JSON and the sheets once as it starts, then draws 20 frames a second: it picks a
   scene, pastes its tiles, walks the hero in, and sends enemies at him, one timed to land under his feet as the
   minute changes.

Without step 4 the board cuts scenes straight from the maps, so it works on your computer, but not on the Pi,
which has no maps.

## What runs where

| | Your computer | The Pi |
|---|---|---|
| `main.py` | Yes, in an emulator in your browser | Yes, on the panel, as a service |
| `studio.py` | Yes | If you like, to change things from any browser. It shows its own board, not the panel |
| `tools/build_scenes.py` | Yes: it needs the maps | It can, but slowly ([SETUP.md](SETUP.md#the-studio-on-the-pi)) |
| The checks (`tools/check_*.py`, `tools/golden*.py`) and tests | Yes | No need |

## Words used everywhere

| Word | What it means here |
|---|---|
| **Panel** | The LED display |
| **Sheet** | An image full of sprites or tiles. Each has an ID, like `smb1/enemies/enemies-bosses` |
| **Map** | An image of a whole level |
| **Level** | One level of a game, with the scenes picked from it |
| **Scene** (in the code and data also **piece** or **stage**) | One 64×32 window of a level: what's on the panel at a time. A bigger panel shows more of the level round it |
| **Hero** | Mario or Luigi |
| **Group** | Look-alike levels (castles, plains, water) that share a pool of enemies |
| **Area** | A rectangle drawn on a map where the level is different: a bonus room, a flooded part |
| **Tuning** | A game's numbers: walking speed, gravity, jump heights |
| **The minute** | The clock only changes when the hero lands on something, so an enemy is sent in to be under him right then |
