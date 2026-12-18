# The studio

The local web app for watching the board and editing everything it shows.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python studio.py                 # --config config.preview.json: all three games
```

Then open <http://localhost:8890> (`--port` for another; it only answers this
machine unless you give `--host 0.0.0.0`, and then another machine changes
nothing without the studio token: SETUP.md). The studio's Live tab is the panel at its real pace,
with controls: pause, step a frame, ×¼ to ×16, any scene (numbered as
`demo.py` numbers them), walk off now, send in an enemy, the everyday loop on
or off, the time, the clock's rate, and which games' scenes are in. The
readout shows the scene's water and ice. Keys: space plays and pauses, →
steps, n and b go to the next and previous scene. The engine only runs while
the page is asking for frames, a short batch at a time, which the page plays
on its own clock; so the picture never runs fast, and leaving the page pauses
the board. It keeps no playlist, so it doesn't touch `.playlist.json`.
The Scenes tab is the scene picker (below), served by the studio under
`/scenes/`; when you go back to Live, it reloads the scenes if the picker saved
or built anything.

The Sprites tab places each character's frames (`characters.json`) and each
enemy's (`mario.json`'s `enemies`) on its sheet. Pick one from the list: its
frames are boxed on the sheet, a color per group (walk, squished, shell...).
Click a box to select it and drag it, or nudge it with the arrows (shift: 8
px; alt+arrows resize it, which gives it a size of its own); drag on the sheet
to draw a new frame into the selected group, or double-click to drop one the
entry's size. The form keeps its name and a preview of the selected group (at
about the game's rate) on top, and the rest in tabs: **Sheet** (the sheet,
frame size, facing), **Frames** (the groups, each saying what it's for, the
ones its class can draw as slots to add, the indoor colors), **Colors** (the
see-through colors, and swapped colors, `recolor`, picked off the sheet or from
its palette) and **Behavior** (an enemy's moves and settings, with a replay of
it against Mario that runs again as you drag a setting's slider, marks in
red anywhere it touches him, and logs what Mario decides and why, with the
numbers and links to the values behind each). Save checks every frame is on the sheet and
writes only that entry. "Save to" says where: **my sprites.json** (the
default) keeps only what differs from the repo's entry in your `sprites.json`,
so the repo's later changes to the rest still reach you; **the repo's entry**
writes `characters.json` or `mario.json` itself (an enemy's lines, the rest of
the file as it was) and takes it out of your `sprites.json`. The browser
remembers which. A sprite of yours is marked ● in the list, and its form says
what your `sprites.json` changes, with "Back to the repo's". "Save and try in
Live" then sends it into the Live scene (an enemy walks on; a character takes
over the scene). "New enemy" and "New character" start one from scratch.

The **Moves** tab is each game's tuning (`spriteboard/mario/games.py`) side by
side: Mario's speeds and moves, gravity, water, ice, enemies, the star. Each
value says what it's for, where each game's number comes from, and which
enemies go by it; SMB1 and SMB3 use SMW's where they don't set their own. A
change waits, pinned at the bottom, while it's checked: every enemy in every
scene it reaches is run as things are and with it (and each level over a
minute change), and the report says what gets worse (it touches Mario now,
it's no longer stomped, the clock misses the minute), what gets better, and
what only moves (stomped 0.2 s sooner on average...); an enemy in it opens in
the Sprites tab, replaying that very run. Save puts it in your `tuning.json`
(not committed) or the repo's `mario.json` (its game's `"tuning"`), and Live
is rebuilt with it. An enemy setting whose default is its game's links there.
Behavior in the Sprites tab has the same check for an enemy's settings as
edited ("What would this change?": its own scenes).

Its Effects are each game's air bubble under water (`mario.json`'s `bubble`,
every game's unless the game has its own under `games`, as SMW and SMB3 do),
its splash at the water's surface and waterfall spray (SMB3's `splash` and
`spray`, SMW's `splash`), and its puff of smoke (SMB3's `puff`). A bubble is one frame, in a group called bubble; a splash or spray is
one group named for it (a frame a step), or groups step1, step2... (each step
one frame, or a choice of frames picked at random). The preview plays them at
the board's rate. "New effect" gives a game one of its own.

A name is its game, then what it is: `smb1_mario`, `smw_luigi`, `smb1_goomba`,
`smb3_cheep_swim`, `smw_koopa_red`, `smw_net_koopa_green` (Save refuses one whose
name doesn't start with its sheet's game). The list has them by game, without
the prefix: its characters, then its enemies by family. An enemy's `"family"` names the character it's a
form of, so SMW's Koopas (each color walking, the Paratroopas, the net Koopas)
are under Koopa, whatever their color or way of moving. Only the picker reads
it; the board still treats each entry as its own enemy. Set it in the form's
Family box.

The older way, the emulator's own view:

```bash
.venv/bin/python main.py --time 11:58
```

Then open <http://localhost:8888>. That's the emulator's browser view, set up
in `emulator_config.json`.

To see it with all three games (SMB1, SMB3 and SMW), add `--config config.preview.json`
(or start the `panel-preview` entry in `.claude/launch.json`, which opens it at
noon).

Useful flags: `--time HH:MM`, `--date YYYY-MM-DD`, `--speed N`,
`--cast smb1_mario,smb1_luigi`. `--snapshot out.png`
writes a single frame, scaled up 10×.

## Picking scenes: the scene picker

It's the studio's Scenes tab. To run it on its own:
`.venv/bin/python tools/scene_picker.py`, then open http://localhost:8765
(SMB1, SMB3 and SMW: switch with the buttons above the map list).

- Pick a map on the left. Its scenes from `mario.json` show as boxes; the
  preview on the right is the scene as the panel draws it, with Mario
  standing on the red ground line.
- Add scene (or double-click an empty spot on the map) adds another scene;
  drag a box to move it. Boxes sit on the map's 16 px tile grid across. Snap
  to surface drops a box onto the nearest thing Mario can stand on (hold Alt
  to place it freely). Left/right arrows move a tile, up/down nudge 1 px
  (Shift: 8), Delete removes, Tab steps through.
- Walk from / to set where Mario may wander in the window (0–48).
- For a new map, check the map sky (the color made see-through and drawn
  behind the scenes: pick the open sky, not water).
- SMW maps have no map sky to pick: the map's background, sky color and nudge
  are shown here, and changed in the Sheets tab ("This map", and per place on the map:
  an area's background, sky and nudge, with a small preview; "Pick from the
  backgrounds…" shows each background whole). The preview here animates
  animated backgrounds.
- Water (none, under water, wading with the row its surface is at, or in a
  waterfall) and ice (none, all the floor, or stretches like `32-64, 0-16`)
  are set for the selected scene (a new scene starts with the selected
  one's), so a level can mix them. The preview shows the surface and the
  ice as cyan lines.
- On a map with a moving part (SMW; see "Moving parts in scenes"), the map view draws
  the part and the scene's **Moving part** row places it: Show it, a slider, a number.
- The level's doors, pipes, nets and Grinder line are drawn on the map, each with a label
  (Door, Pipe exit, Pipe, Net, Grinder line), and SMB3's donut lifts as blue dashed boxes,
  with a "Show them on the map" box. They are read only here: they're edited in the Sheets
  tab (below), and a save here leaves them as they are.
- Save writes the level's `pieces`, `top`, `sky` (not SMW's), `underwater` and `slippery` into
  `mario.json` (new levels get goombas and koopas); Build scenes runs
  `tools/build_scenes.py`. Then deploy as usual.

### Doors, pipes and nets: the Sheets tab

A stage map's marks are edited in the Sheets tab, in the form's **Doors, pipes and nets**
group under the map's areas, drawn over the same image (the Background box and zoom work as
they do for areas). They belong to the map's level in `mario.json` (`exits` `[kind, x, width]`,
`pipes` `[x, width]`, `nets` `[x0, x1, y of the mesh's bottom row]`, `grinder_line`
`[x0, x1, y]`; `spriteboard/mario/stage.py` says what each does), so a map that has no level
entry there says that its scenes must be picked in the Scenes tab first.

