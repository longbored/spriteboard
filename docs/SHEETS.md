# Sprite sheets

Which images the board needs, and how to tell it where they are.

The sheets aren't in this repo. They come from The Spriters Resource:
[Super Mario Bros.](https://www.spriters-resource.com/nes/supermariobros/),
[Super Mario Bros. 3](https://www.spriters-resource.com/nes/supermariobros3/) and
[Super Mario World](https://www.spriters-resource.com/snes/smarioworld/) (or
anywhere else: a sheet laid out the same way works). The site doesn't take
scripts, so the downloading is yours, in a browser:

```bash
python tools/sheets.py open SMW        # the game's page in your browser (SMB1, SMB3; all three if none)
python tools/sheets.py status          # what's here, what's missing, what each would add (--all: every sheet)
```

The board's JSON never names a file. Every sheet has an ID
(`smw/characters/mario`, `smw/enemies/goomba-bob-omb`, `smw/stages/yoshis-island-1`),
and a map says which file each one is, by its path in your sprites folder
(`spriteboard/sprites/`, or `sprites_dir`; see [SETUP.md](SETUP.md)):

- `sheets.example.json` is this repo's associations: the names and layout used here (each
  game's folder, then the sheet's kind as the downloads are grouped, then the
  stage maps by world). It's the layout to follow.
- `sheets.json` (not committed) is yours, read over it: only the sheets you've
  named differently, or keep somewhere else (a `null` says a sheet has no image). A
  sheet ID has an image or it hasn't.

The studio's **Sheets** tab writes `sheets.json` for you. It lists the stage maps by
level (a level with several images opens to list them; one with none says so),
then every other sheet by kind, with whether it's here and what it adds (heroes,
enemies, levels). Pick one and it shows its image (or "No image yet") with **Choose an image…** and **Remove** buttons:
the image browser (the same one as the Games tab's) shows the game's images
folder as a tree of thumbnails. Pick one to see it with the boxes the board cuts
from that sheet drawn over it (on the sprites if it's the right file, off them if
not), then **Use** it. No sheet is required, and nothing guesses file names: what
the board hopes for is what the catalog and the sheets name, and an image is
optionally tied to them. An SMW map is drawn over its background (the toolbar's
**Background** box), with each area's own over it; a moving part of a level is
listed under the level; selected, it shows its **motion** (below) and is drawn over its
map at an offset you set with a slider, to check it lines up. A map that has one gets a
**Moving part** box in the toolbar that draws it at its start.

The studio's **Games** tab keeps each game's details (its name, images folder and
Spriters Resource page), its worlds and levels in order (rename, add, move, take
out: a level that mario.json or an image uses stays), its groups of look-alike
levels and their enemy pools, a read-only list of its enemies and heroes, and the
image browser, where clicking an image says what it's for. An image can be
given to a sheet ID (`sheets.json`), or made the map of a level that has none:
that makes a sheet ID (`smb3/stages/<level id>`) and notes the level in the
catalog's `sheets`.

A sheet of yours that isn't laid out like the one here (Luigi on his own, a
Goomba without the Bob-omb, another site's rip) needs its sprites described
your way: `sprites.json` (not committed) is read over the repo's entries, by
name. Each entry's keys replace the repo's: `sheet`, `frames`, `size`,
`transparent`, `recolor` (`[[from, to], ...]` colors swapped, as SMW's Luigi
is Mario in Luigi's colors); a `null` takes one out. A character or enemy goes
by its name, an extra by what it is (`smoke`, `bubble`, `SMW splash`,
`SMW digits`):

```json
{"sprites": {
  "smb1_luigi": {"sheet": "smb1/characters/luigi", "frames": {"stand": [0, 0], "walk": [[16, 0], [32, 0]]}},
  "smw_luigi": {"recolor": [[[80, 0, 0], [0, 80, 32]]]}
}}
```

(with `smb1/characters/luigi` named in `sheets.json`).

`SMW/scenes.png`, `SMW/scene-tiles.png`, `SMW/scene-water.png` and `SMB3/scene-tiles.png` (the
`.../built/...` IDs) aren't downloads: `tools/build_scenes.py` builds them from
the other sheets, and without them those scenes are cut from the level maps
instead.

Every sheet is optional. The board uses what it finds and leaves the rest out:
an enemy whose sheet isn't there never comes in, a scene whose tiles aren't
there is cut from its level map instead (or left out, without that either), and
the 1-up, the star, bubbles, splashes, puffs and the games' clock digits are
each skipped alone (the clock falls back to its own digits). A level whose
enemies are all missing gets stand-ins: whoever's on foot from the same game,
else from any game. It takes one level, one hero and one enemy (one SMW level
map, the Mario sheet and the Goomba & Bob-omb sheet is enough); with less, the
board shows just the clock, the log says what it found and where it looked, and
the studio's Live tab says so and points to the Sheets tab.

## Adding characters from a sprite sheet

Give the sheet an ID (`<game>/<kind>/<name>`, e.g. `smb1/characters/mario`), say
which file it is in `sheets.json` (or the studio's Sheets tab), and add an entry
to `characters.json` with that ID as its `sheet`: the frame size, the sheet's
background color (made transparent), and the top-left corner of each frame.
`stand` is required; `walk` (a list, played in a loop), `skid` and `jump` are
optional. Frames should face right. Sprites up to 16 px tall fit best: the clock
takes the top 8 rows.
