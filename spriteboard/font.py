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

SMB1 = {  # SMB1's font digits (the top row of the tilemap box on SMB1/Miscellaneous/...Title
          # Screen, HUD and Miscellaneous.png): 7x7 in 8 px tiles, 2 px strokes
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

SMB3 = {  # SMB3's font digits (the top row of SMB3/Miscellaneous/...HUD & Font.png): the white fill inside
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

# The digits as the sheets draw them, outline and all (# fill, x their own black outline,
# one px round the fill's glyph): the clock draws these outlines rather than its own,
# which would round off corners the games leave square. (A colon, which neither font
# has like this, gets one like their digits'.)
OUTLINED = {
  "smw": {
    "0": [".xxxxxx.", "xx####xx", "x##xx##x", "x##xx##x", "x##xx##x", "xx####xx", ".xxxxxx."],
    "1": ["xxxxx", "x###x", "xx##x", ".x##x", ".x##x", ".x##x", ".xxxx"],
    "2": [".xxxxxx.", "xx####xx", "x##xx##x", "xxx###x.", ".x##xxxx", "x######x", "xxxxxxxx"],
    "3": ["xxxxxxx.", "x#####xx", "xxxxx##x", "..x###x.", "xxxxx##x", "x#####xx", "xxxxxxx."],
    "4": ["..xxxxx.", ".xx###x.", "xx#x##x.", "x#xx##xx", "x######x", "xxxx##xx", "...xxxx."],
    "5": ["xxxxxxx.", "x#####x.", "x##xxxx.", "x#####xx", ".xxxx##x", "x#####xx", "xxxxxxx."],
    "6": [".xxxxxx.", "xx####x.", "x##xxxx.", "x#####xx", "x##xx##x", "xx####xx", ".xxxxxx."],
    "7": ["xxxxxxxx", "x######x", "x##xx##x", "xxxx##x.", "..x##x..", "..x##x..", "..xxxx.."],
    "8": [".xxxxxx.", "xx####xx", "x##xx##x", ".x####x.", "x##xx##x", "xx####xx", ".xxxxxx."],
    "9": [".xxxxxx.", "xx####xx", "x##xx##x", "xx#####x", ".xxxx##x", ".x####xx", ".xxxxxx."],
  },
  "smb3": {
    "0": [".xxxxxx.", "xx####xx", "x##xx##x", "x##xx##x", "x##xx##x", "xx####xx", ".xxxxxx."],
    "1": ["xxxxx.", "x###x.", "xx##x.", ".x##x.", "xx##xx", "x####x", "xxxxxx"],
    "2": [".xxxxxx.", "x#####xx", "xxxxx##x", ".x####x.", "x##xxxxx", "x######x", "xxxxxxxx"],
    "3": ["xxxxxxx.", "x#####xx", "xxxxx##x", ".x####x.", "xxxxx##x", "x#####xx", "xxxxxxx."],
    "4": ["xxxxxxx.", "x##xx#x.", "x##xx#x.", "x##xx#xx", "x######x", "xxxxx#xx", "....xxx."],
    "5": ["xxxxxxx.", "x#####x.", "x##xxxx.", "x#####xx", "xxxxx##x", "x#####xx", "xxxxxxx."],
    "6": [".xxxxxx.", "xx####x.", "x##xxxx.", "x#####xx", "x##xx##x", "xx####xx", ".xxxxxx."],
    "7": ["xxxxxxxx", "x######x", "xxxxx##x", "...x##xx", "..x##xx.", ".x##xx..", ".xxxx..."],
    "8": [".xxxxxx.", "xx####xx", "x##xx##x", "xx####xx", "x##xx##x", "xx####xx", ".xxxxxx."],
    "9": [".xxxxxx.", "xx####xx", "x##xx##x", "xx#####x", ".xxxx##x", ".x####xx", ".xxxxxx."],
  },
}

# The games' own digits, for the clock in that game's scenes: (glyphs, height, outlined).
# Drawn just as the game draws them: SMW's and SMB3's in their own black outline, SMB1's
# bare (its font has none), so all three come out 7 px tall.
HUD = {"smw": (SMW, SMW_HEIGHT, True), "smb1": (SMB1, SMB1_HEIGHT, False),
       "smb3": (SMB3, SMB3_HEIGHT, True)}
# ...in the white each sheet draws them in, day and night, as the games do
HUD_WHITE = {"smw": (248, 248, 248), "smb1": (255, 254, 255), "smb3": (252, 252, 252)}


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
    """A game's own digits (HUD's key: smw, smb1, smb3), top-left at (x, y), in their
    own outline where the sheet gives one (OUTLINED), and none where the game has none
    (SMB1's), whatever outline is asked for."""
    glyphs, drawn = HUD[game][0], OUTLINED.get(game, {})
    if not outline or not HUD[game][2]:
        _plot(img, _pixels(glyphs, text, x, y), colour, None)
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
            own += [(px + dx, py + dy) for px, py in fill_ch for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                    if (px + dx, py + dy) not in lit]
        fill += _pixels(glyphs, ch, cx, y)
        cx += len(glyphs[ch][0]) + 1
    lit = set(fill)
    _plot(img, [p for p in own if p not in lit], outline, None)
    _plot(img, fill, colour, None)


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
