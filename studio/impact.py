"""The Moves and Sprites tabs' "what would it change?": tools/impact.py, run in a process of its
own, as it changes the tuning while it runs."""

import json
import os
import subprocess
import sys
import threading

from main import HERE


class Impact:
    """The one running; a new one stops the last. A change must first pass the check of the tab
    it's from: tuning_editor's (a game's value), sprite_picker's (an enemy's entry)."""

    def __init__(self, tuning_editor, sprite_picker):
        self.tuning_editor, self.sprite_picker = tuning_editor, sprite_picker
        self.lock = threading.Lock()
        self.proc, self.id, self.state = None, 0, {}

    def start(self, change):
        if "tune" in change:
            t = change["tune"]
            if t.get("value") is not None:
                t["value"] = self.tuning_editor._checked(t["game"], t["name"], t["value"])
        elif "enemy" in change:
            self.sprite_picker._check("enemy", change["enemy"]["name"], change["enemy"]["spec"])
        else:
            raise ValueError("a change is a game's value (tune) or an enemy's entry (enemy)")
        with self.lock:
            if self.proc and self.proc.poll() is None:
                self.proc.kill()
            self.id += 1
            self.state = {"id": self.id, "done": 0, "of": 0, "report": None, "error": None}
            self.proc = subprocess.Popen(
                [sys.executable, str(HERE / "tools" / "impact.py")],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env={**os.environ, "PYTHONHASHSEED": "0"},
            )
            threading.Thread(
                target=self._follow, args=(self.proc, self.id, json.dumps(change)), daemon=True
            ).start()
            return self.id

    def _follow(self, proc, my, change):
        try:
            proc.stdin.write(change)
            proc.stdin.close()
        except OSError:
            pass
        for line in proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            with self.lock:
                if self.id == my:
                    self.state.update(msg)
        err = proc.stderr.read().strip().splitlines()
        proc.wait()
        with self.lock:
            if self.id == my and self.state.get("report") is None:
                self.state["error"] = err[-1] if err else "it stopped"

    def get(self):
        with self.lock:
            return dict(self.state)
