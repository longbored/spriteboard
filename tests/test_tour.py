"""What the tour's audit notices, a step at a time. (The whole of one, over HTTP: test_studio.py.)"""

import random
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from blank import blank_theme

from spriteboard.mario import dice
from spriteboard.mario import scene as scenes
from studio.tour import COME, STUCK, Tour

DT = 0.05
NOON = datetime(2026, 1, 1, 12, 0, 5)


@pytest.fixture
def board(monkeypatch):
    """What a tour steers: a scene of two bare floors, an enemy in their mix."""
    random.seed(4)
    theme = blank_theme({"smw_a": 1}, kinds=("smw_a", "smb3_b"))
    monkeypatch.setattr(scenes, "Theme", lambda *a, **k: theme)
    scene = scenes.MarioScene([])
    scene_list = [(0, i, f"scene {i}", i, []) for i in range(2)]
    return SimpleNamespace(scene=scene, scene_list=scene_list, games=["SMB3", "SMW"])


def begun(board, **how):
    tour = Tour(board, {"audit": True, **how})
    tour.start()
    return tour


def sent(board):
    """A tour of the enemies, SMW's in (SMB3's is passed over: it's in no scene's mix)."""
    tour = begun(board, mode="enemies")
    now = NOON
    while tour.visit.enemy is None:
        now += timedelta(seconds=DT)
        board.scene.render(now, DT)
        tour.step(DT)
    return tour


def flags(tour, ended="gone"):
    tour._advance(ended)
    return tour.results[-1].flags


def test_the_enemies_go_by_game_then_name(board):
    tour = Tour(board, {"mode": "enemies"})
    assert [(it.kind, it.scene) for it in tour.items] == [("smb3_b", None), ("smw_a", 0)]
    board.games = ["SMW"]
    assert [it.kind for it in Tour(board, {"mode": "enemies"}).items] == ["smw_a"]


def test_nothing_to_go_through(board):
    board.games = ["SMB1"]
    for mode in ("scenes", "enemies"):
        with pytest.raises(ValueError, match=f"no {mode} of the games"):
            Tour(board, {"mode": mode})


def test_an_enemy_that_goes_as_it_should_has_no_flags(board):
    tour = sent(board)
    tour.visit.result.seen = True
    assert flags(tour) == []


def test_him_stuck_at_one_spot(board):
    tour = sent(board)
    board.scene.hero.x, board.scene.hero.state = 30.0, "hunt"
    for _ in range(STUCK + 2):
        tour.step(DT)
    assert "stuck: hunt at x 30" in flags(tour)


def test_an_enemy_drawn_over_him(board, monkeypatch):
    tour = sent(board)
    monkeypatch.setattr("studio.tour.touching", lambda scene: True)
    for _ in range(3):
        tour.step(DT)
    assert "touched him 3 frames" in flags(tour)


def test_another_enemy_than_the_one_sent(board):
    tour = begun(board)
    tour.visit.sent = "smw_b"
    board.scene.enemy = SimpleNamespace(kind="smw_a", state="walk", in_view=True, hit=False)
    tour.audit = False  # (a plain object: nothing to look at)
    tour.step(DT)
    tour.audit = True
    assert flags(tour) == ["came in as smw_a"]


def test_the_minute_too_near_for_its_run(board, monkeypatch):
    tour = begun(board, mode="scenes", with_enemy=True, dwell=3)
    monkeypatch.setattr(board.scene.director, "send", lambda kind: None)
    monkeypatch.setattr(board.scene.director, "too_long", lambda kind: True)
    for _ in range(round(COME / DT)):
        tour.step(DT)
        if tour.results:
            break
    assert tour.results[0].ended == "no entry"
    assert "the minute change is too near" in tour.results[0].flags[-1]


def test_a_scene_that_wont_show_is_passed_over(board, monkeypatch):
    goto = board.scene.goto

    def broken(li, pi):
        if pi == 0:
            raise RuntimeError("no picture")
        goto(li, pi)

    monkeypatch.setattr(board.scene, "goto", broken)
    tour = begun(board)
    assert (tour.results[0].ended, tour.i) == ("error", 1)
    assert "no picture" in tour.results[0].flags[0]


def test_going_back_to_one_puts_its_result_in_place_of_the_last(board):
    tour = begun(board)
    tour.skip(1)
    tour.skip(-1)
    tour.stop()
    assert [(r.n, r.ended) for r in tour.results] == [(1, "stopped"), (2, "skipped")]


def test_the_board_is_as_it_was_once_its_done(board):
    board.scene.auto = False
    tour = begun(board, notes=True)
    tour.step(DT)
    assert board.scene.hero.notes is not None
    tour.stop()
    assert (board.scene.auto, board.scene.hero.notes) == (False, None)
    assert tour.done and not tour.running


def test_every_way_it_could_have_gone_comes_next(board):
    tour = Tour(board, {"mode": "enemies", "audit": True, "ways": True})
    tour.start()
    assert tour.visit.item.kind == "smw_a"
    tour._send("smw_a")
    plan, carries = dice.pick("plan", ("stomp", "over")), dice.chance("carries it", 0.5)
    tour._advance("gone")
    runs = [it for it in tour.items if it.kind == "smw_a"]
    ways = [it.label.split(" · ")[1] for it in runs[1:]]
    other = {"plan: over" if plan == "stomp" else "plan: stomp"}
    other.add("carries it: no" if carries else "carries it: yes")
    assert ways[0] == "with the star" and set(ways[1:]) == other
    assert tour.items[tour.i].star and tour.visit.result.way == "with the star"


def test_a_way_it_never_came_to_is_flagged(board):
    tour = Tour(board, {"mode": "enemies", "audit": True, "ways": True})
    tour.start()
    tour.items[tour.i].force = {"rides it": True}
    tour._begin(tour.i)
    assert dice.forced == {"rides it": True}
    for n in range(3):
        assert tour.visit.item.tries == n
        tour._send("smw_a")
        if n < 2:
            tour._advance("gone")  # tried again
    assert "never came to rides it: yes in 3 runs" in flags(tour)


def test_a_set_roll_goes_that_way_and_one_it_cant_come_up_with_doesnt():
    dice.clear({"plan": "over", "rides it": False, "never": "this"})
    assert {dice.pick("plan", ("stomp", "over")) for _ in range(20)} == {"over"}
    assert not any(dice.chance("rides it", 0.9) for _ in range(20))
    assert dice.pick("never", ("a", "b")) in ("a", "b")
    assert dice.chance("always", 1) and dice.asked["always"] == (True,)
    dice.clear()
    assert dice.forced == {} and dice.asked == {}
