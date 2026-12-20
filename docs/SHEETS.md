# Sprite sheets

Getting the images the board needs, and telling it where they are.

The [quick start](../README.md#quick-start) has three to begin with. They aren't in the repo. Download them in a browser from The Spriters Resource (the site doesn't take scripts), or
anywhere else that has the same sheets:
[Super Mario Bros.](https://www.spriters-resource.com/nes/supermariobros/),
[Super Mario Bros. 3](https://www.spriters-resource.com/nes/supermariobros3/),
[Super Mario World](https://www.spriters-resource.com/snes/smarioworld/).

## Which ones to get

Any of them: the board uses what it finds and leaves out the rest. An enemy without its sheet never turns up, and a
level whose enemies are all missing borrows some from another.

**SMB1 and SMB3** take three images each: the heroes, the enemies and the tileset. That's nearly every scene, as the repo
says which tiles each is made of. SMB1's are in the [quick start](../README.md#quick-start). SMB3's are:

- [Mario & Luigi](https://www.spriters-resource.com/nes/supermariobros3/asset/4230/)
- [Enemies](https://www.spriters-resource.com/nes/supermariobros3/asset/25685/)
- [Stage Tiles](https://www.spriters-resource.com/nes/supermariobros3/asset/81122/)

Their level maps are only for changing the scenes, and for the few with a tile that isn't on the tileset. Get SMB3's
from [Super Mario Bros 3 Level Maps](https://longboredsurfer.com/blog/super-mario-bros-3-level-maps), not The Spriters Resource:
it's one zip with every map the scenes were picked on. Unzip it into `spriteboard/sprites/`, and they're all found.

**SMW** takes its level maps too, as its scenes are put together on your computer. The least is a level's map, Mario's sheet, and the
Goomba and Bob-omb sheet.

With less than a scene, a hero and an enemy, the board shows only the clock.

To see what's missing and what each would add, open the studio's **Sheets** tab, or run:

```bash
.venv/bin/python tools/sheets.py status          # --all for every sheet
.venv/bin/python tools/sheets.py open SMW        # the game's page, in your browser
```

## Where to put them

Anywhere in `spriteboard/sprites/`; a folder for each game keeps them tidy. To keep them somewhere else, set
`sprites_dir` ([SETTINGS.md](SETTINGS.md)).

The board knows each sheet by an ID, like `smw/characters/mario`. There are two ways to say which image that is:

- **Name it as the repo does.** `sheets.example.json` has a file for every ID, with the names The Spriters Resource gives
  them. An image with that name is found by itself, in any folder. Deploying leaves out folders called `Stages/` and
  `Backgrounds/`, which the Pi doesn't need, so keep maps in those.
- **Name it what you like**, and choose it for its sheet in the Sheets tab. That's saved in your own `sheets.json`:

  ```json
  {"sheets": {"smw/characters/mario": "SMW/downloads/hero.png"}}
  ```

Then, if you added level maps, [build the scenes](BUILDING.md).

## If a map is another version

Some of SMB3's maps on The Spriters Resource, like those of Worlds 1 and 2, have other sizes or colors than the ones
these scenes were picked on. The board tells by the size and the sky's color. It keeps the scenes the repo has, and
doesn't cut or build any from that map. With the zip's maps there too, it uses those.

The gray on SMB3's maps is where there's no room. A taller panel shows the sky there.

## A sheet laid out another way

If your sheet isn't the one the repo was made from (Luigi on a sheet of his own, another site's rip), its frames are
in other places. The Sprites tab moves them, and saves what you changed to `sprites.json`. By hand, it looks like this:

```json
{"sprites": {
  "smb1_luigi": {"sheet": "smb1/characters/luigi", "frames": {"stand": [0, 0], "walk": [[16, 0], [32, 0]]}},
  "smw_luigi": {"recolor": [[[80, 0, 0], [0, 80, 32]]]}
}}
```

Each key you give replaces the repo's for that sprite; the rest stay. `recolor` swaps colors, `[from, to]`: SMW's Luigi is
Mario's sheet in Luigi's colors. A hero or an enemy goes by its name, and an effect by its game and what it is (`SMW splash`). A new sheet ID, like
`smb1/characters/luigi` here, needs its image in `sheets.json`.

## Adding a hero or an enemy of your own

In the Sprites tab, **New character** or **New enemy**. You need a sheet with its frames, and:

- **a hero** has to have a `stand` frame. The rest (`walk`, `jump`, `swim`...) are up to you.
- **an enemy** needs its frames and a behavior to borrow. Then put it in a group of levels in the Games tab, or it
  never turns up. One that moves in a new way needs code: see
  [DEVELOPING.md](DEVELOPING.md#adding-an-enemy).

Sprites up to 16 pixels tall fit best on a 64×32 panel, where the clock has the top 8 rows.
