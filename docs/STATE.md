# State of the sprite board

A snapshot of where things stand: what runs, how it's put together, what's
been checked, and what's still open. The README has the full reference for
each feature; this is the overview.

## What's running

- **Where:** `raspberrypi` (raspberrypi.local), the Pi behind the MLB scoreboard's
  64×32 panel, as the `spriteboard` systemd service out of `~/spriteboard`.
  Deploying is an rsync of this repo (minus the stage maps, `config.json` and
  `.venv`) and a restart; see "On the Pi" in the README.
- **What:** the Mario theme, with all three games shuffled together (the Pi's
  `config.json` has `"games": ["SMB1", "SMB3", "SMW"]`): 147 scenes in all,
  23 from SMB1 and 36 from SMB3 alongside SMW's.
- **The SMW content:** 74 levels, 88 scenes (64×32 windows of the stage maps,
  each over the game's own background), and 36 SMW enemy kinds.

## How it's put together

| Part | What it does |
|---|---|
| `main.py` | Reads `config.json`, picks the theme, runs the frame loop on the panel (or the emulator on the Mac). |
| `spriteboard/scene.py` | The base scene: sky, sun/moon, stars, clouds, weather, the clock and its fonts. |
| `spriteboard/mario/` | The Mario theme package (see docs/DEVELOPING.md): `scene.py` (`MarioScene`: scenes, spawning, the minute sync, scene changes), `hero.py` (Mario and Luigi), `enemies/` (a class per behaviour: how each comes in, moves, is drawn and stomped, and what the hero does about it), `planners.py` (paths for things that pass by), `games.py` (each game's tuning), `common.py`. |
| `spriteboard/catalog.py` | Every sprite by name, character or enemy (`Catalog()["smw_luigi"]`, `.look(name)`, `.frames(name, variant)`), and the sheets, opened once; the board, the studio's "send" and the Sprites tab all look sprites up through it. |
| `spriteboard/sheets.py` | Loads the characters (`characters.json`) into `Look`s: stand, walk, run, swim, skid, jump, spin, kick, duck, look up, pipe, dust, kick burst. |
| `spriteboard/font.py` | The clock fonts: 3×5, the larger font, and each game's own digits (SMW's HUD, SMB1's and SMB3's fonts). |
| `spriteboard/sprites/mario.json` | The theme: levels (scenes, enemy mixes, exits, pipes...), enemies (sheet frames and settings) and per-game items (1-up, star, bubble). |
| `spriteboard/sprites/scenes.json` + `SMW/scenes.png` | The built scenes (from `tools/build_scenes.py`): each scene's foreground (with its animated tiles as 8 steps) and background frames. |
| `tools/build_scenes.py` | Cuts the scenes from the stage maps. Run it after any change to `pieces` (the user adds levels in the picker). |
| `tools/scene_picker.py` | The scene picker: a local web page for choosing scenes on a stage map, its background and sky, and saving them into `mario.json`. |
| `tools/smw.py` | SMW data: the background sheets, the animated tiles, which sprite is which enemy, default enemy mixes, ice levels, Lunar Magic level data. |
| `tools/check_scenes.py`, `tools/check_sync.py`, `tools/golden.py` | The simulations used to check changes (below). |

## How a scene plays

- **Enemies:** one at a time, chosen from the level's weighted mix (a scene can
  leave out a group, `one_of`). Some walk in; some pass by on a path planned up
  front never to touch Mario (Paratroopa hops, Boos, Cheep-Cheeps, bubbles,
  Torpedo Ted, Thwimps...); some do their own thing (Chucks, Magikoopa, Wendy
  and Lemmy, Bowser's fireballs). Nothing new comes in while an enemy that's
  been dealt with is still walking off.
- **Mario:** keeps 14 px (`SAFE_GAP`) from anything that would hurt him, and
  takes off for a stomp from as far off as his run in the air brings him down
  on it (`takeoff_gap`). He stomps, spin-jumps (a puff), kicks shells, ducks under things passing over,
  looks up at things well over him, and catches the star (15 s of running into
  enemies in SMW, 12 in SMB1, 7.5 in SMB3, carried on into the next scene). He walks, runs off the panel, swims
  and walks on the seabed under water, and slides on ice.
- **The minute:** the clock only turns over when Mario lands on something.
  From 15 s before the minute nothing new comes, then one enemy is sent in
  timed so the stomp lands right on the minute. That's a walker, a red
  Paratroopa, a pipe Koopaling, a leaping fish, a Bullet Bill, a swimmer, or
  in a ghost house a Boo creeping up behind him, whichever the level has. One
  that's behind schedule, he walks to meet, just till it's on time. If nothing
  could be timed, the clock catches up 6 s late.
- **Leaving:** after `piece_minutes`, and not within 30 s of the minute, Mario
  runs off a side, or leaves by a door or pipe in view (the screen fades to
  black and back). The next scene comes from the playlist (a saved shuffle).

## Tuned to the game

Behaviour follows each game's disassembly (sister repos: `SMWDisX` for SMW,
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
  panel's 20 frames a second; the README lists where it differs.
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
  enemy's (the hero's moves, the panel's frame rate) the README lists.

## How changes are checked

Every change to movement is run through:

- **`tools/check_scenes.py`** (`--game SMB1` or `SMB3` for those): every enemy
  in every scene, three times each. The last runs: SMW 1,093, SMB1 255, SMB3
  228, nothing flagged (Bowser's fireballs count as on screen by their flames,
  `in_view`, not by their source at the room's edge).
- **`tools/check_sync.py`** (`--game` too): an hour and a half evening and
  morning. The last runs: every minute (90 of 90, both times, in all three
  games) landed by a stomp; SMW within 0.10–0.30 s of the minute (the 0.30
  one a daytime Wendy's Castle 3), SMB1 within 0.10–0.20 s, SMB3 within 0.6 s (its airship's Bullet Bills aim 0.3 s late on purpose).
- **`tools/golden.py`:** for changes meant to look the same: a fingerprint of
  every frame over 621 seeded runs, recorded before and compared after. Every
  refactor (the package, the enemy classes, the per-game tuning) was checked
  with it, step by step: every frame the same.
- **Filmstrips:** rendered frames of the thing that changed, looked at by eye
  before deploying.

The panel itself hasn't been watched for most of the recent changes. That's
the user's check.

## Still open

- **More castle and ghost house enemies:** what the game puts there that we
  don't draw yet (from the Lunar Magic table, most common first). Castles:
  Ball 'n' Chains, Thwomps, the wooden spike pillars, Sparky, falling spikes,
  the free Grinder, Bouncin' Chucks, Ninjis, Hotheads. Ghost houses: Eeries
  (straight and wavy), floating spike balls, Big Boos, Boo Blocks. Para-Goombas
  are also in Donut Plains 4, and both parachuters in Chocolate Island 5's main
  part, neither of which has a scene yet.
- **Mario on the fence (an idea):** a scene that's fence from top to bottom,
  with Mario climbing it himself and dealing with the net Koopas there
  (in the game he punches them through the fence from the other side).
- **A stunned Bob-omb blinks** in the game (the sheet has the frames); ours
  doesn't yet.
- **SMB1 and SMB3 tuning:** filled in from smbdis and the SMB3 disassemblies
  (captainsouthbird, segaloco): Mario's speeds, jump gravities, stomp bounce and
  step rates, the star, enemy gravity, shells, squish times, swimmers, Boos and
  the Rocky Wrench. Not yet: SMB3's skid dust, the Blooper's pushes, swimming
  Cheep-Cheeps' wobble, a Koopa waking up in its shell (he always kicks it
  first, so it never shows), and SMB3's airship minute (up to 0.6 s late).
- **Pipes to leave by:** the exit works (tested on a Koopaling pipe), but no
  scene has a pipe with its mouth at the floor. Add `"exits"` to a level that
  has one.
- **Red doors:** none in the current scenes. A door is a door either way: he
  looks up at it (the player presses up), then the fade.
- **Candles:** the castle-pillar backgrounds (A11 to A15) have the game's own
  candles: a white candle in a sconce with a ring of glow over it, the ring the
  game's animated "candle glow" (1-2-3-2). Only Ludwig's Castle (1/3) frames
  one. The Arches background with
  its torches (A17, `tools/smw_arches.py`) isn't used by any scene.
- **Berries:** they play 1-2-3-2-1 as the sheet says. (The game steps four
  berry graphics, 1-2-3-4, but the rip has three.)
- **Tall enemies:** Mario goes briefly off the top of the panel landing on a
  Koopa, Rex or Dry Bones, and a green Paratroopa is mostly out of view as it
  bounces over him; the panel's 25 rows above the ground can't fit more.
- **The scene picker** doesn't edit `exits`, `slippery` (it sets that from the
  game's table) or `pipes`. Those are hand-edited in `mario.json`.
