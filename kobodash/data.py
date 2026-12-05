"""Daten aus allen Quellen holen und zwischenspeichern.

Ein Hintergrund-Thread aktualisiert alle ``cache_minutes`` Minuten. Fällt eine
Quelle aus, bleiben ihre letzten Daten stehen und der Bildschirm zeigt einen
kleinen Hinweis. Der Kobo muss so nie auf langsame APIs warten.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import replace
from datetime import datetime, timedelta

import requests

from . import demo
from .config import Config
from .models import DashboardData, Event, Task, Weather
from .sources import google_ics, trello, weather

log = logging.getLogger(__name__)


class DataStore:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._lock = threading.Lock()
        self._events: dict[str, list[Event]] = {}
        self._tasks: list[Task] = []
        self._weather: Weather | None = None
        self._errors: dict[str, str] = {}
        self._updated: datetime | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._session = requests.Session()
        self._session.headers["User-Agent"] = "kobodash/0.1"

    def now(self) -> datetime:
        return datetime.now(self.cfg.timezone)

    # -- Abruf -------------------------------------------------------------
    def refresh(self) -> None:
        if self.cfg.demo:
            with self._lock:
                self._updated = self.now()
            return
        tz = self.cfg.timezone
        today = self.now().replace(hour=0, minute=0, second=0, microsecond=0)
        start = today - timedelta(days=7)
        end = today + timedelta(days=15)

        for cal in self.cfg.calendars:
            key = f"Kalender {cal.name}".strip()
            try:
                evs = google_ics.fetch(cal.ics_url, cal.name, start, end, tz, self._session,
                                       deadlines=cal.deadlines)
                with self._lock:
                    self._events[key] = evs
                    self._errors.pop(key, None)
            except Exception as exc:  # noqa: BLE001
                log.warning("%s: %s", key, exc)
                with self._lock:
                    self._errors[key] = f"{key} nicht erreichbar"

        if self.cfg.trello.enabled:
            try:
                tasks, deadlines = trello.fetch(self.cfg.trello, tz, self._session)
                with self._lock:
                    self._tasks = tasks
                    self._events["Trello"] = deadlines
                    self._errors.pop("Trello", None)
            except Exception as exc:  # noqa: BLE001
                log.warning("Trello: %s", exc)
                with self._lock:
                    self._errors["Trello"] = "Trello nicht erreichbar"

        if self.cfg.weather.enabled:
            try:
                w = weather.fetch(self.cfg.weather, tz, self._session)
                with self._lock:
                    self._weather = w
                    self._errors.pop("Wetter", None)
            except Exception as exc:  # noqa: BLE001
                log.warning("Wetter: %s", exc)
                with self._lock:
                    self._errors["Wetter"] = "Wetter nicht erreichbar"

        with self._lock:
            self._updated = self.now()

    def snapshot(self) -> DashboardData:
        now = self.now()
        if self.cfg.demo:
            return replace(demo.sample_data(now, self.cfg.timezone), updated=self._updated or now)
        if self._updated is None:
            self.refresh()
        with self._lock:
            events = [e for evs in self._events.values() for e in evs]
            events.sort(key=lambda e: (e.start, not e.all_day, e.title))
            return DashboardData(
                now=now,
                events=events,
                tasks=list(self._tasks),
                weather=self._weather,
                errors=sorted(self._errors.values()),
                updated=self._updated,
            )

    # -- Hintergrund-Thread -----------------------------------------------
    def start(self) -> None:
        if self._thread:
            return

        def loop():
            while not self._stop.is_set():
                try:
                    self.refresh()
                except Exception:  # noqa: BLE001
                    log.exception("Aktualisierung fehlgeschlagen")
                self._stop.wait(self.cfg.cache_minutes * 60)

        self._thread = threading.Thread(target=loop, name="kobodash-refresh", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
