"""SMB3's red Paratroopa flies on from a side, then hangs and swings."""

from test_director import board, kind  # noqa: F401

from spriteboard.scene import W

RED = kind("troopa_fly")
DT = 0.05


def send_one(board):  # noqa: F811
    scene = board({"red": 1}, {"red": RED}, game="SMB3")
    scene.hero.x, scene.hero.state, scene.hero.timer = 32.0, "idle", 2.0
    scene.director.send("red")
    return scene


def test_it_comes_on_from_a_side(board):  # noqa: F811
    scene = send_one(board)
    e = scene.enemy
    assert e is not None
    assert e.x < 0 or e.x >= W
    start = e.x
    for _ in range(8):
        e.update(DT)
    assert (e.x - start) * e.dir > 0
    assert e.x != start


def test_it_hangs_a_way_off_him_and_swings(board):  # noqa: F811
    scene = send_one(board)
    e = scene.enemy
    lifts = set()
    for _ in range(400):
        e.update(DT)
        lifts.add(round(e.lift, 2))
        if e.still:
            break
    assert e.still and e.hover
    assert 0 <= e.x <= W - e.frame.w
    hung = e.x
    for _ in range(40):
        e.update(DT)
        lifts.add(round(e.lift, 2))
    assert e.x == hung
    assert max(lifts) - min(lifts) > 1


def test_he_waits_while_it_flies_in_to_hang(board):  # noqa: F811
    scene = send_one(board)
    e = scene.enemy
    for _ in range(400):
        scene.hero.responses.act(DT, e, False)
        e.update(DT)
        if e.still:
            break
        assert scene.hero.state != "hunt"
    assert e.still
