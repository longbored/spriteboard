"""The repo's folder and its config file: what every program here starts from. (It loads nothing
that takes the panel's size, so it can come before panel.from_args.)"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config.json"


def load_config(path=CONFIG):
    path = Path(path)
    return json.loads(path.read_text()) if path.exists() else {}
