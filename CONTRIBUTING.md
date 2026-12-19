# Contributing

**Never attach or commit sprite sheets, level maps or ROMs**, in an issue or a pull request. The games' art belongs to
Nintendo, and git is set to ignore PNGs in `spriteboard/sprites/`. A screenshot or a short clip of the board is fine.

## Reporting a bug

Open an issue with:

- what you saw, and what you expected. For something Mario or an enemy did, give the game, the level and the enemy; the
  studio's Live tab shows them
- your display's size, and whether it's on a Pi or in the browser
- what the board printed (on a Pi, `journalctl -u spriteboard -n 50`)

Leave out your `.env`, which can have your studio's token in it.

## Sending a change

[Working on the code](docs/DEVELOPING.md) says where things are. Before you open a pull request:

```bash
.venv/bin/ruff format .
.venv/bin/ruff check .
.venv/bin/pytest
```

These need no sprite sheets, and GitHub runs them too. If you change how something moves, say where the number came from:
the games' own code is best, though looking right on the panel matters more than being exact.
