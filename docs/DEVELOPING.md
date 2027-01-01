# Working on the code

Read [ARCHITECTURE.md](ARCHITECTURE.md) first: the repo is two programs, the board and the studio. Each file says at its
top what's in it; this is where to look, and what isn't obvious from the code.

## The board

`main.py` loads everything once, then draws 20 frames a second. In `spriteboard/`:

| To change | Look in |
|---|---|
| Finding and loading sheets and sprites | `sheets.py`, `catalog.py`, `mario/theme.py` |
| Timezone, preview time, minute rollover and defaults | `clock.py`; `scene.py` formats and draws the digits |
| What a scene is like, and drawing it | `mario/levels.py`, `mario/stage.py`, `mario/tiles.py`, `mario/paint.py` |
| Which scene is next, who comes in, the schedule around each minute | `mario/playlist.py`, `mario/director.py` |
| A frame of who's on: enemies, the hero, the minute, moving on | `mario/cast.py` |
| How Mario moves | `mario/hero.py`, with `jumps.py`, `riding.py`, `donuts.py`, `climbing.py` (on nets), `pose.py` |
| What he does about an enemy, or something thrown | `mario/responses.py`, `mario/dodge.py` |
| What an enemy does | `mario/enemies/` |
| Speeds, gravity, timings | `mario/games.py` |

`MarioScene` in `mario/scene.py` loads the levels, keeps the water and the clock, and runs a frame: `cast.py` moves
who's on, then `paint.py` draws it. The hero never reads an enemy's state. He asks it (`response(hero)` and the like),
so teach the enemy something new, not the hero.

## The studio

A plain web server (`studio/server.py`), a Python file for each tab (`studio/tabs/`) and a script for each page
(`studio/web/`). No framework, no build step.

- **Never write `mario.json` or an example file with a plain `json.dump`.** They're laid out by hand. Save through
  `studio/tabs/files.py`: `dump` keeps `mario.json`'s layout, and `set_path` changes one value of the others and leaves
  the rest.
- What the pages' scripts share (finding elements, escaping, posting JSON) is in `studio/web/util.js`.
- Every change has to pass `SettingsPage.refused`, which says who may change things.

## Adding an enemy

**One that behaves like another** needs no code: give its sheet an image in the Sheets tab, make it in the Sprites tab (New
enemy), and add it to a group in the Games tab, or it never turns up.

**One that does something new:**

1. Subclass `Enemy`, or the class nearest to it, in the file in `mario/enemies/` that fits.
2. Give it `BEHAVIORS = ("its_name",)`, add it to `CLASSES` in `enemies/__init__.py`, and give its entry in `mario.json`
   that `"behavior"`.
3. Override only what's different. `base.py` says what each does; the main ones are `start`, `act`, `frame`, `_stomped`, `arrive`,
   and `response`, which names the way he deals with it (a method of `Responses`).
4. Declare its numbers in `SETTINGS`, what it is in `FLAGS`, and its groups of frames in `FRAMES`, not as module
   constants. The studio builds its form from them.
5. Put it in a group, and run `tools/check_scenes.py --kind smw_your_enemy`.

## Tuning a game

`Tuning` in `games.py` is Super Mario World's, and `SMB1` and `SMB3` override what differs. A new value needs a line in
`ABOUT` and a comment saying where its number comes from: the Moves tab shows both.

Give every number as the game has it, and let these convert it:

| | With |
|---|---|
| Speed across | `slowed()`: × 7/30 |
| Speed up and down | `rising()`: × 0.695 |
| Gravity | `pull()`: × 0.483 |
| Height | `fit_height()`, then `launch`, `air_time` or `jump_time` for the speed and time. Don't give a launch speed |
| Animation | `frames()`: in the game's frames |

**Mind the units.** SMW and SMB3 count in 1/16 px a frame. SMB1 counts speeds up and down in whole px a frame, and gravity in
1/256.

If a default differs deliberately, add `Deviation(reference, reason)` under that game's `DEVIATIONS`.
Give the reference in the same units as the control, or use `PANEL` for a board-only choice. A subclass
can inherit the panel default but supply its own reference. Replacing the default ends inheritance of
the note too. [Moves](STUDIO.md#moves) lists these under **Panel differences**; Sprites uses the same
references for settings that follow the game tuning. Don't put local or repo overrides in the reference.

Keep per-enemy differences on the enemy (`Setting.game` and `why`, or `DIFFERS` for nonnumeric rules).
Keep clock display policy in `clock.py`, separate from the arrival schedule in `mario/director.py`.
The panel's size is fixed for a run (`spriteboard/scene.py`: `W`, `H`, `ABOVE`). The board loads the scene set for that size (`mario.json` `levels` for 64×32, else `scenes_by_size`). If that size has no set, it uses the lower rows of a taller one. A scene is never more than 64×64; `panel.on_panel` puts it on a bigger display. Where he can stand is `hero.stand_min`/`stand_max`, from this panel's edges and the stretch he is on, on every size; send him with `step_to`, `aside_spot` or `far_stand`. `step_to` hops a gap to another stretch he can reach. Who can come, and from which side, follows `stage.ground` on this panel. His walk is the 16 px tiles of clear floor (`walk` on the scene; `lo`, `hi` the stretch he is on). A gap is a drop: he walks on the stretch he's on and jumps to another he can reach, hanging 4 px over a no-walk tile. Behavioral checks that should not depend on chosen scenes belong on a synthetic matrix of floors, fixtures, enemies, and sizes.

## Packages

[uv](https://docs.astral.sh/uv/) runs everything: `uv run` installs what `pyproject.toml` lists, at the versions in `uv.lock`.
`uv add` and `uv remove` change both files: commit them together. The Pi is the exception: its `.venv` is made by hand, with the
panel's driver in it ([SETUP.md](SETUP.md#setting-up-the-pi)).

## Running it without a panel

```bash
uv run main.py --time 11:58                  # in your browser, at http://localhost:8888
uv run main.py --snapshot out.png            # draw one frame and stop
uv run demo.py scenes                        # every scene in turn
uv run demo.py characters                    # every enemy in turn
```

`--help` has the rest. `demo.py` works on the panel too: stop the board's service first, and run it with `sudo`.

## Checking a change

| After changing | Run |
|---|---|
| Anything | `uv run pytest`, `uv run ruff check .` and `uv run ruff format .` |
| Floors, fixtures, enemies, panel size | The synthetic matrix in `tests/test_matrix.py`; size cases set `SPRITEBOARD_PANEL` in a child process. `check_scenes.py` and `check_sync.py` still check the loaded scenes |
| How something moves | `tools/check_scenes.py` (nothing touches him or gets stuck) and `tools/check_sync.py` (the stomps land on the minute), with `--game` for each game it reaches |
| Code that should play the same | `tools/golden.py record` before, `compare` after |
| The studio's code, the same way | `tools/golden_studio.py record` before, `compare` after |
| The build | `tools/build_scenes.py`: `scenes.json` should come out as git has it |
| A lot, or before a deploy | `tools/check_all.py` |

The tests need no sprite sheets, so GitHub runs them too. The rest need yours. Then look at it in Live: the checks don't
know what looks right.
