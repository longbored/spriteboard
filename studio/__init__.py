"""The studio: its server, and its pages (web/)."""

import sys
from pathlib import Path

# the code behind most of its tabs is in tools/ (game_editor.py, sprite_picker.py...)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
