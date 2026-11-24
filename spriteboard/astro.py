"""Sunrise, sunset and moon phase, computed locally (no network needed)."""
import math
from datetime import date, datetime, timedelta, timezone

_J2000 = 2451545.0
_SYNODIC_MONTH = 29.530588853
_KNOWN_NEW_MOON = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)


def _julian_to_datetime(jd, tz):
    return datetime.fromtimestamp((jd - 2440587.5) * 86400, tz)


def sun_times(day: date, lat: float, lon: float, tz):
    """(sunrise, sunset) for a day as aware datetimes, via the sunrise equation."""
    jd_noon = day.toordinal() - date(2000, 1, 1).toordinal() + _J2000
    n = round(jd_noon - _J2000 + 0.0008)
    j_star = n - lon / 360
    m = math.radians((357.5291 + 0.98560028 * j_star) % 360)
    c = 1.9148 * math.sin(m) + 0.02 * math.sin(2 * m) + 0.0003 * math.sin(3 * m)
    lam = math.radians((math.degrees(m) + c + 180 + 102.9372) % 360)
    transit = _J2000 + j_star + 0.0053 * math.sin(m) - 0.0069 * math.sin(2 * lam)
    decl = math.asin(math.sin(lam) * math.sin(math.radians(23.4397)))
    phi = math.radians(lat)
    cos_w = (math.sin(math.radians(-0.833)) - math.sin(phi) * math.sin(decl)) / (
        math.cos(phi) * math.cos(decl))
    w = math.degrees(math.acos(max(-1.0, min(1.0, cos_w))))
    return (_julian_to_datetime(transit - w / 360, tz),
            _julian_to_datetime(transit + w / 360, tz))


def moon_phase(when: datetime) -> float:
    """0 = new moon, 0.25 = first quarter, 0.5 = full, 0.75 = last quarter."""
    days = (when - _KNOWN_NEW_MOON).total_seconds() / 86400
    return (days % _SYNODIC_MONTH) / _SYNODIC_MONTH


def moon_lit(phase: float, x: float, y: float) -> bool:
    """Is the point (x, y) on a unit disc lit at this phase?"""
    half = math.sqrt(max(0.0, 1 - y * y))
    edge = math.cos(2 * math.pi * phase) * half
    return x > edge if phase < 0.5 else x < -edge


def day_window(now: datetime, lat, lon):
    """Sun times around `now`: (previous sunset, sunrise, sunset, next sunrise)."""
    today = now.date()
    rise, set_ = sun_times(today, lat, lon, now.tzinfo)
    _, prev_set = sun_times(today - timedelta(days=1), lat, lon, now.tzinfo)
    next_rise, _ = sun_times(today + timedelta(days=1), lat, lon, now.tzinfo)
    return prev_set, rise, set_, next_rise
