"""The studio's previews put an SMW background where the build does (web/smw-background.js and
tools/smw.py), the tall rooms' that move with the camera too."""

import json
import shutil
import subprocess

import pytest

from spriteboard.config import ROOT
from spriteboard.mario.levels import LevelCatalog

SCRIPT = """
globalThis.window = globalThis;
require(process.argv[1]);
const { place, tallSpan } = window.studioBackground;
const { backgrounds, spots } = JSON.parse(require("fs").readFileSync(0, "utf8"));
console.log(JSON.stringify(spots.map((s) => {
  const bg = backgrounds[s.bg], span = tallSpan(bg, s.w, 0, s.h, s.repeat);
  return [span, place(bg, s.x, s.top, { span, shift: s.shift, bgY: s.bg_y })];
})));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_previews_put_every_background_where_the_build_does():
    pytest.importorskip("numpy")
    from tools import smw

    backgrounds, spots, built = smw.backgrounds(), [], []
    for sheet, have in LevelCatalog().sheets.items():
        if not sheet.startswith("smw/stages/") or not have.get("size"):
            continue
        (w, h), repeat = have["size"], have.get("bg_repeat")
        bg, shift = have.get("background") or "S00", have.get("bg_shift") or [0, 0]
        span = smw.tall_span(backgrounds[bg], 0, w, h, repeat)
        bg_y = smw.LEVELS.get(sheet, {}).get("bg_y", 0)
        for top in range(0, max(h - 31, 1), 8):
            spots.append(
                {"bg": bg, "w": w, "h": h, "repeat": repeat, "shift": shift, "bg_y": bg_y}
                | {"x": 48, "top": top}
            )
            level = {"sheet": sheet, "bg_shift": shift}
            built.append([span, smw.window(level, 48, top, backgrounds[bg], span)])
    said = subprocess.run(
        ["node", "-e", SCRIPT, str(ROOT / "studio" / "web" / "smw-background.js")],
        input=json.dumps({"backgrounds": backgrounds, "spots": spots}),
        capture_output=True,
        text=True,
        check=True,
    )
    assert any(
        span and "row" not in backgrounds[s["bg"]]
        for s, (span, _) in zip(spots, built, strict=True)
    )
    assert any(
        span and "row" in backgrounds[s["bg"]] for s, (span, _) in zip(spots, built, strict=True)
    )
    assert json.loads(said.stdout) == built
