"""The clock's text, preview time and minute rollover."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from spriteboard.clock import (
    Clock,
    advance,
    clock_options,
    displayed_time,
    local_zone,
    seconds_until,
)
from spriteboard.scene import Scene


@pytest.mark.parametrize(
    ("clock", "at", "text"),
    [
        ({}, (0, 5), "12:05"),
        ({}, (15, 9), "3:09"),
        ({"hours": 12}, (12, 0), "12:00"),
        ({"size": "large", "corner": "top-right"}, (15, 9), "3:09"),  # (settings there once were)
        ({"hours": 24}, (0, 5), "00:05"),
        ({"hours": 24}, (9, 30), "09:30"),
        ({"hours": 24}, (15, 9), "15:09"),
    ],
)
def test_the_hour_is_written_as_the_config_says(clock, at, text):
    scene = Scene(**clock_options({"clock": clock}))
    assert scene._clock_text(datetime(2026, 1, 1, *at)) == text


def test_only_the_previous_minute_can_wait_for_a_stomp():
    midnight = datetime(2027, 1, 1)
    before = midnight - timedelta(seconds=1)
    assert displayed_time(midnight, None, 6) == midnight
    assert displayed_time(midnight, before, 0) == midnight
    assert displayed_time(midnight + timedelta(seconds=2.99), before, 3) == before
    assert displayed_time(midnight + timedelta(seconds=3), before, 3).minute == 0
    for jump in (-2, 1, 60):
        assert displayed_time(midnight, midnight + timedelta(minutes=jump), 6) == midnight


@pytest.mark.parametrize(("date", "hour", "fold"), [("2026-03-08", 3, 0), ("2026-11-01", 1, 1)])
def test_preview_and_deadlines_cross_daylight_saving(monkeypatch, date, hour, fold):
    zone = ZoneInfo("America/New_York")
    clock = Clock(zone, "01:59", date)
    monkeypatch.setattr("spriteboard.clock.time.monotonic", lambda: clock.t0 + 60)
    now = clock.now()
    assert (now.hour, now.minute, now.fold) == (hour, 0, fold)
    assert seconds_until(clock.origin, now) == 60
    assert displayed_time(now, clock.origin, 6) is clock.origin
    assert displayed_time(advance(now, 6), clock.origin, 6).hour == hour


def test_unknown_zone_falls_back_to_the_machine(monkeypatch):
    monkeypatch.setenv("TZ", "UTC")
    assert local_zone("Mars/Olympus") == ZoneInfo("UTC")
