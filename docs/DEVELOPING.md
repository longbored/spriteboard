# Working on the code

How the code is laid out, how to add things, and how to check a change. Start with
[ARCHITECTURE.md](ARCHITECTURE.md): the repo is two programs, the board and the studio, and it says how they relate.

- [The board's code](#the-boards-code), [how a frame goes](#how-a-frame-goes), [adding an enemy](#adding-an-enemy),
  [tuning a game](#tuning-a-game)
- [The studio's code](#the-studios-code)
- [The tools](#the-tools)
- [Running it without a panel](#running-it-without-a-panel)
- [Checking a change](#checking-a-change)

**One rule:** nothing in `spriteboard/` or `main.py` imports from `studio/` or `tools/`. The board runs on its own.

## The board's code

`main.py` reads the settings, loads everything once, and draws 20 frames a second on the panel, or in an emulator where
there's no panel driver.

`spriteboard/` is what any board needs:

| File | What's in it |
|---|---|
| `scene.py` | The base scene: its size and the clock |
| `panel.py` | The display's size, and how much of a level it shows |
| `sheets.py` | Finds a sheet by its ID; cuts the heroes from theirs; your own files over the repo's |
| `catalog.py` | Every sprite by name (`smw_koopa_red`), with its frames |
| `sprites.py`, `font.py` | One image, mirrored or not; the clock's digits |
| `sprites/` | The data ([DATA.md](DATA.md)), and your sheets |

`spriteboard/mario/` is the Mario scenes. Loading them:

| File | What's in it |
|---|---|
| `theme.py` | `Theme`: everything, loaded once from the JSON and the sheets |
| `levels.py` | The game catalog, and what each scene is like |
| `stage.py` | `Level` and `Stage`: a level, and one scene of it. Neither changes as the board runs |
| `tiles.py` | Draws a built scene from its tiles |
| `games.py` | Each game's tuning: speeds, gravities, jumps, timings, and which moves he has |
| `settings.py` | How an enemy declares its settings |
| `common.py` | Turning the games' numbers into the panel's, and geometry |

Running them:

| File | What's in it |
|---|---|
| `scene.py` | `MarioScene`: the board as it runs. The clock, what's on, moving to the next scene, drawing a frame |
| `playlist.py` | Which scene comes next |
| `director.py` | `Director`: who comes in and when, and what's timed to the minute |
| `hero.py` | `Hero`: how he moves |
| `responses.py` | What he does about an enemy, a method for each way |
| `jumps.py`, `riding.py`, `bass_jump.py`, `donuts.py` | His jumps in air and water; riding things; the Boss Bass; donut lifts |
| `dodge.py` | What's thrown at him, and his ways out of the way |
| `pose.py` | Which of his frames shows |
| `touch.py` | Whether an enemy touches him, by the pixels drawn |
| `planners.py` | Paths for what passes by, worked out so they never touch him |
| `floating.py`, `tide.py` | Water that rises and falls: SMB3's 3-8, SMW's tide |
| `enemies/` | A class for each kind of behavior. `base.py` has what they share, `__init__.py` the list of them all |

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

### One that behaves like another

This needs no code. In the studio, make it in the Sprites tab (New enemy; its sheet
needs an ID and an image first, in the Sheets tab), then add it to a group of levels in the Games tab. By hand, it's an
entry under `"enemies"` in `mario.json`, and a place in a group's pool or a level's `"enemies"`
([DATA.md](DATA.md#enemies)).

A plain walker's class is picked from what its entry has (`enemy_class` in `enemies/__init__.py`):

- `"naked_walk"` frames: a Koopa that slides out of its shell (`Koopa`).
- `"stomped": "shrink"`: squashed small, then flattened (`Rex`).
- `"stomped": "flip"`: flipped on its back, kicked away (`Galoomba`; with
  `"explodes"`, a Bob-omb).
- `"shell"` frames: a shell to kick (`Shelled`).
- Otherwise squashed flat (`Walker`). `"stomped": "fall"` drops it instead,
  and `"spiky"` can't be stomped.

Its settings (`"speed"`, `"anim"`, `"bob"`...) are the ones its class declares. The entry sets only what differs from the
default, and says why under `"_why"` if that isn't the game's value.

### One that does something new

Find the file in `spriteboard/mario/enemies/` nearest to what it does: each says at its top what it has. Most are by how they
move: `walkers.py`, `fliers.py`, `throwers.py`, `risers.py` (up out of something), `passers.py` (by, without stopping).

1. Subclass `Enemy` (or the class nearest it) in the `enemies/` module that fits.
2. Give it `BEHAVIORS = ("its_name",)`, add it to `CLASSES` in
   `enemies/__init__.py`, and give its entry in `mario.json` that `"behavior"` (the red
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
4. Give it its numbers ([what a class declares](#what-a-class-declares)). One
   that more than one game's kinds use goes in `games.py`
   instead, so each game can give its own.
5. Put it in a group's pool, and run `tools/check_scenes.py --kind smw_your_enemy`
   ([checking a change](#checking-a-change)).

**What the hero asks an enemy** (rather than reading its state): `response`,
`spin_jump`, `star_prey`, `steer_onto`, `rebound_on`, `heap`, `done`,
`pops_low`, `falling`, and the class flags `ON_FOOT` and `LONG`. Override these
in the new class rather than teaching the hero or the scene about it.

### What a class declares

The studio builds its form from these, and an entry can change them, so a new number goes here and not in a module constant:

- `SETTINGS`: its numbers (`spriteboard/mario/settings.py`). Each `Setting` has a default, a unit, what it means and the
  game's value. Read one with `self.setting("key")`, or `cls.setting_in(frames, tune, "key")` before the enemy is made.
- `FLAGS`: what it is, not how much (`"stomped"`, `"spiky"`, `"explodes"`...). The unit says which control the
  studio gives it: "flag" (yes or no), "choice", "enemy" (another of its game's), or "groups" (of its own frames).
- `FRAMES`: the groups of frames it draws, what each is for, and whether it's needed.

## Adding a level or scene

Pick it in the studio's Scenes tab, then build ([STUDIO.md](STUDIO.md#scenes)). A scene's own enemies, and a level's
`one_of`, are edited in `mario.json` by hand; the tab keeps them as they are.

What's underfoot reaches the hero as `water_top` (None: dry; `math.inf`: under water; else how high the surface is off
the floor), `waterfall` and `ice`, set in `MarioScene._start_stage`. How long his jumps take depends on them, so an enemy
timing a stomp asks him (`hero.contact_time(height)`) and doesn't work it out from the tuning.

## Tuning a game

`games.py`'s `Tuning` is Super Mario World's; `class SMB1(Tuning)` and `class SMB3(Tuning)`
override what differs. Everything reaches its game's tuning as `.tune` (the
hero, each enemy, the scene), so an SMB1 Goomba walks at SMB1's `ENEMY_SPEED`
while an SMW Galoomba walks at SMW's.

Each value is declared in `ABOUT` (its group, unit and what it's for), so the
studio's Moves tab can show and change it; a new value needs a line there.
Yours (`tuning.json`, not committed) and the repo's (`mario.json`: `"games"` →
a game → `"tuning"`) are read over the code's when a scene is made
(`use_overrides`); a value a game's class doesn't set itself follows SMW's.
The comment on a value's line is where its number comes from: the tab shows it.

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
`DIFFERS`) or under `"_why"` in its entry; anything shared goes in
[BEHAVIOR.md](BEHAVIOR.md#where-it-differs-on-purpose). Notes on a new enemy go in its `_comment`.

## The studio's code

`studio.py` starts it. It's a plain web server with no framework, and pages with no build step.

| File | What's in it |
|---|---|
| `studio/server.py` | What it answers, by address |
| `studio/board.py` | The board it runs for Live and the previews |
| `studio/listing.py`, `tour.py`, `impact.py` | The lists of scenes and enemies; Live's tour; "what would this change?" |
| `studio/settings_page.py` | Settings, and who may change things. Every change of every tab asks it first |
| `studio/tabs/` | Each tab's data and saves, a file for each; `areas.py` is the places on a map in the Sheets tab |
| `studio/tabs/files.py` | Saving one value into a JSON file as text, leaving the rest as it was |
| `studio/web/` | The pages, a script for each tab |

Saves go through `files.py` because `mario.json` and the example files are laid out by hand. Don't load one and write
it back whole.

### The replay in the Sprites tab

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

### "What would this change?"

Before a change is saved, the tab runs it through `tools/impact.py`: every
enemy in every scene it reaches (an SMW value also reaches SMB1 and SMB3 if
they don't set their own) and each such level over a minute change, both ways
from the same seed, on all cores, in a process of its own (it changes the
tuning). Its report sorts what differs into worse, better and only moved.
Both ways start alike only if the scene forgets the run before
(`MarioScene.fresh_run`); a change to the value it already has must find
nothing, so check that if you touch it. The replay starts its runs the same
way, so a report's run replays as it was (its `seed`).

## The tools

| Tool | What it does |
|---|---|
| `build_scenes.py` | Builds the scenes ([BUILDING.md](BUILDING.md)). The Scenes tab runs it |
| `site_settings.py` | Reads and checks the settings, deploys, restarts. The Settings page uses it |
| `sheets.py` | Which sheets are here, and what each adds |
| `impact.py` | What one change would do, before and after. The Moves and Sprites tabs run it |
| `smw.py`, `stages.py` | Shared by the build and the studio: SMW's backgrounds and levels, and the list of maps |
| `lunar_magic.py` | Made `smw_levels.json`, once |
| `scene_picker.py` | The Scenes tab on its own, on port 8765 |
| `check_all.py`, `check_scenes.py`, `check_sync.py`, `golden.py`, `golden_studio.py` | [The checks](#checking-a-change) |

## Running it without a panel

`main.py` opens an emulator in your browser, at <http://localhost:8888> (`emulator_config.json` sets how it looks):

```bash
.venv/bin/python main.py --time 11:58                  # start the clock at 11:58
.venv/bin/python main.py --snapshot out.png            # draw one frame, ten times the size, and stop
```

It also takes `--date`, `--speed`, `--cast`, `--panel` and `--config`. `config.preview.json` has settings for previewing, so your own
aren't used.

`demo.py` goes through everything in turn, on the panel or in the emulator:

```bash
.venv/bin/python demo.py scenes                        # every scene, numbered
.venv/bin/python demo.py characters                    # every enemy, dealt with
.venv/bin/python demo.py scenes --sheet out.png        # every scene in one picture
```

While it runs, press Enter for the next, or type `b` (back), a number, `p` (pause) or `q` (quit), then Enter. On the Pi, stop the
board first (`sudo systemctl stop spriteboard`), and run it with `sudo`.

## Checking a change

- **`tools/check_all.py`:** everything below in one go, about 2½ minutes (4 with
  `--same`): run it before a deploy, or at the end of a big change. Each part runs its
  runs on every core. For a small change run only what it touches: the tests for the
  studio's saves, `golden.py` for the board, `golden_studio.py` for the studio's server,
  and nothing more for a change to a page's script or style. `--same` also checks that every frame is drawn as `golden.py record` had it, and
  that the studio answers as `golden_studio.py record` had it.
- **The tests** (`.venv/bin/pytest`, about half a minute): the studio's saves, the settings and who
  may change them, the data files, the movement math, and starting with no sprites. They
  run on a copy of the repo without sprite sheets, so they never touch your files. GitHub
  runs them and Ruff on every push (`.github/workflows/checks.yml`); the rest needs your
  sheets.
- **Ruff** (settings in `pyproject.toml`): `.venv/bin/ruff check .` and
  `.venv/bin/ruff format .`, before every commit. The tuning tables in `games.py` are
  kept by hand (`# fmt: off`): the studio reads the comment beside each value.
- **`tools/golden.py`:** a fingerprint of everything the theme draws, over a few
  thousand seeded runs: every enemy in every scene, hours of play per game, and every level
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
- **Look at it:** in Live, before deploying. The panel itself is the last check.

Run `check_scenes` and `check_sync` (for each game a change touches) after any
change to how something moves.