- **Add** door, pipe exit, pipe, net or Grinder line (one a map) puts one in the middle of
  what's on screen. Each is drawn in its kind's color with a label: green doors and pipe
  exits, teal pipes, orange nets, violet Grinder line. The list names each and where it is.
- **The selected one** has labeled number fields: **Left edge**, **Width** and **Right edge**
  (pixels from the map's left edge; a door or pipe stands at the floor of the nearest scene,
  so that's all it has), a net's **Bottom** (the row of its mesh's bottom, from the map's top
  edge) and the Grinder line's **Height of the line**; a door or pipe exit has its **Kind**.
  Nothing is narrower than 8 px.
- **On the map:** click selects. Drag its middle to move it; drag its left or right edge
  (a net's bottom edge too, which moves its y) to resize it; the selected one shows handles
  and the cursor says which edge. Edges can be grabbed from 6 screen pixels outside the mark
  at any zoom. Positions snap to 8 px; hold Alt to place freely. The arrow keys nudge the
  selected mark 1 px (Shift: 8; Alt moves the right edge), Delete removes it, Escape lets go.
- **Marks and areas:** a mark's body and edges take the mouse before an area does, so
  dragging on a mark never draws or moves an area; hold Shift to reach the area under it.
  Drag on empty map to draw an area as before.
- **Saving:** the areas' Save button saves the tab's map as a whole; its marks go by their own
  request (`/api/sheets/marks/save`, `areas.save_marks`), which changes only that level's
  mark keys in `mario.json` as text (a key whose value is what it was isn't touched, an empty
  one is taken out, no other line moves) and reloads the board. They are not part of "Save
  to": `mario.json` is the repo's. The map's changes (areas, name, background, marks) count as
  unsaved together: Discard puts them all back, and leaving the map or the page asks first.

### Moving parts in scenes

Some SMW levels have a layer that moves in the game: stone slabs that slide in and out
of a castle room, pillars that rise and fall, the tide in Mondo 1-2. Each is a **moving
part**: an image the same size as its map (`"role": "moving"` in `games.example.json`),
drawn in the map's own coordinates at rest, that the game shifts as a whole along one
axis. A still scene needs only one number for it, its offset along that axis. Nothing
here is animated, except SMW's water (see "The water" below): the board draws the
built scene as it is.

- **Where its motion lives.** The part's own `sheets` entry has a `"motion"`: `of` (the
  map it moves over), `kind` (`slide`: a solid layer-2 stage part; `tide`: water rising
  and falling; `still`: never moves, like a backdrop or a water overlay whose surface is
  fixed), `layer` (`behind`: under the stage's own pixels, over the background; `front`:
  over everything, as water is), `axis`, `range` and `start` (where the game has it when
  the level loads), an optional `path` (Donut Plains 2: the game's offset by camera x), an optional `drift` (a front part's texture sliding across, px a game frame: the water) and
  an `about` sentence. The numbers come from the game's disassembly. Edit it in the
  Sheets tab (select the moving part; Save motion goes to `games.json` or the repo's
  `games.example.json`, like the map settings).
- **How a scene places it.** A scene on that map can say `"moving"` in its own settings
  (the 5th item of its piece in `mario.json`): a number (its offset), `false` (the part
  left out), or nothing (the part's `start`, which is what the game shows). In the Scenes
  tab the map view draws the part (toolbar **Moving part** box) and the scene form has a
  **Moving part** row: **Show it**, a slider over the range with ticks at its ends and at
  the start, **Where the game starts it**, and, for a part with a path, **The game's,
  here**. The map view and the 64x32 preview follow the slider; a scene whose part isn't at
  its start is tagged in the list (`moving +48`).
- **What the build does.** `tools/build_scenes.py` draws the part into the built scene:
  `behind` into the scene's background (so the stage's opaque pixels still cover it),
  `front` into the stage's tiles it covers (cut from the map with the part over them), unless it's
  a water part (below), which the board draws itself. A
  part that is solid changes where the floor is: set the scene's walk range and top
  against what you see. Every scene on a map with a part shows it now (at its start)
  once built again; the board itself reads nothing new except for the water.
- **The water.** The four SMW levels with a water layer (Mondo 1-2's tide; Cookie Mountain's
  sub area, Vanilla Secret 3 and Yoshi's Island 4, whose surface never moves) have a `front`
  part with a `"drift": -1` in its motion: px a game frame its texture slides across relative to
  the stage (left: the game's layer 3 scrolls one pixel a frame, all the time, whatever the
  camera does; its ripples repeat every 16 px). Such a part isn't baked into the scene's
  tiles: the scene in `scenes.json` has a `water` entry (the part's 16 px column of
  rows, in `SMW/scene-water.png`, with the image's checkerboard of see-through water
  turned into smooth half-transparent water; where its surface is at rest; where it starts)
  and `scene.py` draws it in front of the stage, the enemies and the hero, tiled across and
  drifting, slowed like the fish layer (the game's 60 px/s is 14 here). He doesn't swim in it: in
  the game this layer is only a picture in front of him, and he walks and jumps as on dry land.
  A scene's `moving` places it as before (`false` leaves it out; without one, still: at the
  part's `start`, its ripples drifting). For a `tide` part (Mondo) a scene can also say
  `"tide": [upper, lower]` (offsets in the part's range, upper < lower): its water then rises
  and falls between them at the game's pace (`spriteboard/mario/tide.py`: 1/4 px a game frame
  after a 16-frame ramp, five seconds at each end, up first, slowed like everything that moves
  up and down), starting at `moving` (or the part's start, held inside the limits). In the
  Scenes tab the Moving part row of a tide part has **Rises and falls** and its upper and lower
  fields, with the high and low tide drawn as two lines on the map; the list tags the scene
  `tide 0–112`. The Sheets tab's motion form has the part's **Drift**.
- **3-8's water.** The floating level's water (`floating.py`) is drawn in front of the floor's
  blocks and the scenery, behind the hero and the enemies. A 3-8 scene can say
  `"tide": [upper, lower]` too: the map's y of the water's surface at its highest and lowest (it's
  `PosV + 160`, the game's own range 305 to 399). Every rise and fall then turns at those two
  limits at the game's speeds, none at random, and rests at the lower one; without a `tide`
  the scene keeps its random rises. In the Scenes tab a floating level has a **Water** row with
  the same checkbox and fields, and the two limits are lines on the map.

## Demo: checking every scene and enemy

`demo.py` is a separate test program:

- `demo.py scenes` shows every scene in turn with its number in the top-right
  corner, and prints it (`scene 37: 2-3, x=1156`), so a scene can be referred
  to by number. Numbers follow the order in `mario.json`.
- `demo.py characters` runs each enemy, in each of its colorings, through
  being dealt with.
- While it runs, type (each followed by Enter): nothing for next, `b` for
  back, a number to jump, `p` to pause, and `q` to quit. `--seconds N` sets the time per scene, `--start N` where
  to begin, and `--sheet out.png` draws every scene into one numbered image
  instead.

On the Pi, stop the sprite board first, since only one program can drive the
panel:

```bash
sudo systemctl stop spriteboard
cd ~/spriteboard && sudo .venv/bin/python demo.py scenes
sudo systemctl start spriteboard
```
