# Sprite Board

A Mario clock for an RGB LED panel (64×32 or bigger) and a Raspberry Pi.

Mario or Luigi wanders through scenes from *Super Mario Bros.*, *Super Mario
Bros. 3* and *Super Mario World*, dealing with whatever comes along. The clock
in the corner turns over when he lands on something, so he times a stomp to the
minute.

- **Enemies from all three games** (12 kinds from SMB1, 33 from SMB3, 65 from SMW),
  moving the way they do in each
- **A studio** in your browser to watch the board, cut new scenes, place sprites,
  tune how things move, and deploy to the Pi
- **No panel needed to try it**: it runs on your computer too

## Try it

You need Python 3.11 or newer, and the games' sprite sheets. **The sheets aren't
included**: download them from The Spriters Resource
([SMB](https://www.spriters-resource.com/nes/supermariobros/),
[SMB3](https://www.spriters-resource.com/nes/supermariobros3/),
[SMW](https://www.spriters-resource.com/snes/smarioworld/)). You don't need them
all: the board uses what it finds and leaves out the rest. One level's map, Mario's
sheet and an enemy's sheet from the same game make a first scene.

In a copy of this repo:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python studio.py
```

1. Put the images you download in `spriteboard/sprites/SMB1/`, `SMB3/` and `SMW/`
   (make the folders). Any names and subfolders will do.
2. Open <http://localhost:8890>. The **Sheets** tab shows which images are missing
   and lets you pick a file for each. Ones named and filed as in `sheets.example.json`
   are found by themselves.
3. With a game's level maps and tilesets in place, press **Build scenes** in the
   **Scenes** tab. Scenes show without it, cut from the maps, but a panel's Pi needs them built.

[More about sheets](docs/SHEETS.md).

## Put it on a panel

You need a Raspberry Pi (3, 4 or Zero 2 W), a 64×32 HUB75 panel, an Adafruit RGB
Matrix HAT or Bonnet (or direct wiring), and a 5 V supply big enough for the
panel.

[Settings and the Pi](docs/SETUP.md) covers the driver, the service that starts
the board at boot, and deploying from the studio.

## Settings

Everything is optional. Change it on the studio's Settings page (the gear), or
copy `config.example.json` to `config.json`:

| Key | What it does |
|---|---|
| `timezone` | The clock's time zone, e.g. `"Europe/London"` |
| `games` | Which games to show: `"SMB1"`, `"SMB3"`, `"SMW"` |
| `cast` | Which characters walk in SMB1's scenes |
| `clock` | Its size and corner |
| `dark` | Hours to turn the panel off, e.g. `["23:00", "06:30"]` |
| `panel` | Wiring, GPIO slowdown and brightness |
| `sprites_dir` | Where your sheets are, if not in `spriteboard/sprites/` |

## More

- [The studio](docs/STUDIO.md): each tab, and cutting new scenes
- [How it follows the games](docs/BEHAVIOR.md): what everything does, and the numbers behind it
- [Working on the code](docs/DEVELOPING.md): how it's laid out, adding enemies, checking a change

---

The code is under the [MIT license](LICENSE). That covers this project's own code only,
not the games, their characters, art or levels.

An unofficial fan project, not affiliated with or endorsed by Nintendo. Mario and
the games belong to Nintendo.
