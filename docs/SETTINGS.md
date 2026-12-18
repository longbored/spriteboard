# Settings

Set these on the studio's Settings page (the gear), or in the files themselves. The board and the studio read them as
they start, so restart after a change.

## The board: `config.json`

Copy `config.example.json` to start. Every key is optional.

| Key | What it does |
|---|---|
| `timezone` | The clock's, e.g. `"Europe/London"`. Without it, the machine's own |
| `games` | Which games' scenes to show: `["SMB1", "SMB3", "SMW"]`. All of them if not given |
| `cast` | Who walks in SMB1's scenes: `["smb1_mario", "smb1_luigi"]` |
| `clock` | `size`: `"small"` or `"large"`; `corner`: `"top-left"`, `"top-center"`, `"top-right"`, `"bottom-left"` or `"bottom-right"` |
| `dark` | Hours to turn the panel off: `["23:00", "06:30"]` |
| `sprites_dir` | The folder your sheets are in, if not `spriteboard/sprites/`, e.g. `"~/sprite-sheets"`. Deploying doesn't copy a folder outside the repo: see [SETUP.md](SETUP.md#deploying) |
| `panel` | The display and its wiring (below) |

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

The games are built of 16×16 blocks, and a scene is 4×2 of them with the floor at the bottom. A bigger display keeps that
corner where it is and shows more of the level above it and to its right:

| Display | Blocks | With `scale` at 2 |
|---|---|---|
| 64×32 | 4×2, the scene as picked | |
| 64×64 | 4×4 | |
| 96×96 | 6×6 | |
| 128×64 | 8×4 | 4×2, twice as big |
| 128×128 | 8×8 | 4×4, twice as big |

To try one without saving it: `.venv/bin/python studio.py --panel 64x64`, or `--panel 128x64@2` for scale 2. `main.py` and
`demo.py` take it too.

On a taller display enemies hop and fly as high as in the games. On a wider one Mario walks on as far as the floor stays
clear. He and the enemies can walk through a wall or pipe out there ([ROADMAP.md](ROADMAP.md#bigger-displays-later)).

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
change anything, token or not. `DEPLOY_AFTER` can only be set from the machine the studio is on, as the Pi runs it.

The page never shows the token, only whether there is one. The commands it runs (rsync, ssh, `systemctl`, `journalctl`) are
fixed, and what goes into them is checked first. Start it with `--mock-commands` to see what it would run without
running it.
