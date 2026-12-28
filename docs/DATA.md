# The data files

What's in the JSON files the studio writes and the board reads. You can change almost all of it in the studio;
this is for editing by hand, or for working on the code.
[ARCHITECTURE.md](ARCHITECTURE.md#the-files-between-them) has the table of which file is whose.

Keys that start with `_` are comments. All positions are pixels: on a sheet for a frame, on the level's map for
anything in a level.

## mario.json

In `spriteboard/sprites/`. Besides the three parts below it has `order` (`"shuffle"`, or `"levels"` to play them level
by level), `piece_minutes` (how long a scene lasts), `enemy_every` (seconds between enemies, `[least, most]`),
`cast_weights` (how often Mario walks to Luigi's) and `oneup` (the 1-up mushroom's frames, and the `chance` of one).

### `levels`

Each is a level's map with the scenes picked from it:

| Key | What it is |
|---|---|
| `name`, `game` | Its name in the studio; `SMB1` (if not given), `SMB3` or `SMW` |
| `sheet` | Its map's sheet ID |
| `level` | Its ID in the game catalog |
| `pieces` | Its scenes (below) |
| `top` | The map row its scenes start at, unless one says otherwise |
| `group` | For an image that's another kind of place than its catalog level |
| `enemies`, `no_enemies` | What it adds to its group's enemies (`{kind: how often}`), and which of them it holds back |
| `one_of` | Groups of enemies that never meet in a scene (two Koopalings and their puppets) |
| `underwater`, `night`, `slippery` | Facts about every scene in it |
| `indoor` | Which colors its indoor scenes' enemies come in: `"castle"`, else underground |
| `outlines` | `"teal"` for SMB3's dark areas, where a black outline wouldn't show |
| `exits`, `nets`, `net_doors`, `lines` | Any added to the map's own, as [marks.json](#marksjson-doors-pipes-nets-and-lines) has them. The same marks are kept on every size set's entry for that map |
| `floating` | `true` for SMB3's 3-8, where the water rises and falls |
| `erase` | Map boxes, `[x0, y0, x1, y1]`, whose black pixels become sky, for things a 32-row window cuts in half (a palm's trunk) |

The `levels` array is the 64×32 set. The 64×64 one is in `scenes_by_size`, keyed `"64x64"`; that's the biggest a scene can be. A panel uses the set for its scene size; if that size has none, it uses the lower rows of a taller set, or else the 64×32 levels.

A scene in `pieces` is `[x, walk_from, walk_to]`, then optionally its own `top`, then optionally its own settings. Walk is in that set's panel coordinates, on the 16 px tile grid: 0 to 48.

```json
[1156, 0, 48, 375, {"surface": 8, "enemies": {"smb3_cheep_swim": 2}}]
```

`walk_from` and `walk_to` are the first and last tiles he may stand on, 0 to 48. Short of that, the floor ends in a drop. If the floor has a gap, `"walk"` lists the tiles he may stand on, `[0, 32, 48]`; he walks on one stretch and jumps a gap he can clear. The settings are the ones that differ from the level's:

| Setting | What it does |
|---|---|
| `underwater` | `true`: on the seabed |
| `surface` | The panel row the water starts at: he wades |
| `waterfall` | `true`: in the falls |
| `ice` | `true`, or the slippery stretches of the panel: `[[32, 64]]` on a 64 px scene |
| `belt` | A conveyor belt: `-1` left, `1` right. It [carries what's on it](BEHAVIOR.md#on-a-conveyor-belt) |
| `moving` | Where a [moving part](#moving-parts) is (a number), or `false` to leave it out |
| `tide` | `[upper, lower]`: limits its water rises and falls between |
| `drift` | Where the fish or mist drifting in front is as the scene comes on: px right of where the Sheets tab draws it. Without it, wherever it has drifted to |
| `walk` | The 16 px tiles he may stand on, when the floor has a gap: `[0, 16, 32, 64]` |
| `off` | What on its map isn't used here: `{"exits": [...], "nets": [...], "net_doors": [...], "lines": [...]}`, written as `marks.json` has them |
| `group`, `enemies`, `no_enemies`, `outlines` | As a level's |
| `props` | Things the game draws as sprites, which the map leaves out: `[name, x, y]` |

### `enemies`

Each is named for its game, then what it is (`smw_koopa_red`):

| Key | What it is |
|---|---|
| `sheet`, `size`, `transparent` | Its sheet, the size of a frame, and the sheet colors that are see-through |
| `frames` | Its frames by group (`walk`, `shell`...): each `[x, y]`, or `[x, y, w, h]` for one of another size |
| `faces` | `"left"` if the sheet draws it facing left |
| `underground`, `castle` | The same frames in the colors for those places |
| `recolor` | Colors to swap: `[[from, to], ...]` |
| `behavior` | Which class it is (`spriteboard/mario/enemies/`); a plain walker if not given |
| `family` | The character it's a form of, for the studio's list |
| `_comment`, `_why` | Notes on it, and why a value isn't its game's |

Everything else is a setting its class declares: a speed, a timing, whether it can be stomped. The Sprites tab
lists them all for the enemy you pick, with their defaults and the game's own values.

### `games`

Each game's `cast`, its own items and effects (`oneup`, `star`, `bubble`, `splash`, `spray`, `puff`), its clock
`digits`, and its `tuning` if the repo changes any from the code's.

## marks.json: doors, pipes, nets and lines

What's on each map, in pixels on it: `{map: {"exits": [...], "nets": [...], "net_doors": [...], "lines": [...]}}`.

| Key | What's in it | Who uses it |
|---|---|---|
| `exits` | `[kind, x, y]`: a `door`, `boss_door` (SMW's red ones), `ghost_door` (a ghost house's front doors: they open for him), `pipe`, or `boss_pipe` (one a boss comes up out of). `x` is its left edge, `y` the door's foot or the pipe's mouth | He leaves by one in a scene with its floor there |
| `nets` | `[x0, x1, y of the bottom row, how tall]`. A net that isn't a plain box is several, overlapping | Net Koopas climb one with its bottom in view. Where one fills a scene, or goes right across low behind a floor, so does he |
| `net_doors` | `[x, y]`, a swivel door's top left | He swings round on one where he climbs the net it's in |
| `lines` | `[x0, x1, y]`, the level stretches of line guides, 64 px or longer; or a track of any shape, by the points it goes through: `[[x, y], [x, y, 1], [x, y]]`, a third number 1 where that corner is rounded | A Grinder or Fuzzy rides a level one going right across a scene, just over its floor, or a track that comes in from outside the scene and goes out again. A scene with either gets them without its level listing any (`no_enemies` keeps them out) |

`tools/find_marks.py` finds them from the maps; run it again if you add or redraw one.

## characters.json

In `spriteboard/sprites/`. The heroes, in the same form as an enemy: `sheet`, `size`, `transparent`, `frames`,
`recolor`. `stand` is the only frame he has to have; a move whose frames are missing (`spin`, `duck`,
`look_up`, `swim`...) is one he doesn't make. `stand_hold`, `walk_hold` (SMW: `walk_run_jump_hold`) and `duck_hold` are him
carrying a shell. Frames should face right, or say `"faces": "left"`.

## games.example.json: the game catalog

For each game: its `name`; its `images` folder, inside your sprites folder; its `page` on The Spriters Resource;
its `maps_page`, if its level maps are somewhere else;
its `worlds` and their levels in order, each with an `id` that `mario.json` points to (so a level can be renamed); its
`groups`; and its `sheets`, which say what's on each level map.

### Groups, and who turns up

A group is a set of look-alike levels (plains, fortress, water, sky) with a pool of enemies, `{kind: how often}`, and
`indoor` if it's closed in.
A scene's group is the first of these that says one: the scene, its area (or the level
the area names), its level in `mario.json`, its level in the catalog.

Who turns up in a scene is its group's pool, plus the `enemies` of its level and its own, less their `no_enemies`. So
a level lists only what belongs to it: a boss, say. One already in the pool takes the weight given here.

The pool is then cut to the water. On a seabed only what swims comes, and nothing that swims comes
anywhere else. Where he wades in SMB3 there's no Spiny, as he couldn't hop over it. What a level or a scene
lists itself is never cut, nor is a `floating` level.

### Places on a map

One map often holds several kinds of place. Each entry in `sheets` is for one image:

| Key | What it is |
|---|---|
| `name` | What it's called within its level, in the studio's lists |
| `level` | The level the whole image is (`mario.json`'s own comes first) |
| `size` | The size of the image its scenes and areas are from. If yours isn't that size, it's another drawing: no scene is cut or built from it, and the ones already built stay |
| `sky` | Its sky color. On an SMB1 or SMB3 map, the color that's see-through; it's drawn behind its scenes, at every size |
| `background`, `bg_shift` | SMW only: what's behind the stage, and how far it's nudged |
| `bg_repeat` | SMW only. `true`: repeat the background down, where the map is taller than it |
| `in_front` | `[[x, y, w, h], ...]`: what on the map is drawn in front of Mario and the enemies: the parapets in Bowser's room, and the Forest of Illusion's trunks that run down through the floor (he passes in front of those that stand on it) |
| `areas` | Rectangles with facts of their own: `rect`, `level`, `part` (`"bonus room"`), `group`, `underwater`, `slippery`, `night`, `indoor`, `sky`, and SMW's two above |
| `role`, `motion` | For a [moving part](#moving-parts) |

A scene is in the smallest area that holds the middle of its window. Each fact about it comes from the first that
sets it: the scene, its area, its image, its level in `mario.json`, the catalog.

### Moving parts

Some SMW levels have a layer that moves: slabs that slide in a castle, pillars, a tide. Its image isn't a map. Its entry
says `"role": "moving"`, the `level` it belongs to, and its `motion`:

| Key | What it is |
|---|---|
| `of` | The map it moves over |
| `kind` | `slide` (solid stage), `tide` (water that rises and falls) or `still` |
| `layer` | `behind` the stage, or in `front` of everything, as water is |
| `axis`, `range`, `start` | Which way it goes (`x` or `y`), how far (map pixels; right and down are positive), and where the game has it as the level loads |
| `path` | Where the game has it by the camera's left edge: `[[camera x, offset], ...]`. A scene at x is at about camera x - 96 |
| `drift` | How fast its texture slides across, in px a game frame. This is what makes it water the board animates |
| `about` | What it does, in a sentence |

A scene needs only one number for it: `moving`. Without it, the part is at its `start`. Only water moves on the
board; anything else is built into the scene where it stands.

## sheets.example.json

`sheets`: each sheet's ID and its file, inside your sprites folder. An ID is the game, the kind, then the name:
`smw/characters/mario`, `smb3/stages/1-1`. Nothing else names a file: everything goes by the ID.

## scenes.json

In `spriteboard/sprites/`. **Built by `tools/build_scenes.py`; don't edit it.** [BUILDING.md](BUILDING.md) says how.

## Your own files

None of these are committed. Each goes over the repo's, so you only list what you change:

| File | Goes over | How |
|---|---|---|
| `sheets.json` | `sheets.example.json` | Sheet by sheet. `null` says a sheet has no image |
| `games.json` | `games.example.json` | Groups and levels are added, or replace the repo's of the same name. Your areas for an image replace the repo's. A game that says `"arranged": true` has your worlds and no others |
| `sprites.json` | `characters.json`, `mario.json` | Entry by entry, key by key. `null` takes one out. See [SHEETS.md](SHEETS.md#a-sheet-laid-out-another-way) |
| `tuning.json` | `games.py`, then `mario.json`'s `tuning` | Value by value: `{"SMW": {"WALK_SPEED": 18}}` |

`config.json` and `.env` are in [SETTINGS.md](SETTINGS.md). The board also writes `.playlist.json`, where it is in its
shuffle, so a restart carries on.
