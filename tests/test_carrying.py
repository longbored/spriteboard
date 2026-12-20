"""Him picking up a shell and walking off with it, and what's kicked or comes in out of view. No
pictures: he and they are plain blocks, only for their sizes."""

import random

import pytest
from blank import block

from spriteboard.mario.common import HOLD_OUT, HOLD_UP
from spriteboard.mario.enemies.fliers import Swooper
from spriteboard.mario.enemies.risers import Koopaling
from spriteboard.mario.enemies.shells import BobOmb, Galoomba, Koopa, Shelled
from spriteboard.mario.games import tuning
from spriteboard.mario.hero import Hero
from spriteboard.mario.pose import frame_of
from spriteboard.scene import W
from spriteboard.sheets import Look

DT = 0.05
HELD, WALKED, KICKED, FRONT, STOOPED = (block() for _ in range(5))


def him(x=20.0, game="SMB3", **facts):
    look = Look(
        stand=block(),
        walk=[block()],
        kick=KICKED,
        carry=HELD,
        carry_walk=[WALKED],
        pipe=FRONT,
        pick_up=STOOPED if game == "SMW" else None,
    )
    hero = Hero(look, 0, 48, tune=tuning(game))
    vars(hero).update({"x": x, "state": "idle", "timer": 100.0} | facts)
    return hero


def shell(x, cls=Shelled, game="SMB3", **spec):
    frames = {k: [block()] for k in ("walk", "spin", "flipped", "boom")}
    e = cls("a", frames | {"shell": block(), "_spec": spec}, False, x, 1, tune=tuning(game))
    e._stomped()
    return e


def deal_with(hero, e, seconds=6):
    """Frame by frame till he's kicked it: (his state, its state, his frame) of each."""
    seen = []
    for _ in range(round(seconds / DT)):
        e.hero_x = hero.x
        e.update(DT)
        event = hero.update(DT, e, False)
        seen.append((hero.state, e.state, frame_of(hero)))
        if hero.state == "carry":
            side = e.x - hero.x
            assert e.lift == HOLD_UP
            assert abs(side) == pytest.approx(HOLD_OUT) or hero.responses.turning
            assert 0 <= e.x <= W - 16, "it's all in view"
        if event == "kick":
            e.kicked_by(hero)
            return seen
    raise AssertionError("he never kicked it")


@pytest.fixture(autouse=True)
def always(monkeypatch):
    random.seed(3)
    for game in ("SMB3", "SMW"):
        monkeypatch.setattr(type(tuning(game)), "CARRY_CHANCE", 1.0)


def test_he_carries_a_shell_then_lets_go_of_it():
    hero, e = him(), shell(20.0 + HOLD_OUT)  # in reach already
    start = hero.x
    seen = deal_with(hero, e)
    assert WALKED in [f for *_, f in seen]
    assert abs(hero.x - start) >= hero.tune.CARRY_WAY[0] - 1
    assert (e.state, e.dir, e.lift) == ("slide", hero.dir, 0.0)
    assert frame_of(hero) is KICKED


@pytest.mark.parametrize(("x", "at", "way"), [(34.0, 51.0, -1), (14.0, -3.0, 1)])
def test_with_no_room_ahead_he_turns_round_with_it(x, at, way):
    hero, e = him(x), shell(at)
    seen = deal_with(hero, e)
    assert FRONT in [f for *_, f in seen]
    assert hero.dir == e.dir == way


def test_smw_stoops_to_pick_it_up():
    hero = him(game="SMW")
    assert STOOPED in [f for *_, f in deal_with(hero, shell(37.0, game="SMW"))]


@pytest.mark.parametrize(
    "facts",
    [{"hurry": True}, {"ice": True}, {"belt": 5.0}, {"water_top": 99.0}, {"others": [1]}],
)
def test_when_he_just_kicks_it(facts):
    hero, e = him(), shell(37.0)
    vars(hero).update(facts)
    assert hero.responses._will_carry(e) is False


def test_smb1_has_no_carrying():
    assert not him(game="SMB1").can("carry")


def test_he_leaves_one_about_to_wake():
    hero, e = him(), shell(37.0, wake=414)
    assert hero.responses._will_carry(e)
    e.wake_left, hero.responses.picks_up = 1.0, None
    assert not hero.responses._will_carry(e)


def test_he_leaves_a_shell_whose_koopa_is_about():
    e = shell(37.0, Koopa, "SMW")
    assert e.can_hold
    e.naked = {"x": 50.0, "state": "dazed"}
    assert not e.can_hold


def test_a_lit_bobomb_is_not_for_carrying():
    assert shell(30.0, Galoomba, "SMW").can_hold and not shell(30.0, BobOmb, "SMW").can_hold


@pytest.mark.parametrize("way", [1, -1])
def test_a_kicked_bobomb_goes_off_out_of_view_with_its_stars_in_it(way):
    e = shell(30.0, BobOmb, "SMW")
    e.kick(way)
    while e.state != "boom":
        assert not e.gone
        e.update(DT)
    assert e.x >= W if way > 0 else e.x + 16 <= 0
    x0, x1 = e.blast
    assert x0 < W if way > 0 else x1 > 0
    while not e.gone:
        e.update(DT)


def test_a_swooper_is_never_seen_hanging():
    e = Swooper("a", {"walk": [block()]}, False, 0.0, 1, "swoop", tune=tuning("SMW"))
    assert e.top_y + e.frame.h < 0, "it starts over the top of the panel"
    assert e.state == "swoop"
    was, e_was = e.lift, e.x
    e.update(DT)
    assert e.lift < was and e.x > e_was


def test_a_hit_koopaling_is_behind_its_pipe():
    hits = [block(30), block(33)]
    frames = {"walk": [block(25)], "hit": hits, "_spec": {"hit_up": 20}}
    e = Koopaling("a", frames, False, 20.0, 1, "pipe", tune=tuning("SMW"))
    e.stomp()
    e.hit = True
    seen = set()
    for _ in range(20):
        e.update(DT)
        if e.state != "hit":
            break
        im = e.body()[0]
        assert im.height == 20
        seen.add(e.frame)
    assert seen == set(hits), "it flails"
