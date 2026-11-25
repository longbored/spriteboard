# Sprite board

An off-season scene for the 64×32 LED panel on `raspberrypi`, the Pi that shows MLB
scores in season: a non-interactive animated loop with a small clock in a corner.
There are two themes (`"theme"` in `config.json`, or `--theme`):

## Mario theme (the default when `spriteboard/sprites/mario.json` exists)

- **Levels:** `mario.json` lists levels, each with its 64×32 scenes (where they
  are on the level's map) and the enemies that appear there. The board draws
  each scene from tiles of the tileset sheet, as listed in `scenes.json`, so it
  needs only four sheets: characters, enemies, items and tileset. The level maps
  are only needed on the Mac, to cut a new scene: after changing `pieces`, run
  `.venv/bin/python tools/build_scenes.py`. It splits each scene into the
  level's 16 px tiles and finds each one on its game's tileset by its pattern
  (SMB1's tileset is in tidy cells; SMB3's is searched as a whole, and the
  few tiles it only shows with coloured frames over their edges are redrawn
  from the map in its palette, into `SMB3/scene-tiles.png`); the maps
  and tileset use different emulator palettes, so colours come out in the
  tileset's palette (the same one the sprites use). There are 36
  scenes. From Super Mario Bros., 20 from 13 levels: World 1 (hills,
  underground, treetops, the castle and Bowser's bridge), plus 2-1 (cloud floor,
  trees), 2-2 (seabed), 2-3 (bridge), 3-1 (night trees and bridge), 3-3 (night
  treetop), 4-3 (mushroom top), 5-1 (white trees), 6-2 (night hill) and 6-3
  (night ground and snowy treetop). From Super Mario Bros. 3, 16 from 8 levels:
  Grass Land 1-1 (the raised wooden ground, bushes, and on top of the
  white/pink blocks, the floating pink block, the brick stack and the cloud
  row), 1-2 (a big hill, round bushes), 1-3 (pastel blocks, a tree hill), 1-4,
  1-5 and 1-6 (hills and bushes), and Desert Land 2-1 (pyramids) and 2-4
  (desert ground, and on top of the block wall between palms), walked by SMB3's small Mario
  and Luigi among SMB3 Goombas and Koopas, under SMB3's pale cyan sky. All the
  scenes are shuffled together. Scenes only use flat ground with
  nothing solid, no coins and no blocks to bump into, since the hero can't
  interact with those.
- **Sky:** each map's flat sky colour is made transparent, so the shared sky
  shows through: day/night, sun, moon, stars, clouds and weather. Maps with a
  black night sky drawn in (`"night": true`: 3-1, 3-3, 6-2, 6-3) join the
  shuffle only after sunset. A piece with no sky (underground, castle,
  underwater) gets no weather and no dimming at dusk or night, and its enemies
  use the level's indoor colours (`"indoor": "castle"` for 1-4, underground
  otherwise). A mostly-black scene counts as indoors even with a few
  sky-coloured pixels in it; `"underwater": true` marks a level whose water is
  its sky colour (SMB3 3-1).
- **The loop:** the hero walks in from one side and wanders. Every so often an
  enemy walks on from either side: Goombas mostly, green Koopas now and then,
  and rarer Buzzy Beetles (Goomba-sized, but they leave a shell like a Koopa).
  The hero watches it come part of the way in, then heads for it, jumps and
  lands on it. A Goomba flattens; a Koopa or Beetle drops into its shell, which
  the hero kicks off the screen. On 2-3's bridges, red Cheep-Cheeps shoot up from
  below instead while the hero stands still: they hit the soles of his feet,
  bump him up a little, flip over and drop away. Others fly past, up and away or
  down and in, on paths planned so they never touch him. Now and then a
  Paratroopa bounces through in big, evenly sized bounces (mostly off the top):
  the hero steps to the middle and stands still, and one bounce carries it
  clean over him and on off the other side. On 5-1 and 6-3, Bullet Bills fly
  straight across at ground height: the hero either jumps onto one (it drops
  away) or springs straight up and lets it shoot underneath. On the seabed, a Cheep-Cheep now and
  then swims straight across just over the hero's head (its lower half shows). In
  the castle (1-4), one of Bowser's flames now and then roars in from the right,
  just over his head.
  SMB3's fortresses have Dry Bones: stomped, one falls into a heap of bones
  (the hero steps back from it), shakes, pulls itself together and walks off
  away from him. A Boo creeps up behind the hero; when it gets there he turns
  round, it hides its face and freezes, then floats up and away. The airship
  has cannonballs and Bullet Bills, and Rocky Wrenches that pop up out of a
  hatch in the deck, throw a spinning wrench for the hero to hop over, and get
  stomped back down; and in 3-1's water red Cheep-Cheeps swim
  over his head while Bloopers pulse in, bob in front of him and pulse off up
  and away. Passers-by wait for the hero to stop walking before they come.
