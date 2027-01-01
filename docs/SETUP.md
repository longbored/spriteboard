# Putting it on a panel

How to run the board on a Raspberry Pi. Get it working on your computer first ([README](../README.md#quick-start)).

## What you need

This is what it was made on, and needs no soldering:

| Part | Notes |
|---|---|
| Raspberry Pi 4 | A 3 or a Zero 2 W should do too |
| [Adafruit RGB Matrix Bonnet](https://www.adafruit.com/product/3211) | Sits on the Pi's pins, and the panel plugs into it. `config.example.json` is set for it |
| 64×32 RGB LED panel, HUB75 | From AliExpress, Amazon or anywhere else. Check it comes with its ribbon and power cables |
| 5 V power supply for the panel, 4 A or more | Plugs into the Bonnet. The Pi's own supply can't run the panel |

Adafruit's [guide to the Bonnet](https://learn.adafruit.com/adafruit-rgb-matrix-bonnet-for-raspberry-pi) shows how it all
connects. An Adafruit RGB Matrix HAT works as well, or wiring the panel straight to the Pi
([`gpio_mapping`](SETTINGS.md)). So do [bigger panels](SETTINGS.md#sizes-of-display), which need a bigger supply.

## Setting up the Pi

You need [Raspberry Pi OS](https://www.raspberrypi.com/documentation/computers/getting-started.html) with Python 3.11 or
newer (Bookworm or later), on your network, and an SSH key that lets you in from your
computer without a password.

1. **Tools.** On the Pi, these and [uv](https://docs.astral.sh/uv/getting-started/installation/):

   ```bash
   sudo apt install git rsync build-essential python3-dev
   ```

2. **The scenes.** On your computer, [build the scenes](BUILDING.md#running-it). The level maps don't go to the Pi, so it
   has only what's built.

3. **The files.** On your computer, say where the Pi is: `PI_HOST` and `PI_USER` on the studio's Settings page, or in
   `.env` ([SETTINGS.md](SETTINGS.md#the-pi-env)). Then copy everything over. It makes `~/spriteboard` on the Pi:

   ```bash
   uv run tools/site_settings.py deploy
   ```

4. **Python.** On the Pi, install the packages and the panel's driver,
   [rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix). The driver is built as it installs, which takes
   several minutes:

   ```bash
   cd ~/spriteboard
   uv sync --locked --no-dev --group pi --python /usr/bin/python3
   cp config.example.json config.json
   ```

   **Then edit `config.json`.** The example is set to London time and to turn the panel off from 23:00 to 06:30
   ([SETTINGS.md](SETTINGS.md)).

5. **Try it.** The panel should light up within half a minute. Ctrl-C stops it:

   ```bash
   sudo .venv/bin/python main.py
   ```

6. **The service**, which starts the board at boot. `deploy/spriteboard.service` expects the board in
   `/home/pi/spriteboard`: change its `WorkingDirectory` and `ExecStart` if yours is elsewhere. It runs as root, which
   the driver needs.

   ```bash
   sudo cp deploy/spriteboard.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now spriteboard
   ```

### If it doesn't work

`journalctl -u spriteboard -f` shows what the board is doing.

| What you see | What to do |
|---|---|
| "no panel driver" | The driver isn't in the `.venv` that the service runs: step 4 |
| The driver complains about the sound module | Turn off the Pi's own sound: `echo "blacklist snd_bcm2835" \| sudo tee /etc/modprobe.d/blacklist-rgb-matrix.conf`, then reboot |
| It flickers, or shows garbage | Try another `gpio_slowdown`, then check `gpio_mapping` is your board's ([SETTINGS.md](SETTINGS.md)) |
| Only a clock | No scenes: the sheets or the built scenes didn't come over. Build, and deploy again |
| Nothing at all | It may be in its `dark` hours |

## Deploying

If `uv.lock` changed, run step 4's `uv sync` on the Pi before restarting the board. On the Pi, start things with
`.venv/bin/python`, not `uv run`, which would add the development tools and could hold up a start.

After a change, **Deploy to Pi** on the Settings page, or:

```bash
uv run tools/site_settings.py deploy --dry-run      # only say what would be copied
uv run tools/site_settings.py deploy --restart      # copy it, and restart the board
uv run tools/site_settings.py status                # is it running, and its log
```

It copies the repo with your own files (`sheets.json`, `sprites.json`, `games.json`, `tuning.json`) and the sprite sheets.
It leaves behind:

- what the board doesn't need: the level maps and backgrounds, and the overworld and NPC sheets
- what's each machine's own: `config.json`, `.env`, `.venv`. The Settings page has a box to send `config.json` too

**If your sheets are outside the repo** (`sprites_dir`), they aren't copied. Copy that folder to the Pi yourself, with the
images the build put in it, and set `sprites_dir` in the Pi's own `config.json`.

### Letting it restart the board

Restarting the service needs root. The studio never asks for a password, so allow that one command and nothing else. On the Pi,
`sudo visudo -f /etc/sudoers.d/spriteboard`:

```
pi ALL=(root) NOPASSWD: /usr/bin/systemctl restart spriteboard
```

Change `pi` and `spriteboard` to your user and service. Without this you can still deploy, and restart it yourself.

## The studio on the Pi

You can run the studio there too, and change things from any browser on your network with no computer in between:

```bash
cd ~/spriteboard
.venv/bin/python studio.py --host 0.0.0.0
```

Then open `http://raspberrypi.local:8890`. Set a `STUDIO_TOKEN` in the Pi's `.env` first, or you can only look
([SETTINGS.md](SETTINGS.md#who-can-change-things)). What you save is for the Pi's own copy. **Restart the board** to see it on the
panel: there's a button on the Settings page, once you've [let it](#letting-it-restart-the-board). The Live tab is a board
of its own in your browser, so it doesn't disturb the panel.

Three things to know:

- **Don't change things in both places.** Deploying from your computer replaces the Pi's `mario.json`, `sprites.json` and the
  rest with your computer's. Pick one of the two to work on.
- **Building scenes there is slow, and needs memory.** It takes about 25 minutes on a Pi 4, and about 1 GB, likely too much for a
  smaller Pi. You'd also have to copy the level maps over yourself. Build on a computer if you have one.
- **It takes memory** next to the board: about 140 MB each.

## Sharing the panel

Only one program can drive the panel at a time. If another one uses it too, add `Conflicts=<its service>` to the `[Unit]`
section of the board's service, so starting either stops the other.
