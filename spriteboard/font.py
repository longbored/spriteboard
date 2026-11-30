"""A 5x7 pixel font for the clock (digits and colon only)."""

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
    " ": [".", ".", ".", ".", ".", ".", "."],   # colon's blink-off state
}
HEIGHT = 7


def text_width(text):
    return sum(len(GLYPHS[c][0]) for c in text) + len(text) - 1


def draw_text(img, text, x, y, colour, outline=None):
    """Draw text with its top-left at (x, y); an outline colour adds a 1px border."""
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
            px[p] = colour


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

SMW = {  # SMW's HUD digits (the white row of SMW/Miscellaneous/...Fonts.png), filled part only
    "0": [".####.", "##..##", "##..##", "##..##", ".####."],
    "1": ["###", ".##", ".##", ".##", ".##"],
    "2": [".####.", "##..##", "..###.", ".##...", "######"],
    "3": ["#####.", "....##", "..###.", "....##", "#####."],
    "4": ["..###.", ".#.##.", "#..##.", "######", "...##."],
    "5": ["#####.", "##....", "#####.", "....##", "#####."],
    "6": [".####.", "##....", "#####.", "##..##", ".####."],
    "7": ["######", "##..##", "...##.", "..##..", "..##.."],
    "8": [".####.", "##..##", ".####.", "##..##", ".####."],
    "9": [".####.", "##..##", ".#####", "....##", ".####."],
    # the sheet's colon reaches a row above and below the digits; this one sits within them
    ":": ["..", "##", "..", "##", ".."],
    " ": ["..", "..", "..", "..", ".."],
    "-": ["...", "...", "###", "...", "..."],
}
SMW_HEIGHT = 5

SMB1 = {  # SMB1's font digits (the top row of the tilemap box on SMB1/...Title Screen, HUD
          # and Miscellaneous.png): 7x7 in 8 px tiles, 2 px strokes
    "0": ["..###..", ".#..##.", "##...##", "##...##", "##...##", ".##..#.", "..###.."],
    "1": ["...##..", "..###..", "...##..", "...##..", "...##..", "...##..", ".######"],
    "2": [".#####.", "##...##", "....###", "..####.", ".####..", "###....", "#######"],
    "3": [".######", "....##.", "...##..", "..####.", ".....##", "##...##", ".#####."],
    "4": ["...###.", "..####.", ".##.##.", "##..##.", "#######", "....##.", "....##."],
    "5": ["######.", "##.....", "######.", ".....##", ".....##", "##...##", ".#####."],
    "6": ["..####.", ".##....", "##.....", "######.", "##...##", "##...##", ".#####."],
    "7": ["#######", "##...##", "....##.", "...##..", "..##...", "..##...", "..##..."],
    "8": [".#####.", "##...##", "##...##", ".#####.", "##...##", "##...##", ".#####."],
    "9": [".#####.", "##...##", "##...##", ".######", ".....##", "....##.", ".####.."],
    # (the font has no colon: two of its 2 px dots)
    ":": ["..", "##", "##", "..", "##", "##", ".."],
    " ": ["..", "..", "..", "..", "..", "..", ".."],
    "-": ["....", "....", "....", "####", "....", "....", "...."],
}
SMB1_HEIGHT = 7

SMB3 = {  # SMB3's font digits (the top row of SMB3/...HUD & Font.png): the white fill inside
          # their black outline (the clock's own outline draws that)
    "0": [".####.", "##..##", "##..##", "##..##", ".####."],
    "1": ["###.", ".##.", ".##.", ".##.", "####"],
    "2": ["#####.", "....##", ".####.", "##....", "######"],
    "3": ["#####.", "....##", ".####.", "....##", "#####."],
    "4": ["##..#.", "##..#.", "##..#.", "######", "....#."],
    "5": ["#####.", "##....", "#####.", "....##", "#####."],
    "6": [".####.", "##....", "#####.", "##..##", ".####."],
    "7": ["######", "....##", "...##.", "..##..", ".##..."],
    "8": [".####.", "##..##", ".####.", "##..##", ".####."],
    "9": [".####.", "##..##", ".#####", "....##", ".####."],
    # (no colon in the font either)
    ":": ["..", "##", "..", "##", ".."],
    " ": ["..", "..", "..", "..", ".."],
    "-": ["...", "...", "###", "...", "..."],
}
SMB3_HEIGHT = 5

# The games' own digits, for the clock in that game's scenes: (glyphs, height)
HUD = {"smw": (SMW, SMW_HEIGHT), "smb1": (SMB1, SMB1_HEIGHT), "smb3": (SMB3, SMB3_HEIGHT)}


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


def smw_width(text):
    return sum(len(SMW[c][0]) for c in text) + len(text) - 1


def draw_smw(img, text, x, y, colour, outline=None):
    """SMW's HUD digits (5 px tall, 2 px strokes), top-left at (x, y)."""
    _plot(img, _pixels(SMW, text, x, y), colour, outline)


def hud_width(game, text):
    glyphs = HUD[game][0]
    return sum(len(glyphs[c][0]) for c in text) + len(text) - 1


def draw_hud(game, img, text, x, y, colour, outline=None):
    """A game's own digits (HUD's key: smw, smb1, smb3), top-left at (x, y)."""
    _plot(img, _pixels(HUD[game][0], text, x, y), colour, outline)


def draw_tiny(img, text, x, y, colour, outline=None):
    """3x5 text with its top-left at (x, y); an outline colour adds a 1px border."""
    _plot(img, _pixels(TINY, text, x, y), colour, outline)


def _plot(img, on, colour, outline):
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
            px[p] = colour
