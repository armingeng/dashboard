"""Wetter von Open-Meteo (kostenlos, kein API-Key nötig)."""

from __future__ import annotations

from datetime import date
from zoneinfo import ZoneInfo

import requests

from ..config import WeatherConfig
from ..models import DayWeather, Weather

URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = 20

# WMO-Wettercodes → kurze deutsche Beschreibung
WMO_TEXT = {
    0: "Klar", 1: "Überw. klar", 2: "Teils bewölkt", 3: "Bedeckt",
    45: "Nebel", 48: "Reifnebel",
    51: "Nieselregen", 53: "Nieselregen", 55: "Nieselregen",
    56: "Gefr. Niesel", 57: "Gefr. Niesel",
    61: "Leichter Regen", 63: "Regen", 65: "Starker Regen",
    66: "Gefr. Regen", 67: "Gefr. Regen",
    71: "Leichter Schnee", 73: "Schnee", 75: "Starker Schnee", 77: "Schneegriesel",
    80: "Schauer", 81: "Schauer", 82: "Starke Schauer",
    85: "Schneeschauer", 86: "Schneeschauer",
    95: "Gewitter", 96: "Gewitter", 99: "Gewitter",
}

# Einfache Symbole, die in DejaVu Sans enthalten sind
WMO_SYMBOL = {
    0: "☀", 1: "☀", 2: "☁", 3: "☁", 45: "≋", 48: "≋",
}


def describe(code: int | None) -> str:
    return WMO_TEXT.get(code, "") if code is not None else ""


def symbol(code: int | None) -> str:
    if code is None:
        return ""
    if code in WMO_SYMBOL:
        return WMO_SYMBOL[code]
    if code >= 95:
        return "⚡"
    if code in (71, 73, 75, 77, 85, 86):
        return "❄"
    return "☂"


def fetch(cfg: WeatherConfig, tz: ZoneInfo, session: requests.Session | None = None) -> Weather:
    http = session or requests
    resp = http.get(
        URL,
        params={
            "latitude": cfg.latitude,
            "longitude": cfg.longitude,
            "current": "temperature_2m,weather_code",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "timezone": str(tz.key),
            "forecast_days": 8,
        },
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    return parse(resp.json(), cfg.name)


def parse(data: dict, name: str = "") -> Weather:
    cur = data.get("current") or {}
    daily = data.get("daily") or {}
    days = []
    probs = daily.get("precipitation_probability_max") or []
    for i, day in enumerate(daily.get("time") or []):
        days.append(DayWeather(
            day=date.fromisoformat(day),
            code=int(daily["weather_code"][i]),
            t_max=float(daily["temperature_2m_max"][i]),
            t_min=float(daily["temperature_2m_min"][i]),
            precip_prob=int(probs[i]) if i < len(probs) and probs[i] is not None else None,
        ))
    return Weather(
        location=name,
        current_temp=cur.get("temperature_2m"),
        current_code=cur.get("weather_code"),
        days=days,
    )
