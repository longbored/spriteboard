"""The scene picker on its own, outside the studio (where it's the Scenes tab):
studio/tabs/scenes.py, which says what it does.

    .venv/bin/python tools/scene_picker.py        # then open http://localhost:8765
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from studio.tabs.scenes import main

if __name__ == "__main__":
    main()
