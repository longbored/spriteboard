"""Moves on a panel taller than 32 rows: hops as high as the game's and fliers higher up, but no
higher than he can jump where he's wading. On a 64x32 one, all as it was."""

import random
from types import SimpleNamespace

import pytest

from spriteboard.mario import common, planners
from spriteboard.mario.enemies import bros, troopas


@pytest.fixture
def tall(monkeypatch):
    for module in (common, planners, bros, troopas):
        monkeypatch.setattr(module, "ABOVE", 32, raising=False)
        monkeypatch.setattr(module, "REACH", 32, raising=False)
        monkeypatch.setattr(module, "GROUND_Y", 57, raising=False)


def enemy(**more):
    return SimpleNamespace(**{"height": 16, "shallow": False, "lift": 0.0, **more})


def test_a_hop_is_as_high_as_fits():
    assert common.hop_height(enemy(), 36) == 25 - 8
    assert common.hop_height(enemy(shallow=True), 36) == 25 - 8


def test_a_hop_is_the_games_on_a_taller_panel(tall):
    assert common.hop_height(enemy(), 36) == 36
    # (wading, he couldn't jump over that)
    assert common.hop_height(enemy(shallow=True), 36) == 25 - 8
    assert common.hop_height(enemy(shallow=True), 10) == 10


def test_what_passes_over_him_stays_low_on_a_short_panel():
    state = random.getstate()
    assert planners.pass_at(17, 16) == 17
    assert random.getstate() == state  # (nothing drawn: every run goes as it did)


def test_what_passes_over_him_may_be_higher_on_a_taller_panel(tall):
    random.seed(1)
    lifts = [planners.pass_at(17, 16) for _ in range(300)]
    assert all(17 <= n <= 57 - 16 for n in lifts) and max(lifts) > 38
    assert 60 < lifts.count(17) < 140


def test_a_jump_at_a_bro_in_a_hop_clears_the_hop(tall):
    setting = {"hop": 24}.__getitem__
    bro = enemy(height=24, lift=4.0, state="walk", hop_t=0.1, setting=setting)
    top = bros.Bro.top_max.fget
    assert top(bro) == 48
    bro.hop_t, bro.lift = None, 0.0
    assert top(bro) == 24


def test_a_red_paratroopa_swings_higher_where_he_can_jump_that_high(tall):
    swing = troopas.FlyingTroopa.swing.fget
    assert swing(enemy(setting={"swing": 4}.__getitem__)) == 24
    assert swing(enemy(setting={"swing": 4}.__getitem__, shallow=True)) == 4
