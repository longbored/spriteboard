"""The docs' links lead somewhere, and what docs/ARCHITECTURE.md and SETUP.md say the board needs is all it does."""

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
BOARD = [ROOT / "main.py", *sorted((ROOT / "spriteboard").rglob("*.py"))]


def prose(path):
    """A doc without its code blocks."""
    return re.sub(r"^ *```.*?^ *```", "", path.read_text(), flags=re.S | re.M)


def anchors(path):
    """The anchors GitHub gives a doc's headings."""
    heads = re.findall(r"^#+ (.+)$", prose(path), flags=re.M)
    return {re.sub(r"[^\w\- ]", "", h.lower()).strip().replace(" ", "-") for h in heads}


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_links_lead_somewhere(doc):
    bad = []
    for link in re.findall(r"\]\(([^)\s]+)\)", prose(doc)):
        if "://" in link:
            continue
        name, _, anchor = link.partition("#")
        to = (doc.parent / name).resolve() if name else doc
        if not to.exists() or (anchor and anchor not in anchors(to)):
            bad.append(link)
    assert not bad


def test_the_board_imports_nothing_of_the_studio_or_tools():
    others = {"studio", "tools"} | {p.stem for p in (ROOT / "tools").glob("*.py")}
    bad = []
    for path in BOARD:
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                names = [node.module]
            else:
                continue
            bad += [f"{path.name}: {n}" for n in names if n.split(".")[0] in others]
    assert not bad


def test_the_board_needs_only_pillow():
    """What docs/SETUP.md has you install on the Pi."""
    code = (
        "import sys\n"
        "sys.modules['numpy'] = None\n"
        "import main, spriteboard.mario\n"
        "from PIL import Image\n"
        "from spriteboard.sheets import recolor\n"
        "img = Image.new('RGBA', (2, 1), (80, 0, 0, 255))\n"
        "img.putpixel((1, 0), (80, 0, 1, 0))\n"
        "out = recolor(img, [[[80, 0, 0], [0, 80, 32]], [[0, 80, 32], [9, 9, 9]]])\n"
        "assert out.getpixel((0, 0)) == (0, 80, 32, 255)\n"
        "assert out.getpixel((1, 0)) == (80, 0, 1, 0)\n"
    )
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=True)
