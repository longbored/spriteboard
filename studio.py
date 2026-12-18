#!/usr/bin/env python3
"""Sprite Board Studio: a local web app for watching and steering the board.

    .venv/bin/python studio.py                  # then open http://localhost:8890
    .venv/bin/python studio.py --config config.preview.json

The Live tab shows the panel as the Pi draws it, with controls to pause, step,
slow down or fast-forward, jump to any scene, send in an enemy, and set the
time. The Scenes tab is the scene picker
(tools/scene_picker.py, served here under /scenes/); what it saves and builds
shows in Live when you go back to it. The Sprites tab places each character's
and enemy's frames on its sheet (tools/sprite_picker.py), and can send what
you're working on into Live to watch it. The Sheets tab says which of your files is
which sheet, and the Moves tab tunes how each game moves (tools/tuning_editor.py).
The home page (/) has a card for each, and a small panel playing.

The engine only runs when the page asks for frames: the page asks for a short
batch at a time and plays them out on its own clock, so the picture keeps the
board's real pace whatever the connection does, and pausing the page pauses
the board. Each frame is a fixed step of game time (1/20 s, the panel's rate).

The Live tab's Tour goes through every scene (or every enemy) in turn, sending an enemy
into each, and audits each the way tools/check_scenes.py does; its results are at
/api/tour, and "show his reasoning" lists what the hero decided, from Hero.notes.
"""

from pathlib import Path

from spriteboard import panel

if __name__ == "__main__":  # (the display's size, before anything takes it: panel.py)
    panel.from_args(Path(__file__).resolve().parent / "config.json")

from studio.server import main

if __name__ == "__main__":
    main(__doc__)
