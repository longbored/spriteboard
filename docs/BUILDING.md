# How scenes are built

A scene is a 64×32 window of a level's map. **Build scenes** (`tools/build_scenes.py`) finds each of its 16×16 tiles on the
game's tileset sheet and writes down where it is, in `scenes.json`. The board draws the scene from the tileset:

- **The Pi doesn't need the maps**, which are big. Deploying leaves them behind.
- **The colors match.** SMB1's and SMB3's maps have other palettes than their sprites. The tilesets don't.
- **Tiles can move.** A map holds one frame of a coin; the tileset has them all.

A scene that isn't built is cut from its map, if the map is here. So it shows in the studio, but not on the Pi.

## Running it

Press **Build scenes** in the Scenes tab, or:

```bash
.venv/bin/python tools/build_scenes.py
```

Run it after changing a level's scenes, or an SMW map's background or moving part. It leaves alone the levels whose maps
or tilesets aren't here, and those whose map is [another drawing](SHEETS.md#if-the-site-has-a-new-version-of-a-map).

It also makes up to four images: `scenes.png`, `scene-tiles.png` and `scene-water.png` in `SMW/`, and
`scene-tiles.png` in `SMB3/`. They belong with that `scenes.json`, so keep them together.

## When a tile comes out wrong

The build says which tiles it couldn't find. SMB1 leaves them empty, SMB3 redraws them from the map in the tileset's colors, and SMW cuts them from the map.

- Usually a tileset is missing: add it in the Sheets tab and build again.
- Often it's a label drawn on the map. Pick the scene somewhere else.

## SMW's backgrounds

SMW's maps are see-through where the background shows, so each map's entry in `games.example.json` names one
([DATA.md](DATA.md#places-on-a-map)). Change it in the Sheets tab. It goes where the game draws it; `bg_shift` nudges it.

Those names came from the game itself, through a level editor, and are in `tools/smw_levels.json`. You only need
`tools/lunar_magic.py` to make that file again.
