"""Konfiguration laden.

Die Konfiguration steht in einer YAML-Datei außerhalb des Repos
(Standard: ``/etc/kobodash/config.yaml`` oder ``$KOBODASH_CONFIG``).
Jeder Textwert darf ``${VARIABLE}`` enthalten; das wird aus den
Umgebungsvariablen ersetzt. So können Zugangsdaten auch ausschließlich in
einer Env-Datei (``/etc/kobodash/kobodash.env``) stehen.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import time
from pathlib import Path
from typing import Any, Optional
from zoneinfo import ZoneInfo

import yaml

DEFAULT_CONFIG_PATHS = [
    Path("/etc/kobodash/config.yaml"),
    Path("config.yaml"),
]

SCREENS = ("today", "week")

_ENV_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


class ConfigError(ValueError):
    pass


def _expand_env(value: Any) -> Any:
    if isinstance(value, str):
        return _ENV_RE.sub(lambda m: os.environ.get(m.group(1), ""), value)
    if isinstance(value, list):
        return [_expand_env(v) for v in value]
    if isinstance(value, dict):
        return {k: _expand_env(v) for k, v in value.items()}
    return value


def _parse_time(value: Any, name: str) -> time:
    try:
        h, m = str(value).split(":")
        return time(int(h), int(m))
    except Exception as exc:  # noqa: BLE001
        raise ConfigError(f"{name}: Uhrzeit im Format HH:MM erwartet, nicht {value!r}") from exc


@dataclass
class CalendarConfig:
    name: str
    ics_url: str
    # True für Feeds mit Fälligkeiten (z. B. Trello-Kalender-Power-Up):
    # Einträge erscheinen dann als Deadline (◆) und bei den Aufgaben
    deadlines: bool = False


@dataclass
class TrelloBoardConfig:
    id: str
    lists: list[str] = field(default_factory=list)
    due_cards: bool = True


@dataclass
class TrelloConfig:
    key: str = ""
    token: str = ""
    boards: list[TrelloBoardConfig] = field(default_factory=list)
    only_my_cards: bool = False

    @property
    def enabled(self) -> bool:
        return bool(self.key and self.token and self.boards)


@dataclass
class WeatherConfig:
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    name: str = ""

    @property
    def enabled(self) -> bool:
        return self.latitude is not None and self.longitude is not None


@dataclass
class DeviceConfig:
    id: str
    token: str
    width: int = 1440
    height: int = 1920
    screens: list[str] = field(default_factory=lambda: ["today", "week"])

    @property
    def landscape(self) -> bool:
        return self.width > self.height


@dataclass
class RefreshConfig:
    seconds: int = 900
    night_start: Optional[time] = time(21, 0)
    night_end: Optional[time] = time(6, 0)


@dataclass
class Config:
    timezone: ZoneInfo
    devices: list[DeviceConfig]
    refresh: RefreshConfig = field(default_factory=RefreshConfig)
    cache_minutes: int = 10
    calendars: list[CalendarConfig] = field(default_factory=list)
    trello: TrelloConfig = field(default_factory=TrelloConfig)
    weather: WeatherConfig = field(default_factory=WeatherConfig)
    week_start: str = "monday"  # "monday" oder "today"
    compact_weekend: bool = True
    font_regular: Optional[str] = None
    font_bold: Optional[str] = None
    data_dir: Path = Path("var")
    demo: bool = False

    def device(self, device_id: str) -> Optional[DeviceConfig]:
        for d in self.devices:
            if d.id == device_id:
                return d
        return None


def _device_from(raw: dict, defaults: dict) -> DeviceConfig:
    merged = {**defaults, **(raw or {})}
    screens = merged.get("screens") or ["today", "week"]
    for s in screens:
        if s not in SCREENS:
            raise ConfigError(f"Unbekannter Bildschirm {s!r}. Erlaubt: {', '.join(SCREENS)}")
    dev = DeviceConfig(
        id=str(merged.get("id") or "kobo"),
        token=str(merged.get("token") or ""),
        width=int(merged.get("width") or 1440),
        height=int(merged.get("height") or 1920),
        screens=list(screens),
    )
    return dev


def from_dict(raw: dict) -> Config:
    raw = _expand_env(raw or {})

    tz_name = raw.get("timezone") or "Europe/Berlin"
    try:
        tz = ZoneInfo(tz_name)
    except Exception as exc:  # noqa: BLE001
        raise ConfigError(f"Unbekannte Zeitzone {tz_name!r}") from exc

    display = raw.get("display") or {}
    dev_defaults = {
        "width": display.get("width", 1440),
        "height": display.get("height", 1920),
        "screens": raw.get("screens"),
    }
    raw_devices = raw.get("devices")
    if not raw_devices:
        raw_devices = [raw.get("device") or {}]
    devices = [_device_from(d, dev_defaults) for d in raw_devices]
    # Fallback für das Geräte-Token aus der Umgebung
    env_token = os.environ.get("KOBODASH_DEVICE_TOKEN", "")
    for d in devices:
        if not d.token and env_token:
            d.token = env_token

    r = raw.get("refresh") or {}
    refresh = RefreshConfig(
        seconds=max(60, int(r.get("seconds", 900))),
        night_start=_parse_time(r["night_start"], "refresh.night_start") if r.get("night_start") else (
            None if "night_start" in r else time(21, 0)
        ),
        night_end=_parse_time(r["night_end"], "refresh.night_end") if r.get("night_end") else (
            None if "night_end" in r else time(6, 0)
        ),
    )

    g = raw.get("google") or {}
    calendars = []
    for c in g.get("calendars") or []:
        url = (c or {}).get("ics_url") or ""
        if url:
            calendars.append(CalendarConfig(name=str(c.get("name") or ""), ics_url=url,
                                            deadlines=bool(c.get("deadlines", False))))

    t = raw.get("trello") or {}
    trello = TrelloConfig(
        key=str(t.get("key") or os.environ.get("TRELLO_KEY", "")),
        token=str(t.get("token") or os.environ.get("TRELLO_TOKEN", "")),
        boards=[
            TrelloBoardConfig(
                id=str(b["id"]),
                lists=[str(x) for x in (b.get("lists") or [])],
                due_cards=bool(b.get("due_cards", True)),
            )
            for b in (t.get("boards") or [])
            if b and b.get("id")
        ],
        only_my_cards=bool(t.get("only_my_cards", False)),
    )

    w = raw.get("weather") or {}
    weather = WeatherConfig(
        latitude=float(w["latitude"]) if w.get("latitude") not in (None, "") else None,
        longitude=float(w["longitude"]) if w.get("longitude") not in (None, "") else None,
        name=str(w.get("name") or ""),
    )

    week = raw.get("week") or {}
    week_start = str(week.get("start") or "monday")
    if week_start not in ("monday", "today"):
        raise ConfigError("week.start muss 'monday' oder 'today' sein")

    fonts = raw.get("fonts") or {}

    return Config(
        timezone=tz,
        devices=devices,
        refresh=refresh,
        cache_minutes=max(1, int(raw.get("cache_minutes", 10))),
        calendars=calendars,
        trello=trello,
        weather=weather,
        week_start=week_start,
        compact_weekend=bool(week.get("compact_weekend", True)),
        font_regular=fonts.get("regular"),
        font_bold=fonts.get("bold"),
        data_dir=Path(raw.get("data_dir") or "var"),
        demo=bool(raw.get("demo", False)),
    )


def load_env_file(path: Path) -> None:
    """``KEY=wert``-Zeilen in die Umgebung laden (vorhandene Werte gewinnen)."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def load(path: Optional[str] = None) -> Config:
    candidates = [Path(path)] if path else (
        [Path(os.environ["KOBODASH_CONFIG"])] if os.environ.get("KOBODASH_CONFIG") else DEFAULT_CONFIG_PATHS
    )
    for p in candidates:
        if p.is_file():
            # kobodash.env neben der config.yaml mitladen (für "check" von Hand)
            load_env_file(p.parent / "kobodash.env")
            with p.open(encoding="utf-8") as fh:
                return from_dict(yaml.safe_load(fh) or {})
    tried = ", ".join(str(p) for p in candidates)
    raise ConfigError(f"Keine Konfigurationsdatei gefunden (gesucht: {tried})")
