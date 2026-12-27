# Settings

Set these on the studio's Settings page (the gear), or in the files themselves. Saving board settings reloads Live;
saving a new display size restarts the studio. After editing the files by hand, restart it. To send `config.json` to the Pi,
tick **Send the board's settings** when deploying. The board reads the file on restart.

## The board: `config.json`

Copy `config.example.json` to start. Every key is optional.

| Key | What it does |
|---|---|
| `timezone` | The clock's, e.g. `"Europe/London"`. Without it, the machine's own |
| `games` | Which games' scenes to show: `["SMB1", "SMB3", "SMW"]`. All of them if not given |
| `cast` | Who walks in SMB1's scenes: `["smb1_mario", "smb1_luigi"]` |
| `chaos` | `true` to mix the games: each scene's hero, and each enemy, can come from any of them. Each keeps his own game's moves and speeds\* |
| `clock.hours` | `24` for 15:09; `12` (3:09) if not given |
| `clock.max_delay` | **Minute change**: how long the digits may wait for a stomp, in whole seconds (0–59; default 6). Set 0 for immediate changes |
| `dark` | Hours to turn the panel off: `["23:00", "06:30"]` |
| `sprites_dir` | The folder your sheets are in, if not `spriteboard/sprites/`, e.g. `"~/sprite-sheets"`. Deploying doesn't copy a folder outside the repo: see [SETUP.md](SETUP.md#deploying) |
| `panel` | The display and its wiring (below) |
| `studio` | `{"add_marks": true}` to add doors, pipes, nets and lines of your own in the Sheets tab; the maps' own are known already. `{"scene_sizes": true}` shows smaller scene-size outlines while picking a larger window |

\* May have some accidental touches.

For example, `"clock": {"hours": 24, "max_delay": 0}` shows 15:10 as soon as the minute changes.
This only affects the digits: the scene still aims for a [timed arrival](BEHAVIOR.md#the-clock).
The plain clock shown without sheets always updates immediately.

`panel` has the options of the driver, [rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix):

| Key | What it does |
|---|---|
| `gpio_mapping` | `"adafruit-hat"` (the default), `"adafruit-hat-pwm"` if you've soldered its PWM jumper, or `"regular"` for a panel wired straight to the GPIO |
| `gpio_slowdown` | 4. Lower for an older Pi, higher if the picture flickers |
| `brightness` | 1 to 100; 60 |
| `cols`, `rows` | One panel's size; 64 and 32 |
| `chain_length`, `parallel` | How many panels in a chain, and how many chains; 1 and 1 |
| `pixel_mapper` | How they're arranged, if not in a plain row: `"U-mapper"`, `"V-mapper"`, `"Rotate:90"` |
| `scale` | 2 makes each pixel of the game 2×2 LEDs |

### Sizes of display

The whole display can be 64, 96 or 128 LEDs wide and 32, 64, 96 or 128 tall, as one panel or several.

The games are built of 16×16 blocks. A scene is picked at the panel's scene size, with the floor at the bottom. Until a size has its own scenes, a smaller panel uses the lower-left of a larger set, and a 64×32 set still shows more of the map on a bigger display:

| Display | Blocks | With `scale` at 2 |
|---|---|---|
| 64×32 | 4×2, the scene as picked | |
| 64×64 | 4×4 | |
| 96×96 | 6×6 | |
| 128×64 | 8×4 | 4×2, twice as big |
| 128×128 | 8×8 | 4×4, twice as big |

To try one without saving it: `.venv/bin/python studio.py --panel 64x64`, or `--panel 128x64@2` for scale 2. `main.py` and
`demo.py` take it too.

On a wide one, he and the enemies can walk through a wall or pipe out there ([ROADMAP.md](ROADMAP.md#bigger-displays-later)).

## The Pi: `.env`

Where the board runs, for deploying to it. `.env.example` has every key.

| Key | What it does |
|---|---|
| `PI_HOST`, `PI_USER` | Where the Pi is. `ssh` has to log in without a password (`ssh-copy-id`) |
| `PI_PATH` | The board's folder on the Pi; `spriteboard` in that user's home |
| `PI_SSH_HOST_KEY_ALIAS` | Only if `ssh` knows the Pi's key by another name |
| `SERVICE_NAME` | The board's systemd service; `spriteboard` |
| `DEPLOY_EXCLUDE` | More for deploying to leave behind, as rsync patterns with commas between |
| `DEPLOY_AFTER` | A command for the Pi to run after copying, before the restart |
| `SPRITEBOARD_MODE` | `auto`, `dev` (a computer that deploys to the Pi) or `pi` (the Pi itself). `auto` works it out |
| `STUDIO_TOKEN` | Lets other machines on your network change things in the studio (below); 12 characters or more |

## Who can change things

The studio only answers your own machine unless you start it with `--host 0.0.0.0`. Then others on your network can
look, but to change anything they need the `STUDIO_TOKEN`, typed into their Settings page. Anyone from outside your network can't
change anything, token or not.

