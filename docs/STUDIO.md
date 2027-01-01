# The studio

The web app for watching the board and changing what it shows.

```bash
.venv/bin/python studio.py          # then open http://localhost:8890
```

It runs on your computer. What you see in it is its own copy of the board, not the panel: to change the panel,
[deploy](#settings-and-deploying). [ARCHITECTURE.md](ARCHITECTURE.md) has how the two relate.

| Tab | What it's for | What it saves to |
|---|---|---|
| [Live](#live) | Watching the board, and trying things on it | Nothing |
| [Scenes](#scenes) | Picking pieces of a level to be scenes | `mario.json` |
| [Sprites](#sprites) | Placing heroes', enemies' and effects' frames, and how enemies behave | `sprites.json`, or the repo's |
| [Sheets](#sheets) | Which image is which sheet, and what's where on a map | `sheets.json`; `games.json`, or the repo's; `mario.json` |
| [Games](#games) | Each game's worlds, levels and groups, and its images | `games.json`, or the repo's |
| [Moves](#moves) | How each game moves: speeds, jumps, gravity | `tuning.json`, or the repo's |
| [Settings](#settings-and-deploying) (the gear) | The clock and panel, where the Pi is, and deploying | `config.json`, `.env` |

Where there's a **Save to** box, the first choice is your own file, which isn't committed and goes over the repo's.
Choose the repo's only to change it for everyone. The browser remembers which you chose.

Flags: `--port` for another port, `--panel 64x64` to try another size of display, `--config` for another settings file,
`--host 0.0.0.0` to open it to your network ([SETTINGS.md](SETTINGS.md#who-can-change-things)).

## Live

The board at its real pace. You can pause, step a frame, change speed, jump to any scene, send in an enemy,
make him walk off, set the time, and choose which games are in. Space plays and pauses, → steps, N and B
go to the next and previous scene.

- **Tour** goes through every scene, or every enemy, in turn and lists anything odd: an enemy that touches him, or
  never shows. With "Every way he can meet each", each enemy comes in again for each way it can go (stomped or
  jumped over, its shell kicked or carried, ridden...), the ways those lead to, and once with the star; a way that
  never came about is flagged. "Show his reasoning" says what he decided and why.
- **Size** is how big the display is drawn: to fit the window with the text under it, to fit on its own, or a set size.
- **Export** saves a frame or a GIF.

It picks up what the other tabs save when you come back to it. There's one board: two Live pages open at once share
its frames, so each skips some.

## Scenes

Each scene is a window of a level's map the size of this studio's panel (64×32, or 64×64 on a taller one). Saving a new panel size in Settings restarts the studio, and the picker follows that size. Pick a map on the left; its scenes are the boxes on it, and the preview
on the right is the selected one as the panel draws it, with Mario on the red line. Saving writes the set for this size and leaves the other sizes as they are. With **Scene size outlines** on in Settings, a 64×64 window also shows the 64×32 one at its foot.

- **Add** one with Add scene, or by double-clicking the map. **Drag** to move it. Left and right arrows move it a
  tile, up and down a pixel (Shift: 8). Delete removes it, Tab goes to the next.
- Boxes stick to the map's 16-pixel grid across. **Snap to surface** drops one onto the nearest thing Mario can stand on;
  hold Alt to place it freely.
- **Floor** is the 16 px tiles he may stand on. Untick a tile in the sidebar where the floor ends or has a gap. A gap is a drop: he walks on one stretch and jumps to another he can reach. Below the floor line, the map shades the tiles he may stand on, and the preview those he can't.
- **Water and ice** are set for each scene: under water, wading (and the row its surface is at), in a waterfall; and which tiles are ice, ticked as the floor's are. A new scene starts under water where its area says so, or its level's group is Water; else like the selected scene.
- **Map sky** is the color that's see-through on the map. It belongs to the map, at every size, so it's set in the Sheets
  tab. A map with no sky yet gets a guess when you save its first scenes.
- **Moving part** shows on the few SMW maps that have one (a sliding slab, a tide): where it stands in this scene. On one
  that's a tide, **Rises and falls** sets its limits. SMB3's 3-8 has the same for its water.
- **Mist in front** (or fish) shows on the few SMW maps that have it: where it is, left to right, as the scene comes on.
  It drifts left from there.

Save, then **Build scenes** ([BUILDING.md](BUILDING.md)). "All scenes" shows every built scene at once.

Pick flat ground with nothing solid on it. He doesn't bump into blocks or stop at pipes.

## Sprites

Pick a hero, an enemy or an effect, and its frames are boxed on its sheet, a color for each group (walk, squished, shell).

- **On the sheet:** drag a box to move it, or nudge it with the arrows (Shift: 8 pixels; Alt: resize). Drag on empty sheet
  to draw a new frame into the selected group, or double-click to drop one the usual size.
- **Sheet, Frames, Colors:** which sheet it's on and its frame size; its groups of frames and what each is for;
  which colors are see-through, and any to swap.
- **Behavior** (enemies): how it moves, and every setting it has with the game's own value. It plays the enemy against
  Mario as you change things, marks in red anywhere it touches him, and logs what he decided and why. "What would this
  change?" tries the enemy in all its scenes.
- **New enemy, New character, New effect** start one from scratch. Its name starts with its game: `smw_koopa_red`.
- **Save and try in Live** sends it straight into the scene.

In the list, ● marks one that your `sprites.json` changes ("Back to the repo's" undoes that), and "unused" an
enemy that's in no scene. Enemies are listed by family, so all of SMW's Koopas are together.

## Sheets

Which of your images is which sheet, and what each sheet adds. [SHEETS.md](SHEETS.md) is the guide to getting the images.

- **Choose an image** shows the images in the game's folder. Try one, and the boxes the board cuts are drawn over it: on
  the sprites if it's the right image, off them if not. Then **Use** it, or **Remove** the one it has.
- **Missing only** lists what isn't here yet.

A level's map also has:

- **Areas:** drag a rectangle over part of the map that's another kind of place: a bonus room, a flooded stretch. Scenes in it
  get its level, group and facts.
- **Sky** (SMB1 and SMB3): the color that's see-through on the map. Pick the open sky, not water. An area can have its own;
  a black room needs none.
- **Background, sky and nudge** (SMW): what's behind the map, for all of it or an area.
- **Doors, pipes and nets:** what he can leave by, the nets Koopas climb, and the lines a Grinder rides. The maps' own are
  known already, and a scene uses the ones it can, unless the Scenes tab turns one off there. For a map of your own, tick
  *Adding to the maps* in Settings, and Add buttons appear here. Drag one you add, or a net's or line's edges: it sticks
  to 8 pixels (hold Alt not to). It takes the mouse before an area does; hold Shift to reach the area. What you add is
  always saved to the repo's `mario.json`, whatever Save to says, and needs the map to have a scene in any size set.
  Areas are places on the map. A missed door or pipe is added here.
- **Tracks** (SMW): a line of any shape for a Grinder or Fuzzy. Click **Draw track**, then each corner on the map, and
  double-click the last one (or press Enter), or click the first again for a loop; Backspace takes a point back. Tick *Curved*, or double-click a corner, to round
  it, as far as its two sides leave room for. Drag a point to move it, double-click the line to add one, and Delete removes
  the one you clicked. A scene can use a track that comes in from outside it and goes out again, clear of the floor (of a loop, the part in view); the
  track's panel says what's wrong if it can't. A scene with a track or a line gets its Grinders and Fuzzies by itself. On a track they only come if he
  has a way past them.
- **Motion** (for a moving part): where it goes and how far.

After changing a background or water, build the scenes again.

## Games

Each game in one place: its name, images folder and page on The Spriters Resource; its worlds and levels in order;
its groups of look-alike levels and the enemies each has; a list of its enemies and heroes; and all its images, each
with what it's for. A level that something uses can't be taken out.

From **Images** you can give an image to a sheet, or make it the map of a level that has none.

## Moves

Compare the three games side by side. Expand a row to see its code default, notes and which enemies use it.
Search by name, description or reason, or choose:

- **Panel differences** for deliberate departures recorded in the tuning. A reference uses the same units as
  the input, including the [panel slowdown](BEHAVIOR.md#speeds-and-heights). **Panel choice** means there's
  no single game number to compare. Inherited SMW references aren't measurements of the other two games.
- **Saved overrides** for edits in `tuning.json` (yours) or `mario.json` (the repo's). For each game, yours
  wins over the repo's. If neither file sets a value and the game inherits it, it follows SMW's tuning.

Choose **Save to** before editing. The ↺ button removes the override in that file; preview the resulting value
before saving. If your own value masks the repo's, reset yours first. **Cancel** leaves both files alone.

When you edit a value, the studio starts checking the scenes it reaches. Wait for the report to see what gets worse, better, or only moves.
Click an enemy in the report to watch that very run.

## Settings and deploying

The page explains each setting; [SETTINGS.md](SETTINGS.md) has them all. **Deploy to Pi** copies everything the board needs
to the Pi and restarts it, once you've said where the Pi is ([SETUP.md](SETUP.md)).
