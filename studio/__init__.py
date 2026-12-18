"""The studio: its server, and its pages (web/)."""

import sys
from pathlib import Path

# what the tabs share with the commands in tools/: smw.py, stages.py, sheets.py, site_settings.py
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
