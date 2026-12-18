"""The clock's digits: our own, 3x5 and 5x7, and each game's, cut from its font sheet."""

GLYPHS = {
    "0": [".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
    "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
    "5": ["#####", "#....", "####.", "....#", "....#", "#...#", ".###."],
    "6": ["..##.", ".#...", "#....", "####.", "#...#", "#...#", ".###."],
    "7": ["#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."],
    "8": [".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."],
    "9": [".###.", "#...#", "#...#", ".####", "....#", "...#.", ".##.."],
    ":": [".", "#", "#", ".", "#", "#", "."],
    " ": [".", ".", ".", ".", ".", ".", "."],  # colon's blink-off state
}
HEIGHT = 7


def text_width(text):
    return sum(len(GLYPHS[c][0]) for c in text) + len(text) - 1


def draw_text(img, text, x, y, color, outline=None):
    """Draw text with its top-left at (x, y); an outline color adds a 1px border."""
    px = img.load()
    w, h = img.size
    on = []
    cx = x
    for ch in text:
        glyph = GLYPHS[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "#":
                    on.append((cx + gx, y + gy))
        cx += len(glyph[0]) + 1
    if outline:
        lit = set(on)
        for ox, oy in on:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    p = (ox + dx, oy + dy)
                    if p not in lit and 0 <= p[0] < w and 0 <= p[1] < h:
                        px[p] = outline
    for p in on:
        if 0 <= p[0] < w and 0 <= p[1] < h:
            px[p] = color


TINY = {  # 3x5 digits: the small clock and score pop-ups
    "0": ["###", "#.#", "#.#", "#.#", "###"],
    "1": [".#.", "##.", ".#.", ".#.", "###"],
    "2": ["###", "..#", "###", "#..", "###"],
    "3": ["###", "..#", ".##", "..#", "###"],
    "4": ["#.#", "#.#", "###", "..#", "..#"],
    "5": ["###", "#..", "###", "..#", "###"],
    "6": ["###", "#..", "###", "#.#", "###"],
    "7": ["###", "..#", ".#.", ".#.", ".#."],
    "8": ["###", "#.#", "###", "#.#", "###"],
    "9": ["###", "#.#", "###", "..#", "###"],
    ":": [".", "#", ".", "#", "."],
    " ": [".", ".", ".", ".", "."],
    "-": ["..", "..", "##", "..", ".."],
}
TINY_HEIGHT = 5

# The games' own digits, for the clock in that game's scenes, aren't here: they're cut
# from each game's font sheet ("digits" in mario.json's "games") when its scenes load,
# with add_hud. Without the sheet the clock keeps its own digits (TINY or GLYPHS).
# HUD: {game: (glyphs, height, outlined)}, glyphs as above ("#" lit), and OUTLINED:
# {game: {digit: rows}}, the digits as the sheets draw them, outline and all ("#" fill,
# "x" their own black outline, one px round the fill), which the clock draws rather than
# its own outline, which would round off corners the games leave square.
HUD = {}
OUTLINED = {}
HUD_WHITE = {}  # ...in the white each sheet draws them in, day and night, as the games do

# What the fonts don't have (no colon in SMB1's or SMB3's, and SMW's reaches a row
# above and below its digits): our own, sized to each game's digits
HUD_EXTRAS = {
    5: {
        ":": ["..", "##", "..", "##", ".."],
        " ": ["..", "..", "..", "..", ".."],
        "-": ["...", "...", "###", "...", "..."],
    },
    7: {
        ":": ["..", "##", "##", "..", "##", "##", ".."],
        " ": ["..", "..", "..", "..", "..", "..", ".."],
        "-": ["....", "....", "....", "####", "....", "....", "...."],
    },
}


def add_hud(game, cells, fill, outline=None):
    """A game's digits for the clock (game: "smw", "smb1"...), from cells
    {digit: RGBA image}: each digit's fill color lit, in a one px ring of its
    outline color if the font has one (outline), else just the lit pixels."""
    glyphs, drawn = {}, {}
    fill, outline = tuple(fill), tuple(outline) if outline else None
    for d, img in cells.items():
        px = img.convert("RGB").load()
        w, h = img.size
        rows = [
            "".join(
                "#" if px[x, y] == fill else "x" if px[x, y] == outline else "." for x in range(w)
            )
            for y in range(h)
        ]
        if outline:
            drawn[d] = rows
            rows = [r[1:-1].replace("x", ".") for r in rows[1:-1]]
        glyphs[d] = rows
    height = len(next(iter(glyphs.values())))
    HUD[game] = ({**HUD_EXTRAS.get(height, {}), **glyphs}, height, bool(outline))
    OUTLINED[game] = drawn
    HUD_WHITE[game] = fill


def _pixels(glyphs, text, x, y):
    on, cx = [], x
    for ch in text:
        glyph = glyphs[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "#":
                    on.append((cx + gx, y + gy))
        cx += len(glyph[0]) + 1
    return on


def tiny_width(text):
    return sum(len(TINY[c][0]) for c in text) + len(text) - 1


def hud_width(game, text):
    glyphs = HUD[game][0]
    return sum(len(glyphs[c][0]) for c in text) + len(text) - 1


def draw_hud(game, img, text, x, y, color, outline=None):
    """A game's own digits (HUD's key: smw, smb1, smb3), top-left at (x, y), in their
    own outline where the sheet gives one (OUTLINED), and none where the game has none
    (SMB1's), whatever outline is asked for."""
    glyphs, drawn = HUD[game][0], OUTLINED.get(game, {})
    if not outline or not HUD[game][2]:
        _plot(img, _pixels(glyphs, text, x, y), color, None)
        return
    fill, own, cx = [], [], x
    for ch in text:
        if ch in drawn:
            for gy, row in enumerate(drawn[ch]):
                for gx, bit in enumerate(row):
                    if bit == "x":
                        own.append((cx + gx - 1, y + gy - 1))
        else:
            fill_ch = _pixels(glyphs, ch, cx, y)
            lit = set(fill_ch)
            own += [
                (px + dx, py + dy)
                for px, py in fill_ch
                for dx in (-1, 0, 1)
                for dy in (-1, 0, 1)
                if (px + dx, py + dy) not in lit
            ]
        fill += _pixels(glyphs, ch, cx, y)
        cx += len(glyphs[ch][0]) + 1
    lit = set(fill)
    _plot(img, [p for p in own if p not in lit], outline, None)
    _plot(img, fill, color, None)


def draw_tiny(img, text, x, y, color, outline=None):
    """3x5 text with its top-left at (x, y); an outline color adds a 1px border."""
    _plot(img, _pixels(TINY, text, x, y), color, outline)


def _plot(img, on, color, outline):
    px = img.load()
    w, h = img.size
    if outline:
        lit = set(on)
        for ox, oy in on:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    p = (ox + dx, oy + dy)
                    if p not in lit and 0 <= p[0] < w and 0 <= p[1] < h:
                        px[p] = outline
    for p in on:
        if 0 <= p[0] < w and 0 <= p[1] < h:
            px[p] = color