- **The clock as the score:** when an enemy is stomped, the time pops out of it,
  floats to the top and stays there until the next stomp (before the first
  stomp it sits in its configured corner).
- **The minute turns over on a stomp:** the clock only changes to a new minute
  when the hero lands on something right as the minute changes. For the last
  15 s of each minute no new enemies come; then the hero stops, one is sent in
  from the side that gives the right timing, and he jumps so he lands on it
  0.1 s after the minute. On 2-3 it's a Cheep-Cheep up into his feet; on the
  airship, a cannonball or Bullet Bill he stomps (about half a second late); on the
  seabed, the fish passing over his head drops the new time. If that ever fails,
  the clock catches up 6 s late rather than stay wrong. The hero only walks off
  to the next scene well clear of a minute change.
- **1-ups:** on the hour, a 1-up mushroom slides in instead and the hero catches
  it right as the hour changes: "1UP" floats up and the new time comes with it.
  Now and then (`oneup.chance`) one slides in at random for him to go and grab.
- **Underwater**, an air bubble (from the character sheet's tilemap) rises from
  the hero every couple of seconds.
- **Scenes:** after `piece_minutes` (1) the hero walks off one edge (mostly the nearer one; on the next scene he walks on from the other, as if he kept going) and
  the next scene starts, always well clear of a minute change, so each scene
  gets about a minute and one minute-turnover stomp. Scenes from all levels are shuffled together; each plays
  once before any repeats (`"order": "levels"` plays them level by level). The
  run is saved in `.playlist.json` (on the Pi; not in git, and left out of the
  deploy), so a restart carries on with it rather than reshuffling; scenes added
  since slip into what's left of it. Night-sky scenes wait in the run until
  after dark rather than being skipped. Mario walks about three scenes to
  Luigi's one (`cast_weights`), picked at random.
- **The jump goes off the top:** the panel has 7 rows of ground, so to land on a
  16 px Goomba (or a 24 px Koopa) the hero leaves the top edge for a moment.
- **`mario.json` keys:**
  - each level: `sheet`, `sky` (the colour made transparent), `top` (the map
    row the slice starts at), `pieces` (`[x, walk_from, walk_to]`, with an
    optional 4th number overriding `top`), `enemies` (kind → how often it's
    picked), and optionally `game` (`SMB1` if not given), `night`, `indoor`, and
    `day_sky` (its own day sky instead of its game's, as for SMB3's desert levels),
    and `erase` (map boxes `[x0, y0, x1, y1]` whose black pixels become sky, for
    things the window cuts off, like palm trunks whose fronds sit above it).
  - `games`: each game's day `sky` colour and `cast` (characters from
    `characters.json`).
  - `enemies` at the top level: where each enemy's frames are (`walk`, then
    `squished` or `shell`; Dry Bones' `collapse`, `pile` and `shake`), `faces: left` if the sheet draws it facing left,
    `underground` / `castle` for the same frames in those colours, and
    `behaviour` for the ones that don't walk on: `leap` (up into the
    hero's feet), `arc` (flies past), `hop` (hops over him), `bullet` (flies
    across; stomped or jumped over), `swim` (swims over his head), `flame`
    (Bowser's fire, over his head), `bones` (walks on; stomped, falls apart and
    gets up again), `float` (a Boo, creeping up behind him), `blooper` or `wrench` (Rocky
    Wrench, with `aim`, `throw`, `duck` and the thrown `wrench`'s spin).
    SMB3's enemy sheet is full of notes and palette swatches: take frames only
    from cells on the plain light-blue background (pink are unused enemies,
    purple are palettes that don't appear), and the palette of the level they're for.
  - `oneup`: where the 1-up and its "1UP" are on the items sheet, and `chance`.
  - `order`, `piece_minutes` and `enemy_every` (seconds) set the pace.

## Picking scenes: the scene picker

`.venv/bin/python tools/scene_picker.py`, then open http://localhost:8765
(SMB1 and SMB3: switch with the buttons above the map list).

- Pick a map on the left. Its scenes from `mario.json` show as boxes; the
  preview on the right is the scene as the panel draws it, with Mario
  standing on the red ground line.
- Add scene (or double-click an empty spot on the map) adds another scene;
  drag a box to move it. Boxes sit on the map's 16 px tile grid across. Snap
  to surface drops a box onto the nearest thing Mario can stand on (hold Alt
  to place it freely). Left/right arrows move a tile, up/down nudge 1 px
  (Shift: 8), Delete removes, Tab steps through.
- Walk from / to set where Mario may wander in the window (0–48).
- For a new map, check the map sky (the colour made see-through: pick the
  open sky, not water) and whether the panel keeps that sky or uses the
  game's usual one.
- Save writes the level's `pieces`, `top`, `sky` and `day_sky` into
  `mario.json` (new levels get goombas and koopas); Build scenes runs
  `tools/build_scenes.py`. Then deploy as usual.

## Demo: checking every scene and enemy

`demo.py` is a separate test program:

- `demo.py scenes` shows every scene in turn with its number in the top-right
  corner, and prints it (`scene 37: 2-3, x=1156`), so a scene can be referred
  to by number. Numbers follow the order in `mario.json`.
- `demo.py characters` runs each enemy, in each of its colourings, through
  being dealt with.
- While it runs, type (each followed by Enter): nothing for next, `b` for
  back, a number to jump, `p` to pause, `n` for night (again for day), `d` for
  dusk, then dawn, then day, and `q` to quit. `--seconds N` sets the time per scene, `--start N` where
  to begin, and `--sheet out.png` draws every scene into one numbered image
  instead.

On the Pi, stop the sprite board first, since only one program can drive the
panel:

```bash
sudo systemctl stop spriteboard
sudo /home/pi/mlb-led-scoreboard/venv/bin/python3 ~/spriteboard/demo.py scenes
sudo systemctl start spriteboard
```

## Cottage theme

A cottage under snow-capped mountains, with pixel-art characters:

- **The cast** walks around from 07:00 to 21:00, then goes home one at a time
  (6 minutes apart). The window stays lit until 22:30, then Z's drift up.
  By default the cast is every character in `spriteboard/sprites/characters.json`,
  currently Mario and Luigi, cut from the NES sprite sheet in that folder. They
  skid when they turn around and jump now and then. With no sheet, the original
  kid in the red beanie walks instead (he carries an umbrella in the rain).
- **The cat** walks, sits and naps, and mostly sleeps at night.
- **The slime** hops around, glowing a little after dark.
- **Sky:** sunrise and sunset are calculated for New York. The sun and moon
  cross the sky, the moon shows its real phase, and stars twinkle at night.
  Birds fly by in the day and bats at dusk.
- **Weather** from OpenWeatherMap (it reuses the scoreboard's key): clouds,
  rain, snow, thunderstorms with lightning, and fog. Snow builds up on the
  ground and trees, and after a heavy snowfall a snowman appears.
- **Holiday lights** on the cottage from 25 November through December.

## Layout

| Path | What |
|---|---|
| `main.py` | Entry point: panel or emulator, clock, weather feed, main loop |
| `demo.py` | Test program: every scene numbered, every enemy's defeat |
| `spriteboard/sprites.py` | The built-in sprites, drawn as text grids |
| `spriteboard/sheets.py` | Cuts characters out of sprite sheets |
| `spriteboard/sprites/` | `mario.json`, `scenes.json` and `characters.json` (where everything is on the sheets) |
| `spriteboard/sprites/SMB1/` | Super Mario Bros. sheets: characters, enemies, items, tileset, and the level maps (Mac only) |
| `spriteboard/sprites/SMB3/` | Super Mario Bros. 3 sheets |
| `spriteboard/scene.py` | The cottage scene, plus the shared sky, weather and clock |
| `spriteboard/mario.py` | The Mario theme: level pieces, hero, enemies |
| `spriteboard/astro.py` | Sunrise/sunset and moon phase (no network) |
| `spriteboard/weather.py` | OpenWeatherMap polling (every 10 min) |
| `spriteboard/font.py` | Clock digits: 3×5 (small) and 5×7 (large) |
| `tools/build_scenes.py` | Rebuilds `scenes.json` (scenes as tileset tiles) from the level maps |
| `tools/scene_picker.py` | Local web tool for choosing scenes by dragging boxes over a map |
| `deploy/spriteboard.service` | systemd unit for the Pi |
| `deploy/season.sh` | Switches the Pi between the scoreboard and the sprite board |

## Preview on the Mac

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python main.py --time 16:40 --speed 30
```

Then open <http://localhost:8888>. That's the emulator's browser view, set up
in `emulator_config.json`.

Useful flags: `--time HH:MM`, `--date YYYY-MM-DD`, `--speed N`,
`--weather clear|clouds|rain|snow|storm|fog`, `--intensity 1.4`,
`--snow-cover 1`, `--theme mario|cottage`, `--cast mario,luigi` (or `wanderer`). `--snapshot out.png`
writes a single frame, scaled up 10×.

## Adding characters from a sprite sheet

Put the PNG in a folder under `spriteboard/sprites/` (e.g. `SMB1/`) and add an
entry to `characters.json`, with the sheet's path relative to that file:
the frame size, the sheet's background colour (made transparent), and the
top-left corner of each frame. `stand` is required; `walk` (a list, played in a
loop), `skid` and `jump` are optional. Frames should face right. Sprites up to
16 px tall fit best: the clock takes the top 8 rows.

## Settings

Copy `config.example.json` to `config.json` (it isn't committed). Every key is
optional:

- `theme`: `mario` or `cottage`
- `clock`: `{"size": "small" | "large", "corner": "top-left" | "top-right" | "bottom-left" | "bottom-right" | "top-center"}`;
  the default is small, top-left
- `cast`: which characters walk, e.g. `["mario", "luigi"]` or `["wanderer"]`
- `scoreboard_config`: borrows the weather key and location from the MLB scoreboard
- `awake`: when the cast is outside
- `lights_out`: when the cottage window goes dark
- `dark`: hours when the panel is blank
- `panel`: the same flags the scoreboard uses

## On the Pi

The Pi needs nothing new installed: the service runs with the scoreboard's
virtualenv, which already has the `rgbmatrix` driver and Pillow.

```bash
rsync -av --exclude .venv --exclude __pycache__ --exclude emulator_config.json --exclude '/*.png' --exclude '*Stages*' --exclude 'SMB3/*Land*' --exclude config.json --exclude '.playlist.json*' ./ pi@raspberrypi.local:spriteboard/ -e "ssh -o HostKeyAlias=raspberrypi.local"
ssh -o HostKeyAlias=raspberrypi.local pi@raspberrypi.local
cp ~/spriteboard/config.example.json ~/spriteboard/config.json      # then edit
sudo cp ~/spriteboard/deploy/spriteboard.service /etc/systemd/system/
sudo systemctl daemon-reload
~/spriteboard/deploy/season.sh offseason      # or: baseball
```

The unit `Conflicts=` with `mlb-led-scoreboard.service`, so the two can never
drive the panel at the same time. `season.sh offseason` comments out the
scoreboard's 16:00/21:30 cron lines (marked `#offseason#`), disables the
scoreboard and enables the sprite board. `season.sh baseball` undoes all of it.

Logs: `journalctl -u spriteboard -f`.
