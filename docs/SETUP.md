# Settings and the Pi

The board's settings, deploying it, and running it on a Raspberry Pi.

## Settings

The board reads `config.json` (`main.py --config` for another file; it isn't
committed). Copy `config.example.json` to start, or set it in the studio's
Settings page (the gear, top right), which writes the same file and keeps any
key it doesn't know. Every key is optional:

- `timezone`: the clock's, e.g. `"Europe/London"`; without it, the machine's own
  (so set the Pi's, `sudo raspi-config` or `timedatectl`, or set this)
- `sprites_dir`: the folder your sprite sheets are in, instead of `spriteboard/sprites/`
  (e.g. `"~/sprite-sheets"`); the paths in `sheets.json` are inside it. See [SHEETS.md](SHEETS.md)
- `clock`: `{"size": "small" | "large", "corner": "top-left" | "top-right" | "bottom-left" | "bottom-right" | "top-center"}`;
  the default is small, top-left
- `cast`: which characters walk in SMB1's scenes, e.g. `["smb1_mario", "smb1_luigi"]` (the old names, `mario` and `luigi`, still work)
- `games`: only these games' scenes, e.g. `["SMW"]` (all of them if not given)
- `dark`: hours when the panel is blank, e.g. `["23:00", "06:30"]`
- `panel`: the rpi-rgb-led-matrix driver's options: `gpio_mapping` (`"adafruit-hat"`
  by default; `"regular"` for a panel wired straight to the GPIO), `gpio_slowdown`
  (4: lower for older Pis, higher if the picture flickers) and `brightness` (1-100, 60). Its size is here too:
  `cols` and `rows` (64 and 32) are one panel's; `chain_length` and `parallel` (1 and 1)
  how many are wired in a chain, and how many chains; `pixel_mapper` how they're
  arranged, if not in a plain row (`"U-mapper"`, `"V-mapper"`, `"Rotate:90"`). See
  [Other sizes of display](#other-sizes-of-display)

Where the board runs is in `.env` (not committed either; `.env.example` has
every key), for the Settings page and `tools/site_settings.py`:

- `SPRITEBOARD_MODE`: `auto`, `dev` or `pi`. Run on your computer (`dev`), the
  Settings page deploys to the Pi and restarts the service there; run on the Pi
  itself (`pi`), it restarts the service and shows its status and log. `auto`
  works it out (a Raspberry Pi says so in `/proc/device-tree/model`).
- `PI_HOST`, `PI_USER`, `PI_PATH` (`spriteboard`, from that user's home),
  `PI_SSH_HOST_KEY_ALIAS` (only if the Pi's host key is known by another name):
  where to deploy to. ssh has to log in without a password (`ssh-copy-id`).
- `SERVICE_NAME`: the board's systemd service (`spriteboard`).
- `DEPLOY_EXCLUDE`: more for deploying to leave out, as rsync patterns
  separated by commas. It always leaves out this machine's own files, the full
  level maps and backgrounds, and the overworld and NPC sheets.
- `DEPLOY_AFTER`: a command the Pi runs in the board's folder after copying and
  before the restart (installing requirements, say). Since the Pi's shell runs
  it, only this machine can change it from the Settings page.
- `STUDIO_TOKEN`: lets other machines on your network change things in the
  studio (see below). It's never shown in the page, only whether it's set.

The studio changes things (its settings, the board in Live, a save in any tab)
only for a browser on the same machine as the studio; one elsewhere on your
local network needs the studio token (typed into the Settings page, kept in that
tab), and anywhere else, never. Every change must also come from the studio's
own page, so a page on another site can't send one. The Settings page says
which applies. Its commands are fixed in the code (rsync, ssh, `systemctl`,
`journalctl`), run without a shell, and the host, user, folder and service
going into them are checked first. `--mock-commands` shows what it would run
without running anything (to try the page out), and `--env` reads another `.env`.

The same from a terminal:

```bash
.venv/bin/python tools/site_settings.py deploy --dry-run      # what would change
.venv/bin/python tools/site_settings.py deploy --restart      # copy it over, restart the service
.venv/bin/python tools/site_settings.py status
```

## On the Pi

What you need: a Raspberry Pi (a 3, 4 or Zero 2 W), a HUB75 RGB LED
panel (64×32 or bigger), and a way to wire it, such as the Adafruit RGB Matrix HAT or Bonnet
(`gpio_mapping: "adafruit-hat"`, the default) or the plain GPIO wiring
(`"regular"`); and a 5 V supply big enough for the panel.

1. Install the driver, [rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix),
   and its Python bindings, as its README says.
2. Build the scenes on your computer first (the Scenes tab's **Build scenes**, or
   `.venv/bin/python tools/build_scenes.py`): the level maps stay behind, so the Pi
   has only what's built. Then copy this folder over (or use the Settings page's Deploy,
   once `.env` says where the Pi is):

   ```bash
   rsync -av --exclude .venv --exclude __pycache__ --exclude .git --exclude .env --exclude emulator_config.json --exclude '/*.png' --exclude 'Stages/' --exclude 'Backgrounds/' --exclude config.json --exclude '.playlist.json*' ./ pi@raspberrypi.local:spriteboard/
   ```

3. On the Pi, a virtualenv that can see the driver, with Pillow:

   ```bash
   cd ~/spriteboard
   python3 -m venv --system-site-packages .venv && .venv/bin/pip install pillow
   cp config.example.json config.json      # then edit it, or use the studio's Settings
   ```

4. The service. `deploy/spriteboard.service` expects the board in
   `/home/pi/spriteboard`: change `WorkingDirectory` and `ExecStart` if yours is
   elsewhere. It runs as root, which the driver needs for the GPIO.

   ```bash
   sudo cp deploy/spriteboard.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now spriteboard
   ```

Logs: `journalctl -u spriteboard -f`.

### Restarting from the studio

Restarting the service needs root, and the studio never asks for or keeps a
password: it runs `sudo -n`, which fails rather than asks. To let it, allow the
user that runs the studio (on the Pi, or the one you deploy as) that one command
and nothing else, with `sudo visudo -f /etc/sudoers.d/spriteboard`:

```
pi ALL=(root) NOPASSWD: /usr/bin/systemctl restart spriteboard
```

(Change `pi` and `spriteboard` to your user and service; `command -v systemctl`
says where it is if not `/usr/bin`.) Without it, everything else still works and
the page shows sudo's message.

### The studio on the Pi

The studio runs on the Pi as well, to change its settings and restart it from a
browser on your network:

```bash
cd ~/spriteboard && .venv/bin/python studio.py --host 0.0.0.0
```

Then open `http://raspberrypi.local:8890`. Set `STUDIO_TOKEN` in the Pi's `.env`
first (in the Settings page, from a browser on the Pi, or by hand): without it,
other machines can look but not change anything. The studio draws the board in
the browser, not on the panel, so the two run side by side.

### Other sizes of display

Set the size on the studio's Settings page (or in `config.json`), then restart the
board and the studio: both take it as they start. To try one without saving it, run
`.venv/bin/python studio.py --panel 64x64` (`main.py` and `demo.py` take it too).

The games are built of 16×16 blocks, and a scene is picked as 4×2 of them (64×32) with
the floor at the bottom. That corner stays put: a bigger display shows more of the level
to the right, and above.

| Display | What it shows |
|---|---|
| 64×32 | 4×2 blocks, the scene as picked |
| 64×64 | 4×4 |
| 96×96 | 6×6 |
| 128×64 | 8×4 |
| 128×128 | 8×8 |

Or make everything twice as big: set "LEDs per pixel" to 2×2 (`"scale": 2` in the
config's `panel`, or `--panel 128x64@2`). That takes a display at least 128×64, which then
shows 4×2 blocks; a 128×128 shows 4×4.

Each side is 32, 64, 96 or 128 LEDs, whether it's one panel or several together, and
the display has to be at least 64 across. On a taller scene, enemies hop and bounce as
high as in the games, and fly and swim higher over him.

On a wider one he walks as far as the floor goes on like it is where the scene was
picked, and stops at a drop. He and the enemies don't know about walls and pipes out
there yet, so now and then one walks through one.

### Sharing the panel

Only one program can drive the panel at a time. If another one uses it too, add
`Conflicts=<its service>` to the unit's `[Unit]` section, so starting either one
stops the other.
