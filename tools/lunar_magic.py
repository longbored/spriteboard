"""Read a Lunar Magic "export all levels" folder (one PNG per level, named by the
game's level number: 105.png is Yoshi's Island 1) and work out, for each of our
SMW stage sheets, which level it is, which background the game really draws
behind it and the level's sky color. Writes tools/smw_levels.json, which
smw.py uses for each stage's first-guess background and sky.

    .venv/bin/python tools/lunar_magic.py "/path/to/SMW Lunar Magic Data/Exported"
    .venv/bin/python tools/lunar_magic.py --levels "/path/to/SMW Lunar Magic Data/Levels"

The second adds each stage's enemies, where the game places them, from Lunar
Magic's saved levels ("a 105.mwl"...): "enemies_at" [[x, y, sprite number], ...]
in pixels on the stage sheet (smw.ENEMIES names them). It needs the table from
the first, for the level numbers.

The exports are whole levels as the game draws them, stage over background,
without sprites. Their colors are the SNES's 5-bit ones stretched to 0-255
(206 where the ripped sheets have 200), so both are compared on their top 5 bits.
A stage whose background isn't one of the sheet's panels (some castles and
sub-areas draw theirs on the stage's own layer) gets no "background" here.
Those in smw_levels.json now were filled in from the level headers in SMWDisX, so running this
again loses them.
"""

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from spriteboard.sheets import open_sheet
from tools import smw, stages

ROOT = Path(__file__).resolve().parent.parent
SPRITES = ROOT / "spriteboard" / "sprites"
OUT = Path(__file__).with_name("smw_levels.json")
SURE = 0.9  # below this the background match is a guess: leave it out
STEP = 3  # compare every 3rd pixel each way: plenty, and 9x quicker


def five_bit(a):
    return a & 0xF8


def find_level(stage, alpha, exports):
    """The export whose pixels agree with the stage's own: (level, share agreeing)."""
    best = (None, 0.0)
    for num, e in exports.items():
        if e.shape[:2] != stage.shape[:2]:
            continue
        a = alpha[::STEP, ::STEP]
        if not a.any():
            continue
        share = (e[::STEP, ::STEP][a] == stage[::STEP, ::STEP][a]).all(1).mean()
        if share > best[1]:
            best = (num, float(share))
    return best


def find_background(export, hole, panels):
    """The background panel (and frame, and rows down) that, repeated every 512 px
    across, matches what shows through the stage's holes. Placeholder pixels
    match anything (they're the sky); a panel that is nearly all placeholder
    can't win on that alone."""
    H, W = hole.shape
    best = (0.0, None, 0, 0)
    for bid, frames in panels.items():
        for f, p in enumerate(frames):
            ph = p.shape[0]
            for oy in range(0, max(1, H - ph + 1), 16):
                hh = min(ph, H - oy)
                reg = hole[oy : oy + hh : STEP, ::STEP]
                if not reg.any():
                    continue
                tile = np.tile(p[:hh], (1, W // p.shape[1] + 1, 1))[::STEP, :W:STEP]
                ex, tp = export[oy : oy + hh : STEP, ::STEP][reg], tile[reg]
                sky = (tp == smw.PLACEHOLDER).all(1)
                score = ((ex == tp).all(1) | sky).mean() * min(1.0, (~sky).mean() * 5)
                if score > best[0]:
                    best = (float(score), bid, f, oy)
    return best


def main(folder):
    folder = Path(folder)
    exports = {
        p.stem: five_bit(np.asarray(Image.open(p).convert("RGB")))
        for p in sorted(folder.glob("*.png"))
    }
    bgs = smw.backgrounds()
    sheets = {}
    panels = {}
    for bid, bg in bgs.items():
        sheets.setdefault(bg["sheet"], np.asarray(open_sheet(bg["sheet"]).convert("RGB")))
        panels[bid] = [sheets[bg["sheet"]][y : y + h, x : x + w] for x, y, w, h in bg["frames"]]
    out = {}
    for sheet, world, title in stages.stage_files("SMW"):
        rgba = np.asarray(open_sheet(sheet).convert("RGBA"))
        alpha = rgba[..., 3] > 0
        level, share = find_level(rgba[..., :3], alpha, exports)
        entry = {"title": f"{world} - {title}", "level": level, "match": round(share, 2)}
        if level and share >= 0.4:
            export, hole = exports[level], ~alpha
            score, bid, f, oy = find_background(export, hole, panels)
            if bid and score >= SURE:
                entry["background"] = bid
                if oy:  # how far down the level the game puts the background
                    entry["bg_y"] = oy
                # the sky: what the export shows where the panel has its placeholder
                p = panels[bid][f]
                H, W = hole.shape
                hh = min(p.shape[0], H - oy)
                tile = np.tile(p[:hh], (1, W // p.shape[1] + 1, 1))[:, :W]
                spots = hole[oy : oy + hh] & (tile == smw.PLACEHOLDER).all(2)
                if spots.any():
                    entry["sky"] = [
                        int(c)
                        for c in Counter(map(tuple, export[oy : oy + hh][spots])).most_common(1)[0][
                            0
                        ]
                    ]
            entry["bg_match"] = round(score, 2)
        out[sheet] = entry
        print(
            f"{level or '---':>4} {entry.get('background', '?'):>4} {entry.get('bg_match', 0):.2f}  {entry['title']}"
        )
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(
        f"{sum('background' in e for e in out.values())} of {len(out)} stages have their background; wrote {OUT}"
    )


def add_enemies(folder):
    folder = Path(folder)
    table = json.loads(OUT.read_text())
    seen = Counter()
    for sheet, entry in table.items():
        f = folder / f"a {entry.get('level')}.mwl"
        if not entry.get("level") or entry["match"] < 0.4 or not f.exists():
            entry.pop("enemies_at", None)
            continue
        vertical = open_sheet(sheet).height > 432
        entry["enemies_at"] = [
            s for s in smw.level_sprites(f.read_bytes(), vertical) if s[2] in smw.ENEMIES
        ]
        seen.update({smw.ENEMIES[s[2]] for s in entry["enemies_at"]})
    OUT.write_text(json.dumps(table, indent=1) + "\n")
    print("Enemies by how many stages have them:")
    for name, n in seen.most_common():
        print(f"{n:4}  {name}")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--levels":
        add_enemies(sys.argv[2])
    elif len(sys.argv) == 2:
        main(sys.argv[1])
    else:
        sys.exit(__doc__)
