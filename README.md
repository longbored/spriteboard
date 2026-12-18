# Sprite Board

A Mario clock for an RGB LED panel (64×32 or bigger) and a Raspberry Pi.

![Mario lands on a Koopa as the clock turns from 3:09 to 3:10, drawn as the LED panel shows it](sample_scene.gif)

Mario or Luigi wanders through scenes from *Super Mario Bros.*, *Super Mario
Bros. 3* and *Super Mario World*, dealing with whatever comes along. The clock
in the corner turns over when he lands on something, so he times a stomp to the
minute.

It's two programs in one repo:

- **The board** is what you see: the scenes, Mario, the enemies and the clock. It runs on the Pi.
- **The studio** is how you change it: a web app on your computer to watch the board, pick scenes, place
  sprites, tune how things move, and send it all to the Pi.

It has 12 kinds of enemy from SMB1, 33 from SMB3 and 65 from SMW, moving the way they do in each. You don't
need a panel to try it. [How it fits together](docs/ARCHITECTURE.md) has the whole picture.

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
   **Scenes** tab. On your computer this is optional: without it, scenes are cut straight
   from the maps. The Pi doesn't get the maps, so build before you deploy.

[More about sheets](docs/SHEETS.md).

To see the board without the studio, run `.venv/bin/python main.py` and open <http://localhost:8888>. With no
sheets yet, it shows only the clock.

## Put it on a panel

You need a Raspberry Pi (3, 4 or Zero 2 W), a HUB75 LED panel (64×32 or bigger), an Adafruit RGB Matrix HAT or
Bonnet (or direct wiring), and a 5 V supply big enough for the panel. [Putting it on a panel](docs/SETUP.md) goes
through it.

## More

**Using it**

- [The studio](docs/STUDIO.md): what each tab does
- [Sprite sheets](docs/SHEETS.md): which images to get, and where they go
- [Putting it on a panel](docs/SETUP.md): the Pi, the service, deploying
- [Settings](docs/SETTINGS.md): the clock, which games, the display's size, hours to turn it off

**Understanding or changing it**

- [How it fits together](docs/ARCHITECTURE.md): the board, the studio, and the files between them. Start here
- [How it follows the games](docs/BEHAVIOR.md): what Mario and the scenes do, and the numbers behind it
- [Working on the code](docs/DEVELOPING.md): how it's laid out, adding enemies, checking a change
- [The data files](docs/DATA.md) and [how scenes are built](docs/BUILDING.md), for reference
- [What's next](docs/ROADMAP.md): what it doesn't do yet

---

The code is under the [MIT license](LICENSE). That covers this project's own code only,
not the games, their characters, art or levels.

An unofficial fan project, not affiliated with or endorsed by Nintendo. Mario and
the games belong to Nintendo.
