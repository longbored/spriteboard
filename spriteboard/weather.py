"""Current weather from OpenWeatherMap, refreshed in a background thread."""
import json
import logging
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass

log = logging.getLogger(__name__)

KINDS = ("clear", "clouds", "rain", "snow", "storm", "fog")


@dataclass
class Weather:
    kind: str = "clear"       # one of KINDS
    clouds: int = 10          # cloud cover, percent
    intensity: float = 1.0    # rain/snow strength, 0..1+
    temp: float | None = None


def from_owm(data) -> Weather:
    main = data["weather"][0]["main"]
    desc = data["weather"][0].get("description", "")
    clouds = int(data.get("clouds", {}).get("all", 0))
    temp = data.get("main", {}).get("temp")
    heavy = 1.4 if "heavy" in desc else 0.5 if ("light" in desc or main == "Drizzle") else 1.0
    if main == "Thunderstorm":
        return Weather("storm", max(clouds, 80), heavy, temp)
    if main in ("Rain", "Drizzle"):
        return Weather("rain", max(clouds, 70), heavy, temp)
    if main == "Snow":
        return Weather("snow", max(clouds, 70), heavy, temp)
    if main in ("Mist", "Fog", "Haze", "Smoke", "Dust", "Sand", "Ash"):
        return Weather("fog", clouds, 1.0, temp)
    if main == "Clouds":
        return Weather("clouds", clouds, 1.0, temp)
    return Weather("clear", clouds, 1.0, temp)


class WeatherFeed:
    """Holds the latest Weather; polls OpenWeatherMap every `interval` seconds."""

    URL = "https://api.openweathermap.org/data/2.5/weather"

    def __init__(self, apikey, location, imperial=True, interval=600):
        self.current = Weather()
        self._params = {"q": location, "appid": apikey,
                        "units": "imperial" if imperial else "metric"}
        self._interval = interval
        threading.Thread(target=self._run, daemon=True, name="weather").start()

    def _run(self):
        while True:
            try:
                url = self.URL + "?" + urllib.parse.urlencode(self._params)
                with urllib.request.urlopen(url, timeout=15) as resp:
                    self.current = from_owm(json.load(resp))
                log.info("weather: %s", self.current)
            except Exception as exc:  # keep the last good reading
                log.warning("weather fetch failed: %s", exc)
            time.sleep(self._interval)


class FixedWeather:
    """A stand-in feed for previews: always the given weather."""

    def __init__(self, weather: Weather):
        self.current = weather
