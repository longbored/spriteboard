"""Wall time, preview time and the board's minute display policy.

Scene deadlines use elapsed seconds, even when the local clock skips or repeats an
hour. Keep the local timezone for formatting and deciding when it's the hour.
"""

import logging
import os
import time
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_HOURS = 12
DEFAULT_MAX_DELAY = 6


def clock_options(cfg):
    """The board and studio use the same defaults and validation for config.json."""
    clock = cfg.get("clock", {})
    hours = clock.get("hours", DEFAULT_HOURS)
    delay = clock.get("max_delay", DEFAULT_MAX_DELAY)
    if hours not in (12, 24):
        raise ValueError("clock: 12 or 24 hours")
    if type(delay) is not int or not 0 <= delay < 60:
        raise ValueError("clock: maximum delay must be a whole number of seconds from 0 to 59")
    return {"clock_hours": hours, "clock_max_delay": delay}


def local_zone(name=None):
    """The configured timezone, then TZ or /etc/localtime, then the machine's offset."""
    link = os.path.realpath("/etc/localtime")
    system = link.split("zoneinfo/", 1)[1] if "zoneinfo/" in link else None
    for zone in (name, os.environ.get("TZ", "").lstrip(":"), system):
        if zone:
            try:
                return ZoneInfo(zone)
            except (ZoneInfoNotFoundError, ValueError, OSError):
                logging.getLogger(__name__).warning("Unknown timezone %r; trying fallback", zone)
    return datetime.now().astimezone().tzinfo


def is_dark(t, dark):
    """Whether the panel's off at this time of day. dark: (from, to), over midnight if to is the
    earlier; None, or the two the same, is never."""
    if not dark:
        return False
    start, end = dark
    return start <= t < end if start <= end else (t >= start or t < end)


def advance(now, seconds):
    """Advance by elapsed seconds, not by local wall-clock arithmetic."""
    delta = timedelta(seconds=seconds)
    if now.tzinfo is None:
        return now + delta
    return (now.astimezone(UTC) + delta).astimezone(now.tzinfo)


def seconds_until(now, target):
    if now.tzinfo is not None:
        now, target = now.astimezone(UTC), target.astimezone(UTC)
    return (target - now).total_seconds()


def displayed_time(now, shown, max_delay):
    """Only hold the immediately preceding minute. Never delay a clock correction."""
    if shown is None:
        return now
    gap = seconds_until(
        shown.replace(second=0, microsecond=0), now.replace(second=0, microsecond=0)
    )
    if gap == 0 or (gap == 60 and now.second < max_delay):
        return shown
    return now


class Clock:
    """Real local time, or a preview starting at --time and running at --speed."""

    def __init__(self, tz, start=None, date=None, speed=1.0):
        self.tz, self.speed = tz, speed
        real = datetime.now(tz)
        if start or date:
            d = datetime.strptime(date, "%Y-%m-%d").date() if date else real.date()
            t = datetime.strptime(start, "%H:%M").time() if start else real.time()
            self.origin = datetime.combine(d, t, tz)
        else:
            self.origin = real
        self.live = not (start or date) and speed == 1.0
        self.t0 = time.monotonic()

    def now(self):
        if self.live:  # follow the system clock: NTP may correct it after boot
            return datetime.now(self.tz)
        return advance(self.origin, (time.monotonic() - self.t0) * self.speed)
