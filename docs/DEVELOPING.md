# Working on the Mario theme

How the code is laid out, how to add things, and how to check a change.
[BEHAVIOR.md](BEHAVIOR.md) is the reference for what each thing does; [STATE.md](STATE.md) is where
things stand.

## The repo

| Path | What |
|---|---|
| `main.py` | Entry point: panel or emulator, clock, main loop |
| `demo.py` | Test program: every scene numbered, every enemy's defeat |
| `studio.py`, `studio/` | The studio: a local web app to watch and steer the board (Live), pick scenes (Scenes), place frames (Sprites), say which file is which sheet (Sheets), arrange each game and browse its images (Games), tune each game (Moves), and set up, deploy and restart the board (Settings, the gear) |
| `studio/server.py` | What the studio answers to each tab, by address (`studio.py` starts it) |
| `studio/board.py` | The board the studio runs: the scene, its clock, and the Live tab's controls |
| `studio/listing.py` | What the tabs list from the scene: its scenes in order, where each enemy comes in, the 1-ups |
| `studio/settings_page.py` | Who may change anything in the studio (every change is asked), and the Settings page: saving, deploying and restarting (with `tools/site_settings.py`) |
| `studio/impact.py` | Runs `tools/impact.py` for the Moves and Sprites tabs |
| `studio/tour.py` | The Live tab's tour: each scene or enemy in turn, audited |
| `studio/web/` | The studio's pages, scripts and styles: all a browser is given (`requests.js` puts the studio's header and token on every change a page sends) |
| `studio/tabs/files.py` | Saving into the JSON files as text, one value in its place (`set_path`; `set_member` for one key of a `mario.json` level), the rest of the file as it was |
| `studio/tabs/scenes.py` | The studio's Scenes tab, the scene picker: choosing scenes by dragging boxes over a map (`tools/scene_picker.py` runs it on its own); it draws a level's marks read only |
| `studio/tabs/sprites.py` | The studio's Sprites tab: reads and writes where frames are on the sheets, and replays an enemy |
| `studio/tabs/sheets.py` | The studio's Sheets tab: which file is which sheet |
| `studio/tabs/areas.py` | The studio's Sheets tab, the places on a map: saves a stage's areas into `games.json` or `games.example.json` as text (leaving the rest of the file alone), and an SMW map's own background, sky and nudge into the image's entry in the same files; and a map's marks (doors, pipes, nets, the Grinder's line) into its level in `mario.json`, as text |
| `studio/tabs/games.py` | The studio's Games tab: a game's details, worlds, levels and groups saved into `games.json` or `games.example.json` as text, the image browser's data, and giving an image a place |
| `studio/tabs/moves.py` | The studio's Moves tab: each game's tuning, yours and the repo's over the code's |
| `spriteboard/sprites.py` | `Sprite`: an image, drawn as it is or mirrored |
| `spriteboard/catalog.py` | Every sprite by name (`smb1_mario`, `smw_koopa_red`): one lookup for the characters and the enemies, and their frames cut from the sheets |
| `spriteboard/sheets.py` | Finds a sheet by its ID (through `sheets.example.json` and `sheets.json`) and cuts characters out of it |
| `spriteboard/sprites/` | `mario.json`, `scenes.json` and `characters.json` (where everything is on the sheets) |
| `sheets.example.json` | Which file each sheet ID is, as named here; your own `sheets.json` goes over it |
| `games.example.json` | Each game's name, images folder and page, its levels by world and its groups of look-alike levels, with their enemy pools; your own `games.json` goes over it |
| `spriteboard/mario/levels.py` | Reads the level catalog (`games.example.json`, then `games.json`) and its areas, and says what a scene is like (its group and facts) |
| `spriteboard/sprites/SMB1/`, `SMB3/`, `SMW/` | Each game's sheets (not in the repo), laid out alike: a folder per kind (`Playable Characters/`, `Enemies & Bosses/`, `Miscellaneous/`, `Tilesets/`, `Overworld/`, `Backgrounds/`, and SMW's `NPCs/`), and `Stages/` with a folder per world (`World 1/`, `World 1 - Grass Land/`, `Yoshi's Island/`) holding the level maps, named `... - <world> Stages - <level>.png` (only needed where you cut scenes). What's at a game's top is built by `tools/build_scenes.py`: `SMW/scenes.png`, `SMB3/scene-tiles.png` (and `SMW/scene-tiles.png`, if a stage tile is on no sheet) |
| `spriteboard/scene.py` | The base scene: the panel's size and the clock |
| `spriteboard/mario/` | The Mario theme: the scene, the hero, the enemies (a class per behavior), the planners, each game's tuning (see below) |
| `spriteboard/font.py` | Clock digits: our own 3×5 (small) and 5×7 (large); the games' own, once cut from their font sheets |
| `tools/build_scenes.py` | Rebuilds `scenes.json` (scenes as tileset tiles) from the level maps |
| `tools/sheets.py` | What sheets are here and what each adds; opens the games' pages |
| `tools/impact.py` | What a change would do (a game's value, an enemy's entry): every run it reaches, before and after, on all cores |
| `tools/smw.py` | SMW's backgrounds, stage list and default pairings, shared by the build and the picker |
| `tools/lunar_magic.py` | Reads a Lunar Magic level export into `tools/smw_levels.json` (each stage's level number, background, sky and enemies) |
| `tools/site_settings.py` | The studio's Settings page: `config.json` and `.env`, deploying to the Pi and restarting the service (also a command line) |
| `config.example.json`, `.env.example` | The board's settings and where it runs, with every key; copy to `config.json` and `.env` |
| `deploy/spriteboard.service` | systemd unit for the Pi |

## The Mario theme

The theme is the `spriteboard/mario/` package:

| File | What's in it |
|---|---|
| `stage.py` | `Level` and `Stage`: a level, and one 64×32 scene of a level, with its pictures, its water, ice, pipes and donut lifts, and who comes in. It doesn't change as the board runs. |
| `theme.py` | `Theme`: everything loaded once, from mario.json, the built scenes and the sheets: the levels, the enemies (`EnemyKind`), each game's cast, 1-up, star, splash and digits. |
| `tiles.py` | Draws a built scene from its tiles: its animated steps, backdrop, drifting layers and donut lifts. |
| `playlist.py` | `Playlist`: which scene comes next, a shuffled run saved from one start to the next (or the levels in order). |
| `director.py` | `Director`: who comes in and when. It picks the next enemy from the scene's mix, the 1-up and the star, and what's sent in to be stomped on the minute. |
| `scene.py` | `MarioScene`: the board as it runs. The hero and what's on with him, the clock, leaving for the next scene, drawing a frame. |
| `hero.py` | `Hero`: his moves (walking, running, jumps and bounces, swimming, ice, pipes and doors), and how he sets off on a jump (`jump_onto`, `jump_over`, `hop_to`). |
| `responses.py` | `Responses`: what he does about an enemy, a method for each way (`go_for`, `kick_shell`, `time_jump`, `watch_pass`, `dodge`, `shake_off`...), and when he ducks or looks up. |
| `riding.py` | `Ride`: on a Para-Beetle's back, from landing on it to hopping off. |
| `bass_jump.py` | `BassJump`: his jump onto a Boss Bass's head as it leaps at him. |
| `jumps.py` | `Jump`, `WadingJump`, `WaterfallJump`: how high he is, and when, in each kind of jump. |
| `donuts.py` | `DonutLifts`: SMB3's donut lifts under him. How long he's been on each `Lift`, its fall and its coming back, and how he steps off, hops or jumps across in time. |
| `pose.py` | How he's drawn: which of his frames shows (`frame_of`), where (`body`), and the dust, star colors and kick burst with it. |
| `enemies/` | One class per kind of behavior. `base.py` has what every enemy shares; `walkers.py` (plain walkers, Dry Bones, Monty Moles), `shells.py` (walkers a stomp changes: shells, Koopas out of their shells, Galoombas on their backs, Rexes squashed; picked from the theme entry by `enemy_class`), `passers.py` (a class per kind of thing passing by on a planned path: swimmers, Thwimps, Boos...), `fliers.py` (Bullet Bills, the Grinder, Super Koopas, Swoopers, the red Paratroopa), `throwers.py` (Magikoopa, Chucks), `bros.py` (SMB3's throwers the hero dodges: the Hammer, Boomerang and Fire Bros, Spike, the Buster Beetle, the walking Ptooie), `goombas.py` (the Paragoomba, the Bomber Paragoomba and its Micro-Goombas), `risers.py` (Rocky Wrench, Wendy and Lemmy), `bass.py` (SMB3's Boss Bass, leaping up out of the water below the panel), `bowser.py`, `items.py` (the 1-up and the star). |
| `planners.py` | Paths for things that pass by, planned up front never to touch him. |
| `touch.py` | Whether an enemy touches him by what's drawn: any pixel of its body over any of him, short of a stomp, the star or a state its class calls harmless (`Enemy.HARMLESS`, `touch_ok`). `check_scenes` and the studio's replay both use it. |
| `dodge.py` | Things thrown at him, on paths worked out frame by frame from the game (`Missile`, `simulate`, `to_panel`), and his ways out of their way (stand, duck, step either way, hop), each tried against all of them (`choose`; a thrower asks `dodgeable` before it throws). An enemy that wants him to dodge answers `response` with `"dodge"` and gives `threats()` and `keep_away`. |
| `games.py` | Each game's tuning (`Tuning` is SMW's; `SMB1` and `SMB3` override it): speeds, gravities, jumps and bounces, swimming, ice, the star, animation rates, the values kinds share across games, and which moves Mario has (`MOVES`). |
| `common.py` | How the game's numbers become the panel's (`slowed`, `rising`, `pull`, `frames`, `game_rise`, `fit_height`, `launch`, `air_time`), the hero's geometry (`HERO_W`, `STAND_MIN`/`STAND_MAX`, `KICK_REACH`), `SAFE_GAP`, `CLEAR`, and the geometry helpers (jump arcs, gaps, what touches what). |

