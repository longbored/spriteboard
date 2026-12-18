#!/usr/bin/env python3
"""Sprite Board Studio: a local web app for watching and steering the board.

    .venv/bin/python studio.py                  # then open http://localhost:8890
    .venv/bin/python studio.py --config config.preview.json

The Live tab shows the panel as the Pi draws it, with controls to pause, step, slow down or
fast-forward, jump to any scene, send in an enemy, and set the time. The other tabs change
what it shows (docs/STUDIO.md; their code is in studio/tabs/).

The engine only runs when the page asks for frames, a short batch at a time, which it plays
on its own clock: pausing the page pauses the board. Each frame is a fixed step of game time
(1/20 s, the panel's rate).

The Live tab's Tour goes through every scene (or every enemy) in turn, sending an enemy into
each, and audits each the way tools/check_scenes.py does; its results are at /api/tour.
"""

from pathlib import Path

from spriteboard import panel

if __name__ == "__main__":  # the display's size, before anything takes it
    panel.from_args(Path(__file__).resolve().parent / "config.json")

from studio.server import main

if __name__ == "__main__":
    main(__doc__)
