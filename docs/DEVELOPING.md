# Working on the Mario theme

How the code is laid out, how to add things, and how to check a change. The
README is the reference for what each feature does; docs/STATE.md is where things
stand.

## Layout

The theme is the `spriteboard/mario/` package:

| File | What's in it |
|---|---|
| `scene.py` | `MarioScene`: loads the theme and the built scenes, picks the next enemy from the level's mix, the minute sync, leaving and the next scene, drawing a frame. |
| `hero.py` | `Hero`: his moves (walking, running, jumps and bounces, swimming, ice, ducking, looking up, pipes and doors), and his ways of dealing with an enemy (`_go_for`, `_kick_shell`, `_time_jump`, `_watch_pass`...). |
| `enemies/` | One class per kind of behaviour. `base.py` has what every enemy shares; `walkers.py` (plain walkers, Dry Bones, Monty Moles), `shells.py` (walkers a stomp changes: shells, Koopas out of their shells, Galoombas on their backs, Rexes squashed; picked from the theme entry by `enemy_class`), `passers.py` (a class per kind of thing passing by on a planned path: swimmers, Thwimps, Boos...), `fliers.py` (Bullet Bills, the Grinder, Super Koopas, Swoopers, the red Paratroopa), `throwers.py` (Magikoopa, Chucks), `risers.py` (Rocky Wrench, Wendy and Lemmy), `bowser.py`, `items.py` (the 1-up and the star). |
| `planners.py` | Paths for things that pass by, planned up front never to touch him. |
| `games.py` | Each game's tuning: speeds, jumps, gravity, swimming, ice, the star. |
| `common.py` | `SAFE_GAP`, `CLEAR`, and the geometry helpers (jump arcs, gaps, what touches what). |

The theme's data is `spriteboard/sprites/mario.json`: the levels (scenes, enemy
mixes, exits, pipes...), the enemies (sheet frames and settings, and each one's
`"behaviour"`), and per-game items.

## How a frame goes

`MarioScene.render` draws the sky and the scene, then `_update_cast`:

1. Times the minute. From `SYNC_QUIET` s before it, nothing new comes. Then the
   scene picks a kind (`_sync_kind`: the one whose class would most like to be
   timed, by `sync_rank`), and that class's `arrive_on_time` sends it in so the
   stomp lands on the minute.
2. Otherwise, every so often, picks a kind from the mix and asks its class to
   bring one in (`arrive`). A class can say "not yet": `scene.hold(kind)` (once
   he stands still), `scene.step_aside(kind, spot)` (he makes room first) or
   `scene.try_later()`.