The theme's data is `spriteboard/sprites/mario.json`: the levels (scenes, enemy
mixes, exits, pipes...), the enemies (sheet frames and settings, and each one's
`"behavior"`), and per-game items.

## How a frame goes

`MarioScene.render(now, dt)` fills the frame with the level's own sky, draws
the background and the scene, then `_update_cast`, a step at a time:

1. Reads the time (`_read_time`) and tells the hero what he's to know of it
   (`_tell_hero`).
2. With nothing on, brings an enemy in (`_bring_one_in`). From `SYNC_QUIET` s
   before the minute, only the one timed to it comes: the `Director` picks a kind (`_kind_to_time`: the one whose class would most like to be
   timed, by `sync_rank`), and that class's `arrive_on_time` sends it in so the
   stomp lands on the minute.
   Otherwise, every so often, picks a kind from the mix and asks its class to
   bring one in (`arrive`). A class can say "not yet": `scene.director.hold(kind)`
   (once he stands still), `.step_aside(kind, spot)` (he makes room first) or
   `.try_later()`.
3. Updates the enemy (`_update_enemy`: `Enemy.update`, which calls its class's `act`).
   If it's timed to the minute, `Responses.time_stomp` says when he takes off for it.
4. Updates the hero (`_update_hero`). On the ground, he asks the enemy what to do about it
   (`enemy.response(hero)`, the name of one of his ways of dealing with things)
   and does it. With nothing to do, he wanders, waits for the minute, or heads
   off.
5. Handles what he did (`_act_on`). A stomp goes to the enemy's `stomped_by(hero)`, which
   does what the stomp does to it and where he bounces, and says when the clock
   comes out of it. A kick goes to `kicked_by(hero)`. Then the clock pops.
6. Once he's off the panel, or in at a door or pipe, moves on to the next scene
   (`_move_on`).

## Adding an enemy

**One that behaves like an existing one:** add its entry to `"enemies"` in
`mario.json`: its sheet, `size`, `frames`, `"behavior"` and settings. Then add
it to a level's `"enemies"` mix. Plain walkers need nothing else, and the
factory (`enemy_class` in `enemies/__init__.py`) picks a walker's class from
its entry:

- `"naked_walk"` frames: a Koopa that slides out of its shell (`Koopa`).
- `"stomped": "shrink"`: squashed small, then flattened (`Rex`).
- `"stomped": "flip"`: flipped on its back, kicked away (`Galoomba`; with
  `"explodes"`, a Bob-omb).
- `"shell"` frames: a shell to kick (`Shelled`).
- Otherwise squashed flat (`Walker`). `"stomped": "fall"` drops it instead,
  and `"spiky"` can't be stomped.

Its settings (`"speed"`, `"anim"`, `"bob"`, `"daze"`, a Swooper's `"swoop_time"`,
a Bob-omb's `"fuse"`...) are whatever its class declares in `SETTINGS`
(`spriteboard/mario/settings.py`): each with a default, a unit, what it means
and the game's value. The entry sets only what differs from the default, and
says why under `"_why"` where its value isn't the game's for it. The studio's
Sprites tab lists them all. A new number an enemy goes by is a new `Setting` in
its class (read with `self.setting("key")`, or `cls.setting_in(frames, tune,
"key")` before it's made), not a module constant: that's how the studio shows it
and how an entry can change it. What it is rather than how much (`"stomped"`, `"spiky"`, `"explodes"`,
`"spin"`, `"wingless"`, `"side_on"`...) is declared the same way, in `FLAGS`,
with a unit saying what control the studio gives it: "flag" (yes or no),
"choice" (one of its options), "enemy" (another of its game's), "groups" (some
of its own frame groups). The groups of frames it draws are declared in
`FRAMES` (`Frames`: what each is for, and whether it's needed), so the studio
can say what each group does and flag one nothing draws. `"shot"` is still a
plain key (the form's "Other keys"); `"recolor"` is the Colors tab's.

The Sprites tab's Behavior replays the enemy being edited against Mario
(`studio/tabs/sprites.py`'s `replay`: the real class, in a scene of its own game), every
time a setting changes, unsaved, and draws its path in a color per state (the
class's own `state` names: "hang", "swoop"...). Hovering a setting picks out
the states it shapes: those its `Setting` lists in `states`, else those its
key names (`swoop_time`: "swoop"). Any frame where it touches him
(`touch.py`) is marked red, on the panel and on the timeline.

Under the replay is its log: what Mario decides and why, with the numbers that
decide it, and each change of the enemy's state. Mario says it himself:
`Hero.note(text, *refs)` at a decision (a take-off, a kick, a stomp's outcome in
`MarioScene._note_stomp`), with refs to what's behind it (`("tune", NAME)` for
his game's values, `("setting", key)` for the enemy's own). Notes are kept
only while `Hero.notes` is a list, as the replay sets it, so the board never
pays for them; they must never change what he does (the golden runs check).
A new way of dealing with things (`Responses.<way>`) reads in the log as its entry
in `WAYS`, else as its docstring's first sentence.

**One that does something new:**

1. Subclass `Enemy` (or the class nearest it) in the `enemies/` module that fits.
2. Give it `BEHAVIORS = ("its_name",)`, add it to `CLASSES` in
   `enemies/__init__.py`, and give its theme entry that `"behavior"` (the red
   Paratroopa is `"hover"`, for example).
3. Override only what's different:
   - `start()`: its first state.
   - `act(dt)`: what it does each frame.
   - `frame`: which frame shows.
   - `_stomped()`: what a stomp does to it (the base squashes it flat), and
     `_bounce_off(hero)`: where he comes down after. Override `stomp()` or
     `stomped_by(hero)` only for something the whole stomp works differently
     for (a red Paratroopa losing its wings).
   - `kick(direction)`: kicked (a shell slides; `throw` sends it up and away).
   - `gone`: when the scene can let it go.
   - Drawing hooks: `_draw_behind`, `_draw_front`, `_body_frame`, `_flipped`, `_shown`.
   - `arrive(...)`: how it comes in. The default is on from a side.
   - `response(hero)`: what he does about it, the name of one of his ways of
     dealing with things (`Responses.<name>`). The base maps its state, and its
     `WATCHED` states have him stand and watch. A name with no such method
     fails at once, not quietly.
   - To time it to the minute: `sync_rank` (lower is sent first) and
     `arrive_on_time`.
4. Its own numbers go at the top of its module, with the game's value in the
   comment. A number more than one game's kinds use goes in `games.py`
   instead, so each game can give its own.

**What the hero asks an enemy** (rather than reading its state): `response`,
`spin_jump`, `star_prey`, `steer_onto`, `rebound_on`, `heap`, `done`,
`pops_low`, `falling`, and the class flags `ON_FOOT` and `LONG`. Override these
in the new class rather than teaching the hero or the scene about it.

## Adding a level or scene

Use the scene picker (`tools/scene_picker.py`), then `tools/build_scenes.py` (it builds each
scene with the map to its right and over it, for a bigger panel);
see [STUDIO.md](STUDIO.md). The picker sets each scene's water (under water, wading with
its `"surface"` row, a `"waterfall"`), `"ice"` (all the floor, or stretches
of the panel) and SMB3's `"outlines": "teal"` (a dark area: `MarioScene.frames_of`
gives its enemies their `"teal"` variant, black swapped for $0C). `exits` and `pipes` are edited in `mario.json` by hand,
as is a scene's own enemy mix (`{"enemies": {...}}` after its top: the fish in a
land level's water room); it reaches the scene as `floor["enemies"]` (the level's
if it has none), which `Director.weights` picks from, and the picker keeps it as it is.

What's underfoot reaches the hero as `water_top` (None dry, `math.inf` under
water, else how high the surface is off the floor), `waterfall` and `ice`
(True or `[(x0, x1), ...]`), set in `MarioScene._start_stage`. His jump times
(`jump_of(peak)`, a `Jump`, and `contact_time`) and `takeoff_gap` follow them, so
an enemy class timing a stomp asks him (`hero.contact_time(height)`) rather
than working it out from the tuning; dry and fully under water, they're the
tuning's own numbers as before.

## Tuning a game

`games.py`'s `Tuning` is Super Mario World's (SMWDisX); `class SMB1(Tuning)`
(smbdis) and `class SMB3(Tuning)` (captainsouthbird-smb3, segaloco-smb3)
override what differs. Everything reaches its game's tuning as `.tune` (the
hero, each enemy, the scene), so an SMB1 Goomba walks at SMB1's `ENEMY_SPEED`
while an SMW Galoomba walks at SMW's.

Each value is declared in `ABOUT` (its group, unit and what it's for), so the
studio's Moves tab can show and change it; a new value needs a line there.
Yours (`tuning.json`, not committed) and the repo's (`mario.json`: `"games"` →
a game → `"tuning"`) are read over the code's when a scene is made
(`use_overrides`); a value a game's class doesn't set itself follows SMW's.
The comment on a value's line is where its number comes from: the tab shows it.

Before a change is saved, the tab runs it through `tools/impact.py`: every
enemy in every scene it reaches (an SMW value also reaches SMB1 and SMB3 if
they don't set their own) and each such level over a minute change, both ways
from the same seed, on all cores, in a process of its own (it changes the
tuning). Its report sorts what differs into worse, better and only moved.
Both ways start alike only if the scene forgets the run before
(`MarioScene.fresh_run`); a change to the value it already has must find
nothing, so check that if you touch it. The replay starts its runs the same
way, so a report's run replays as it was (its `seed`).

A game's dynamics go in its tuning, not in new classes: its numbers, its
gravities and its `MOVES` (the hero checks `can(move)`: the game has it and his
sheet has the frames). Classes stay one per behavior, shared by the games. A
game gets a class of its own only when a kind behaves differently there, not
just at other numbers; none needs one yet.

How to give a value, so every game is converted the same way:

- **Speeds across:** the game's, through `slowed()` (one shared slowdown of
  7/30), so everything keeps the game's proportions.
- **Speeds up and down:** the game's, through `rising()` (× `UP_SLOWDOWN`,
  0.695, the fourth root of 7/30).
