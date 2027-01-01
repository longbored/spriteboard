"""Which scene comes next: a shuffled run through them all, remembered across
restarts, or in order."""

import json
import logging
import random
from pathlib import Path

log = logging.getLogger("spriteboard")


class Playlist:
    """Scenes are (level, stage) indexes."""

    def __init__(self, levels, shuffle=True, file=None):
        """file: where to keep the shuffled run, so a restart carries on with it."""
        self.levels, self.shuffle = levels, shuffle
        self.file = Path(file) if file else None
        self.scenes = [(li, si) for li, lv in enumerate(levels) for si in range(len(lv.stages))]
        self.left = []  # this run's scenes still to come, drawn from the end
        self.seen = set()
        self.warned = False
        self._load()

    def first(self):
        """The scene to start with."""
        return self._draw(self.scenes[0]) if self.shuffle else self.scenes[0]

    def next(self, here):
        """The scene to go on to from this one."""
        if self.shuffle:
            return self._draw(here)
        return self.scenes[(self.scenes.index(here) + 1) % len(self.scenes)]

    def _draw(self, here):
        """No scene comes round again until all the others have been."""
        if not self.left:
            self.left = list(self.scenes)
            random.shuffle(self.left)
            # no scene twice in a row across runs
            if len(self.left) > 1 and self.left[-1] == here:
                self.left[-1], self.left[0] = self.left[0], self.left[-1]
            self.seen = set()
        scene = self.left.pop()
        self.seen.add(scene)
        self._save()
        return scene

    def _key(self, scene):
        """What the file knows it by: the levels may have changed by the next start."""
        li, si = scene
        return self.levels[li].stages[si].key

    def _load(self):
        """Carry on with the saved run: gone scenes dropped, new ones slipped in."""
        if not self.file:
            return
        scenes = {self._key(scene): scene for scene in self.scenes}
        try:
            saved = json.loads(self.file.read_text())
            left = [scenes[tuple(k)] for k in saved["left"] if tuple(k) in scenes]
            seen = {scenes[tuple(k)] for k in saved["seen"] if tuple(k) in scenes}
        except (OSError, ValueError, KeyError, TypeError):
            return  # none yet, or no good: a fresh shuffle
        for new in set(scenes.values()) - set(left) - seen:
            left.insert(random.randint(0, len(left)), new)
        self.left, self.seen = left, seen

    def _save(self):
        if not self.file:
            return
        run = {
            "left": [self._key(scene) for scene in self.left],
            "seen": [self._key(scene) for scene in self.seen],
        }
        tmp = self.file.with_name(self.file.name + ".tmp")
        try:
            tmp.write_text(json.dumps(run))
            tmp.replace(self.file)
        except OSError as e:  # only means a restart reshuffles
            if not self.warned:
                log.warning("can't keep the place in the shuffle: %s", e)
            self.warned = True