3. Updates the enemy (`Enemy.update`, which calls its class's `act`).
4. Updates the hero. On the ground, he asks the enemy what to do about it
   (`enemy.response(hero)`, the name of one of his ways of dealing with things)
   and does it. With nothing to do, he wanders, waits for the minute, or heads
   off.
5. Handles what he did. A stomp goes to the enemy's `stomped_by(hero)`, which
   does what the stomp does to it and where he bounces, and says when the clock
   comes out of it. A kick goes to `kicked_by(hero)`. Then the clock pops.

## Adding an enemy

**One that behaves like an existing one:** add its entry to `"enemies"` in
`mario.json`: its sheet, `size`, `frames`, `"behaviour"` and settings. Then add
it to a level's `"enemies"` mix. Plain walkers need nothing else. A shell
(`"shell"` frames) is kicked, a Koopa with `"naked_walk"` frames slides out of
its shell, and `"stomped": "flip"`, `"shrink"` or `"fall"`, `"spiky"` and
`"speed"` do what the README says.

**One that does something new:**

1. Subclass `Enemy` (or the class nearest it) in the `enemies/` module that fits.
2. Give it `BEHAVIOURS = ("its_name",)` and add it to `CLASSES` in
   `enemies/__init__.py`.
3. Override only what's different:
   - `start()`: its first state.
   - `act(dt)`: what it does each frame.
   - `frame`: which frame shows.
   - `stomp()`, `stomped_by(hero)` (the stomp, and where he bounces), `gone`.
   - Drawing hooks: `_draw_behind`, `_draw_front`, `_body_frame`, `_flipped`, `_shown`.
   - `arrive(...)`: how it comes in. The default is on from a side.
   - `response(hero)`: what he does about it. The base maps its state, and its
     `WATCHED` states have him stand and watch.
   - To time it to the minute: `sync_rank` and `arrive_on_time`.
4. Its own numbers go at the top of its module, with the game's value in the
   comment (SMW's from SMWDisX).

**What the hero asks an enemy** (rather than reading its state): `response`,
`spin_jump`, `star_prey`, `steer_onto`, `rebound_on`, `heap`, `done`,
`pops_low`, `falling`, and the class flags `ON_FOOT` and `LONG`. Override these
in the new class rather than teaching the hero or the scene about it.

## Adding a level or scene

Use the scene picker (`tools/scene_picker.py`), then `tools/build_scenes.py`;
see the README. `exits`, `slippery` and `pipes` are edited in `mario.json` by
hand.

## Tuning a game

`games.py`'s `Tuning` is Super Mario World's (SMWDisX); `class SMB1(Tuning)`
(smbdis) and `class SMB3(Tuning)` (captainsouthbird-smb3, segaloco-smb3)
override what differs. A game's dynamics go there: its numbers, its gravities
(SMB1 gives Mario's jump, falling enemies and hoppers each their own:
`JUMP_GRAVITY`, `GRAVITY`, `HOP_GRAVITY`, `LET_GO`), and its `MOVES`. Classes stay
one per behaviour, shared by the games; a game gets a class of its own only when
a kind behaves differently there, not just at other numbers (none needs one yet).
SMB1 keeps up-and-down speeds in whole px a frame and gravity in 1/256: `pull`,
`rising` and `game_rise` take the units. Everything reaches its game's tuning as `.tune` (the hero,
each enemy, the scene), so an SMB1 Goomba walks at SMB1's `ENEMY_SPEED` while an
SMW Galoomba walks at SMW's. Give speeds across as the game's, through
`slowed()` (common.py: one shared slowdown of 7/30), so everything keeps the
game's proportions and the games feel alike on the panel. Give gravity as the
game's, through `pull()` (in 1/16 px a frame per frame, as the disassembly has
it), which slows it by `AIR_SLOWDOWN` (the square root of the slowdown). Give a
height rather than a launch speed, and work the speed and the time from it
(`launch`, `air_time`, `jump_time`). Heights are the game's (`game_rise` gives a
launch's height in the game), passed through `fit_height` so they stay on the
panel. Speeds up or down that aren't from gravity go through `rising()`.
Animation rates are in the game's frames, through `frames()`. Which moves Mario
has is the game's `MOVES` (the hero checks `can(move)`). Where anything has to
differ from the game's for the panel, say so next to it, with the game's value,
and add it to the README's list of differences.

## Checking a change

- **`tools/golden.py`:** a fingerprint of everything the theme draws, over 607
  seeded runs: every enemy in every scene, 15 minutes of free play per game, and
  every level over a minute change.
  - For a change that should look the same (moving code around), run
    `golden.py record` before it and `golden.py compare` after. Any run that
    draws differently is listed.
  - To find where a run first differs, run `golden.py trace "<run>" out.txt` on
    both versions and diff the two files.
  - The fingerprint file is `.golden.json`, not kept in git.
- **`tools/check_scenes.py`:** sends every enemy in every SMW scene a few times
  and flags anything odd: it touches him, he gets stuck, it never shows.
- **`tools/check_sync.py`:** an hour and a half by night and by day. It counts
  the minutes landed by a stomp, and how long after the minute.
- **Filmstrips:** render frames of what changed and look at them before
  deploying. The panel itself is the last check.

Run `check_scenes` and `check_sync` after any change to how something moves.
