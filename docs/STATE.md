# State of the sprite board

A snapshot of where things stand: what runs, how it's put together, what's
been checked, and what's still open. BEHAVIOR.md has the full reference for
each feature, and each enemy's own entry in `mario.json` has its notes; this is
the overview.

## What's running

- **Where:** a Raspberry Pi driving a 64×32 panel, as the `spriteboard`
  systemd service out of `~/spriteboard`. Deploying is an rsync of this repo
  (minus the stage maps, `config.json`, `.env` and `.venv`) and a restart, from
  the studio's Settings page or `tools/site_settings.py`; see SETUP.md.
- **What:** the Mario theme, with all three games shuffled together (all of
  them is the default: `config.json`'s `games` picks fewer), in scenes that are
  64×32 windows of the stage maps. The enemies it handles: 12 kinds from SMB1,
  33 from SMB3 and 65 from SMW (`mario.json`'s `enemies`).

## How it's put together

| Part | What it does |
|---|---|
| `main.py` | Reads `config.json`, runs the frame loop on the panel (or the emulator anywhere else). |
| `spriteboard/scene.py` | The base scene: the panel's size and the clock. |
| `spriteboard/mario/` | The Mario theme package (see DEVELOPING.md): `scene.py` (`MarioScene`: scenes, spawning, the minute sync, scene changes), `hero.py` (Mario and Luigi), `responses.py` (what he does about each enemy), `donuts.py` (donut lifts), `enemies/` (a class per behavior: how each comes in, moves, is drawn and stomped, and what the hero does about it), `planners.py` (paths for things that pass by), `games.py` (each game's tuning), `common.py`. |
| `spriteboard/catalog.py` | Every sprite by name, character or enemy (`Catalog()["smw_luigi"]`, `.look(name)`, `.frames(name, variant)`), and the sheets, opened once; the board, the studio's "send" and the Sprites tab all look sprites up through it. |
| `spriteboard/sheets.py` | Loads the characters (`characters.json`) into `Look`s: stand, walk, run, swim, skid, jump, spin, kick, duck, look up, pipe, dust, kick burst. |
| `spriteboard/font.py` | The clock fonts: 3×5, the larger font, and each game's own digits (SMW's HUD, SMB1's and SMB3's fonts). |
| `spriteboard/sprites/mario.json` | The theme: levels (scenes, enemy mixes, exits, pipes...), enemies (sheet frames and settings) and per-game items (1-up, star, bubble). |
| `spriteboard/sprites/scenes.json` + `SMW/scenes.png` | The built scenes (from `tools/build_scenes.py`): each scene's foreground as a grid of tileset tiles (SMW: plus plain-color tiles, tiles of 8x8 pieces, its animated tiles, and its background frames in `SMW/scenes.png`; the few stage tiles on no sheet go in `SMW/scene-tiles.png`). |
| `tools/build_scenes.py` | Cuts the scenes from the stage maps. Run it after any change to `pieces` (the user adds levels in the picker). |
| `studio.py`, `studio/` | The studio (STUDIO.md): its server and the board it runs, the Live tab's tour, each tab's code (`studio/tabs/`) and pages (`studio/web/`). Its Scenes tab is the scene picker (`studio/tabs/scenes.py`; `tools/scene_picker.py` runs it on its own): choosing scenes on a stage map, each scene's water and ice, saved into `mario.json`. |
| `tools/smw.py` | SMW data: the background sheets, the animated tiles, which sprite is which enemy, default enemy mixes, ice levels, Lunar Magic level data. |
| `tools/check_scenes.py`, `tools/check_sync.py`, `tools/golden.py` | The simulations used to check changes (below). |

## How a scene plays

- **Enemies:** one at a time, chosen from the level's weighted mix (a scene can
  leave out a group, `one_of`). Some walk in; some pass by on a path planned up
  front never to touch Mario (Paratroopa hops, Boos, Cheep-Cheeps, bubbles,
  Torpedo Ted, Thwimps...); some do their own thing (Chucks, Magikoopa, Wendy
  and Lemmy, Bowser's fireballs). Nothing new comes in while an enemy that's
  been dealt with is still walking off.
- **Dodging (SMB3's throwers):** Hammer, Boomerang and Fire Bros, Spike, the
  Buster Beetle, the walking Ptooie. He looks ahead at everything in the air
  and ducks, steps aside or hops, whichever keeps him clear of all of it
  (`dodge.py`); nothing's thrown that he has no way out of. Paragoombas hop at
  him and lose their wings to a stomp; a Bomber Paragoomba's Micro-Goombas
  stick to him till he's hopped them off. Para-Beetles fly by; 3-1 and 3-5's
  Blooper sometimes brings its babies. On donut lifts he steps off in time.
- **Mario:** keeps 14 px (`SAFE_GAP`) from anything that would hurt him, and
  takes off for a stomp from as far off as his run in the air brings him down
  on it (`takeoff_gap`). He stomps, spin-jumps (a puff), kicks shells, ducks under things passing over,
  looks up at things well over him, and catches the star (15 s of running into
  enemies in SMW, 12 in SMB1, 7.5 in SMB3, carried on into the next scene). He walks, runs off the panel, swims
  and walks on the seabed under water, wades and jumps out of shallow water,
  strokes up against a waterfall, and slides on ice (a whole floor or
  stretches of it).
- **The sky:** always the level's own, as the game draws it. The weather and
  the day/night cycle (sun, moon, stars, clouds, rain, snow, dimming) and the
  cottage theme are gone.
- **The minute:** the clock only turns over when Mario lands on something.
  From 15 s before the minute nothing new comes, then one enemy is sent in
  timed so the stomp lands right on the minute. That's a walker, a red
  Paratroopa, a pipe Koopaling, a leaping fish, a Bullet Bill, a swimmer, or
  in a ghost house a Boo creeping up behind him, whichever the level has. One
  that's behind schedule, he walks to meet, just till it's on time. If nothing
  could be timed, the clock catches up 6 s late.
- **Leaving:** after `piece_minutes`, and not within 30 s of the minute, Mario
  runs off a side, or leaves by a door or pipe in view (the screen fades to
  black and back). The next scene comes from the playlist (a saved shuffle),
  night levels included.

## Tuned to the game

Behavior follows each game's disassembly (sister repos: `SMWDisX` for SMW,
`smbdis` for SMB1, `captainsouthbird-smb3` and `segaloco-smb3` for SMB3), read
by research subagents and cross-checked. SMB1 and SMB3 override what differs
from SMW in `games.py`; the numbers below are SMW's.

- **Speeds:** horizontal speeds keep the game's ratios under one shared
  slowdown of 7/30 (`slowed()`), so a walker's 30 px/s is 7 here. Mario walks
  17.5 px/s (the game's 75) and runs 31.5 (135), and goes across no faster
  than his run in the air (his swim, 14, under water).
- **Up and down:** the game's speeds × `UP_SLOWDOWN` (0.695) and gravity ×
  `AIR_SLOWDOWN` (0.483, its square): 326 px/s/s, the same for everything except
  where the game has its own (Mario's let-go bounces, flying Cheep-Cheeps,
  Thwimps, water), with the game's fall caps. Heights are the game's, or as high
  as keeps the bottom half of the thing on the panel (`fit_height`). Under water
  enemies go 3/4 speed; on ice a shell-less Koopa slides twice as long.
- **Animation:** the game's rates in its frames (`frames()`), floored at the
  panel's 20 frames a second; BEHAVIOR.md lists where it differs.
- **Shapes:** jumps and bounces are parabolas. Shell-less Koopas slide out,
  sit dazed and hop back in. The blue one catches and kicks back shells. Rex
  takes two stomps; Chucks charge; the swim bob is a quick rise easing off,
  then a sink.
- **Timings:** short ones are close to the game's own seconds: Bowser's
  fireballs (one every 32 frames, burning 128 frames, a 31-frame puff, on the
  room's 32 px tile grid), the 32-frame pipe, 30-frame fades, and animated
  tiles and backgrounds at 7.5 fps (every 8 frames).
- **The background fish:** SMW's layer 3 fish (the "Stars" panel, S82) drift
  left in front of everything in the levels the game gives them, at the level's own
  heights (Soda Lake and Star World 2 frame a row).
- **Where things appear:** Rexes only in Chocolate Island 1, 2, 4 and 5;
  swimmers and the bubbles only where the game has them; open water gets only
  swimmers; ice from the game's own slippery level table. Castles and ghost
  houses get what the game puts there (Bony Beetles, Fishbones, net Koopas,
  the Fishin' Boo), with a Dry Bones kept in each castle to time the minute.
  Net Koopas climb only where the scene shows the fence (the level's
  `"nets"`): Iggy's Castle 1's full fence and its left-hand chunk, and the
  edge of Ludwig's Castle 3's fence across the top.
- **Left different on purpose,** for the panel's sake: each enemy's are in its
  settings (`SETTINGS` in its class, `settings.py`: the game's value and why)
  and its `DIFFERS` notes, with an entry's own reasons under `"_why"` in
  `mario.json`; the studio's Sprites tab shows them per entry. What isn't one
  enemy's (the hero's moves, the panel's frame rate) BEHAVIOR.md lists.

## How changes are checked

Every change to movement is run through:

- **`tools/check_scenes.py`** (`--game SMB1` or `SMB3` for those): every enemy
  in every scene, several times each, nothing flagged (Bowser's fireballs count as on screen by their flames,
  `in_view`, not by their source at the room's edge).
- **`tools/check_sync.py`** (`--game` too): an hour and a half, twice over.
  The last runs: every minute (90 of 90, both times, in all three games)
  landed by a stomp; SMW and SMB1 within 0.10–0.15 s of the minute, and SMB3's
  airships and tanks 0.1 s (a Goomba or Koopa is sent, not a Bullet Bill).
- **`tools/golden.py`:** for changes meant to look the same: a fingerprint of
  every frame over 2,622 seeded runs, recorded before and compared after. Every
  refactor (the package, the enemy classes, the per-game tuning) was checked
  with it, step by step: every frame the same.
- **Filmstrips:** rendered frames of the thing that changed, looked at by eye
  before deploying.

The panel itself hasn't been watched for most of the recent changes. That's
the user's check.

## Still open

Most important first. What's done is in BEHAVIOR.md and the enemies' notes.

### Enemies not drawn yet

- **SMW castles** (from the Lunar Magic table, most common first): Ball 'n' Chains,
  the wooden spike pillars, falling spikes, the free Grinder, Bouncin' Chucks,
  Hotheads.
- **SMW ghost houses:** floating spike balls, Big Boos, Boo Blocks.
- **SMB3:** the Blooper that shoots its babies out (7-4's water, 6-9's
  underground) and the Heavy Bro (4-3, the Hand Trap).

### Things the board can do that no scene uses

- **Pipes and red doors to leave by:** the exit works (tested on a Koopaling
  pipe), but no scene has a pipe with its mouth at the floor, or a red door.
  Mark one on its map in the studio's Sheets tab.
- **Enemies with no scene to be in:** Para-Goombas in SMW's Donut Plains 4, both
  parachuters in Chocolate Island 5's main part, and SMB3's Cheep-Cheeps in 2-4,
  3-4 and 5-2.
- **The Arches background** (SMW's A17) and its torches: Ludwig's boss room, and
  nowhere else. The game draws it there with sprites (SMWDisX `ProcM7BossObjBG`;
  Morton's and Roy's room has wooden boards instead). The torches hang 48 px over
  the floor, so a 32 px panel in the true place shows only a few bricks. The
  room's map is painted on solid black, which would have to be see-through.

### Bigger displays, later

A bigger display shows more blocks of the level to the right and above, up to 8×8, and
the hops, bounces and fliers use the height (BEHAVIOR.md). Next, roughly in order:

- **Walls and pipes on a wide scene:** he and the enemies walk through what stands
  on the floor right of the scene's own 64 px. They should stop at it, or come from
  elsewhere.
- **Timing on a wide scene:** enemies have further to come, so the stomps on the
  minute need their lead worked out again and checked.
- **Solid things:** ?-blocks and the like with a hard underside, sides and top, so
  he can bump one, stand on one, or be stopped by one. The ceilings that show in
  some scenes (SMB3's Bowser's Castle) aren't part of this: those scenes were
  picked for a 32 px panel, and he jumps in front of them.
- **Uneven floors:** a block or a step to hop up on and, less often, a slope.
- **Below the floor:** some of a tall display's rows could show what's under him
  (water, a pit, the ground's own tiles). Most of what's interesting is above it.
- **Power-ups:** mushrooms, flowers and feathers, with him growing and shrinking.
  That would let him stomp the flashing-caped Super Koopa and take its feather.

### Ideas

- **Mario on the fence:** a scene that's fence from top to bottom, with Mario
  climbing it himself and dealing with the net Koopas there (in the game he
  punches them through the fence from the other side).

### Limits we live with

- **SMB3's fortress enemies** have black outlines, not the game's dark red and
  brown, which would hardly show on the panel.
- **Tall enemies:** Mario goes briefly off the top of the panel landing on a
  Koopa, Rex or Dry Bones, and a green Paratroopa is mostly out of view as it
  bounces over him: the panel's 25 rows above the ground can't fit more. A
  Ptooie's ball is mostly above the panel too.
- **Cheep-Cheeps** bob 1 px each way, not the game's 4 (more would take them off
  the top). SMB3's green one turns back 48 px either side of where it started;
  here it swims straight across, as the panel's too narrow for that.
- **Berries** play 1-2-3-2-1: the game has four graphics, the rip three.
- **SMB3's ice:** the game's two grades (snow tops a little slippery, ice blocks
  very) are one here.
- **A Koopa waking up in its shell** never shows: he always kicks it first.
