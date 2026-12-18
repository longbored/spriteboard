# How scenes are built

What **Build scenes** does (`tools/build_scenes.py`), and why the board needs it. You don't need any of this to pick
scenes; it's for when a tile comes out wrong, or for working on the build.

## Why tiles

A scene is a 64×32 window of a level's map. The board doesn't paste that window in. The build finds each of its 16×16
tiles on the game's tileset sheet and writes down where it is, in `scenes.json`. The board then draws the scene from the
tileset:

- **The Pi doesn't need the maps**, which are big. Deploying leaves them behind.
- **The colors match.** SMB1's and SMB3's maps were ripped with other palettes than their sprites. A tile from the tileset is in
  the same palette as the enemies.
- **Tiles can move.** A map holds one frame of a coin or a ?-block; the tileset has them all.

A scene that hasn't been built is cut from its map instead, if the map is here. That's why a new scene shows in the
studio before you build it, and why it wouldn't show on the Pi.

## Running it

```bash
.venv/bin/python tools/build_scenes.py
```

Or press **Build scenes** in the Scenes tab. Run it after any change to a level's scenes, or to an SMW map's
background. It takes a minute or two with all three games. It builds the levels whose maps and tilesets are here and
leaves the others' scenes as they were.

It writes `scenes.json` and up to four images, which have to stay together, as they're one build's:

| Image | What's in it |
|---|---|
| `SMW/scenes.png` | What's behind each SMW scene |
| `SMW/scene-tiles.png` | SMW tiles that are on no sheet |
| `SMW/scene-water.png` | SMW's moving water |
| `SMB3/scene-tiles.png` | SMB3 tiles redrawn in the tileset's colors |

## Finding a tile

How hard it looks depends on the game:

- **SMB1:** the tileset is in tidy cells, matched by pattern (which pixels share a color), as the colors differ. One
  that isn't there is left empty, and the build says which. It's often a label drawn on the map.
- **SMB3:** the same, but searching the whole sheet, as its tiles aren't in a grid. One that isn't there is redrawn from the map in the
  tileset's colors.
- **SMW:** maps and sheets share their colors, so a tile is looked up exactly, on every sheet in `SMW/Tilesets/` and the tiles,
  pipes and objects in `SMW/Miscellaneous/`. Failing that: as one flat color, then in slightly
  different colors, then in 8×8 quarters. One on no sheet at all is cut from the map.

**To fix a miss**, get the missing tileset in place (the Sheets tab) and build again. There's no way to add a tile by
hand. If the build says it redrew something that turns out to be a label on the map, pick the scene somewhere else.

## More than 64×32

A bigger panel shows more of the map, so each scene is built up to 128×128, with its own 64×32 at the bottom left. There's
less above it near the top of a map, or of an SMB1 map's 240-pixel band, since what's over that is another room.
Past the map's edge it's sky.

Everything about a scene (its background, whether it's under water) is worked out from its own 64×32, so a 64×32 panel
shows the same whatever is round it.

## SMW: the stage over a background

SMW's maps are only the stage, see-through where the background shows. So an SMW scene is three layers: the sky
color, a background, and the stage. `tools/smw.py` has what the build and the studio share about them.

**The backgrounds** are two sheets in `SMW/Backgrounds/`, grids of panels 512 pixels wide that repeat across. Each has an
ID (`S00`... still, `A0`... animated) and a name, which is ours: the sheets don't name them. The sheets' sky is a
placeholder teal, filled in with the level's own sky color.

**Which background** a map has is in its entry in `games.example.json` ([DATA.md](DATA.md#places-on-a-map)). Change
it in the Sheets tab. A map that isn't listed gets a guess from its world and kind of level.

**Where it lies** is where the game draws it: pixel for pixel on the stage, from the top down. `bg_shift` nudges it.

**Two odd ones:**

- **Arches** (`A17`) is only in Ludwig's boss room, where the game draws it with sprites. Its sheet row is the arches,
  then two frames of torch flame on their own, so the build puts the flames over the arches. That room's map is
  painted on solid black, so its all-black tiles are taken as see-through (`ON_BLACK`).
- **The fish** (`S82`, "Stars" on the sheet) are a layer in front of everything, in three levels. They drift left as in the
  game. The build cuts the band of them at the scene's height, and the board slides it.

**Animated tiles** (?-blocks, coins, berries, the water's surface) are found by matching any of their frames on the
map. The scene lists where they are, and the board cycles them.

**Moving parts** ([DATA.md](DATA.md#moving-parts)) are drawn into the scene where they stand: one that's `behind` goes
into the background, one in `front` over the stage's tiles. If a part is solid it changes where the floor is, so
check the scene's walk range and top against what you see. Water isn't drawn in: the board gets a 16-pixel strip of it
and moves it itself.

## Where SMW's facts came from

`tools/smw_levels.json` says which background, sky and enemies the game gives each stage map. It was read once from Lunar
Magic, a level editor for SMW, and is committed, so you don't need to do this again:

```bash
.venv/bin/python tools/lunar_magic.py "/path/to/Exported"           # every level as a PNG: backgrounds and skies
.venv/bin/python tools/lunar_magic.py --levels "/path/to/Levels"    # its .mwl files: where each enemy is
```

The first matches each map to an exported level and sees which background shows through its holes. It finds about two
thirds of them. The rest draw theirs on the stage itself, or weren't exported.

A level you add in the Scenes tab starts with the enemies this table has for it (`smw.default_enemies`). An enemy the
board doesn't have yet gets a stand-in (`smw.KINDS`).
