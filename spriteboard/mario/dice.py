"""The rolls that decide how the hero and an enemy meet (whether he carries a shell, rides a
Mega Mole, stomps a Bullet Bill or jumps over it...), each one named, so the studio's tour can
set them one way and then another and see every way of meeting each enemy.

Left alone, each is a plain random pick. `forced` sets one ({name: option}); an option a roll
can't come up with is passed over, as is anything that stops the roll being made at all."""

import random

forced = {}  # {name: option}: set by the studio's tour
asked = {}  # {name: its options} of the rolls made (cleared by the tour)
came = {}  # {name: the option that came up last}


def pick(name, options):
    """One of options (a tuple of plain values)."""
    options = tuple(options)
    got = random.choice(options)  # (rolled all the same, so the rolls after it come up as ever)
    want = forced.get(name)
    got = want if want in options else got
    asked[name], came[name] = options, got
    return got


def chance(name, p):
    """True one time in 1/p."""
    return either(name, p, True, False)


def either(name, p, yes, no):
    """yes one time in 1/p, else no."""
    got = random.random() < p
    if p <= 0 or p >= 1:
        asked[name] = (yes if got else no,)
    else:
        asked[name] = (yes, no)
        if forced.get(name) in (yes, no):
            got = forced[name] == yes
    came[name] = yes if got else no
    return came[name]


def clear(force=None):
    """A fresh start: nothing asked, and only `force` set."""
    forced.clear()
    forced.update(force or {})
    asked.clear()
    came.clear()