- **Gravity:** the game's, through `pull()` (× `AIR_SLOWDOWN`, 0.483, the square
  of that). SMB1 gives each kind of thing its own: Mario holding jump
  (`JUMP_GRAVITY`), with it let go (`LET_GO`), things falling (`GRAVITY`),
  hoppers and the star (`HOP_GRAVITY`).
- **Heights:** give a height rather than a launch speed, the game's (`game_rise`
  works it out from a launch), passed through `fit_height` so the bottom half
  of the thing stays on the panel. Work the launch speed and the time from it
  (`launch`, `air_time`, `jump_time`, an enemy's `hop_time`).
- **Animation:** in the game's frames, through `frames()` (never quicker than
  the panel's 20 a second).
- **Units:** SMW and SMB3 count speeds and gravity in 1/16 px a frame; SMB1
  counts speeds up and down in whole px a frame and gravity in 1/256. `pull`,
  `rising` and `game_rise` take the units.

Where anything has to differ from the game for the panel, say so next to it,
with the game's value. One enemy's goes in its class (a setting's `why`, or
`DIFFERS`) or under `"_why"` in its entry; anything shared goes in BEHAVIOR.md's
list of differences. Notes on a new enemy go in its `_comment`.

## Checking a change

- **`tools/check_all.py`:** everything below in one go, about 2½ minutes (4 with
  `--same`): run it before a deploy, or at the end of a big change. Each part runs its
  runs on every core. For a small change run only what it touches: the tests for the
  studio's saves, `golden.py` for the board, `golden_studio.py` for the studio's server,
  and nothing more for a change to a page's script or style. `--same` also checks that every frame is drawn as `golden.py record` had it, and
  that the studio answers as `golden_studio.py record` had it.
- **The tests** (`.venv/bin/pytest`, 12 seconds): the studio's saves, the settings and who
  may change them, the data files, the movement math, and starting with no sprites. They
  run on a copy of the repo without sprite sheets, so they never touch your files. GitHub
  runs them and Ruff on every push (`.github/workflows/checks.yml`); the rest needs your
  sheets.
- **Ruff** (settings in `pyproject.toml`): `.venv/bin/ruff check .` and
  `.venv/bin/ruff format .`, before every commit. The tuning tables in `games.py` are
  kept by hand (`# fmt: off`): the studio reads the comment beside each value.
- **`tools/golden.py`:** a fingerprint of everything the theme draws, over 2,489
  seeded runs: every enemy in every scene, hours of play per game, and every level
  over a minute change; and of what the studio's replay says he's doing.
  - For a change that should look the same (moving code around), run
    `golden.py record` before it and `golden.py compare` after. It counts the
    runs that draw differently, by game, and lists the first 40.
  - To find where a run first differs, run `golden.py trace "<run>" out.txt` on
    both versions and diff the two files.
  - Each run starts from its own copy of a new scene, so one run never changes
    another, and they run on every core at once (about 1½ minutes).
  - The fingerprint file is `.golden.json`, not kept in git.
- **`tools/golden_studio.py`:** the same for the studio: what it answers to
  everything its pages ask, with your sheets. `record` before moving its code
  around, `compare` after (about 1 minute each).
  - It runs the studio on a copy in a temporary folder, so your own files aren't
    read or changed.
  - It only talks to it over HTTP, so it doesn't mind where the code is.
  - It leaves out the pages' own files (they're as git has them) and the Scenes
    tab's build (`--mock-commands` only says it). To check the build, run
    `tools/build_scenes.py`: `scenes.json` should come out as git has it.
  - The record is `.golden-studio.json`, not kept in git.
- **`tools/check_scenes.py [--game SMB1]`:** sends every enemy in every scene a
  few times and flags anything odd: it touches him (any of it drawn over any
  of him, in any state: `touch.py`), he gets stuck, it never shows. Each run on
  its own copy of the scene, on every core.
- **`tools/impact.py < change.json`:** what one change would do, before and
  after (the studio's Moves tab and Behavior use it; the change is
  `{"tune": {"game", "name", "value"}}` or `{"enemy": {"name", "spec"}}`).
- **`tools/check_sync.py [--game SMB1]`:** an hour and a half, twice over
  (two seeds). It counts the minutes landed by a stomp, and how long after the minute,
  and names the latest.
- Both check SMW unless given `--game`, and give the same run every time.
- **Filmstrips:** render frames of what changed and look at them before
  deploying. The panel itself is the last check.

Run `check_scenes` and `check_sync` (for each game a change touches) after any
change to how something moves.
