"""The clock's text, in 12 and 24 hours."""

from datetime import datetime

import pytest

from spriteboard.scene import Scene, clock_options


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
