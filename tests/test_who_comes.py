"""Who comes where nothing in a scene's mix is there to come."""

from types import SimpleNamespace

from spriteboard.mario.theme import Theme


def theme(**swims):
    on_foot = SimpleNamespace(ON_FOOT=True)
    kinds = {k: SimpleNamespace(cls=on_foot) for k in swims}
    out = SimpleNamespace(
        enemy_kinds=kinds,
        catalog={k: SimpleNamespace(game="SMW") for k in swims},
        _swims=swims.get,
    )
    out._on_foot = lambda kinds: Theme._on_foot(out, kinds)
    return out


def test_under_water_its_what_swims():
    here = theme(goomba=False, fish=True)
    assert Theme._here(here, {}, "SMW", True) == {"fish": 1}
    assert Theme._here(here, {"goomba": 2}, "SMW", True) == {"goomba": 2}


def test_under_water_with_no_swimmers_its_whos_on_foot():
    assert Theme._here(theme(goomba=False), {}, "SMW", True) == {"goomba": 1}
