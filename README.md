# Sprite Board

A Mario clock for an RGB LED panel (64×32 or bigger) and a Raspberry Pi.

![Mario lands on a Koopa as the clock turns from 3:09 to 3:10, drawn as the LED panel shows it](sample_scene.gif)

Mario or Luigi wanders through scenes from *Super Mario Bros.*, *Super Mario
Bros. 3* and *Super Mario World*, dealing with whatever comes along. The
clock pops out of whatever he lands on, and he times a stomp to the minute.

It's two programs in one repo:

- **The board** is what you see: the scenes, Mario, the enemies and the clock. It runs on the Pi.
- **The studio** is how you change it: a web app on your computer to watch the board, pick scenes, place
  sprites, tune how things move, and send it all to the Pi.

It has 12 kinds of enemy from SMB1, 34 from SMB3 and 65 from SMW, moving the way they do in each. You don't
need a panel to try it. [How it fits together](docs/ARCHITECTURE.md) has the whole picture.

## Quick start

You need Python 3.11 or newer. No panel and no Pi: it plays in your browser.

**1. Get it running.** This takes a minute or so:

```bash
git clone https://github.com/longbored/spriteboard.git
cd spriteboard
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python main.py
```

Open <http://localhost:8888>. You have a clock, and nothing else yet: the games' art **isn't included**.

While it runs, anyone on the same network can watch it too, at your computer's address and port 8888.

**2. Add Mario.** Download these three images from The Spriters Resource and put them in `spriteboard/sprites/`:

| Image | Its file name |
|---|---|
| [Mario & Luigi](https://www.spriters-resource.com/nes/supermariobros/asset/50365/) | `NES - Super Mario Bros. - Playable Characters - Mario & Luigi.png` |
| [Enemies & Bosses](https://www.spriters-resource.com/nes/supermariobros/asset/52570/) | `NES - Super Mario Bros. - Enemies & Bosses - Enemies & Bosses.png` |
| [Tileset](https://www.spriters-resource.com/nes/supermariobros/asset/52571/) | `NES - Super Mario Bros. - Miscellaneous - Tileset.png` |

They're found by those names, the ones they download with.

**3. Start it again.** Stop it with Ctrl+C and run `.venv/bin/python main.py`. Mario and Luigi take turns
walking through Super Mario Bros., stomping Goombas and Koopas to change the time.

## Then what

**Open the studio** to see every scene, send in enemies and change things: `.venv/bin/python studio.py`, then
<http://localhost:8890>.

**Add more of the games.** Each image you add brings more levels or enemies. The studio's **Sheets** tab shows what's
missing and what each one adds, and lets you pick a file that has another name. SMB3 takes three more images, and
its level maps are [one zip](https://longboredsurfer.com/blog/super-mario-bros-3-level-maps) if you want to change its
scenes; SMW takes its level maps too ([which images to get](docs/SHEETS.md)).

**Build the scenes** if you add SMW, or change a scene: **Build scenes** in the **Scenes** tab, before you put it on a Pi.

## Put it on a panel

You need a Raspberry Pi, an [Adafruit RGB Matrix Bonnet](https://www.adafruit.com/product/3211), a 64×32 RGB LED panel and
a 5 V power supply for it. [Putting it on a panel](docs/SETUP.md) has the parts and the steps.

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
- [Contributing](CONTRIBUTING.md): reporting a bug, sending a change

## Thanks to

- [The Spriters Resource](https://www.spriters-resource.com/) and the people who ripped the sheets there
- The disassemblies the speeds, heights and timings come from: doppelganger's
  [smbdis](https://gist.github.com/1wErt3r/4048722) (SMB1), [captainsouthbird's](https://github.com/captainsouthbird/smb3)
  and [segaloco's](https://gitlab.com/segaloco/smb3) (SMB3), and [SMWDisX](https://github.com/IsoFrieze/SMWDisX) (SMW)
- Michael Nix's [SMB3-Foundry](https://github.com/mchlnix/SMB3-Foundry), which the SMB3 level maps were made with
- [rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix), which drives the panel, and
  [RGBMatrixEmulator](https://github.com/ty-porter/RGBMatrixEmulator), which shows it in a browser

---

This is a hobby project, shared as it is. Bug reports and changes are welcome, but replies may be slow, and not
everything will be fixed or added.

The code is under the [MIT license](LICENSE). That covers this project's own code only,
not the games, their characters, art or levels.

An unofficial fan project, not affiliated with or endorsed by Nintendo. Mario and
the games belong to Nintendo.
