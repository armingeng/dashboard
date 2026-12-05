"""Gemeinsame Datentypen für alle Quellen."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional


@dataclass
class Event:
    """Ein Termin. Bei ganztägigen Terminen ist ``end`` exklusiv (wie in ICS)."""

    title: str
    start: datetime
    end: datetime
    all_day: bool = False
    calendar: str = ""
    location: str = ""
    # Trello-Karten mit Fälligkeit werden als "Deadline" im Kalender gezeigt
    is_deadline: bool = False

    def start_date(self) -> date:
        return self.start.date()

    def covers(self, day: date) -> bool:
        """True, wenn der Termin (auch teilweise) an ``day`` stattfindet."""
        if self.all_day:
            return self.start.date() <= day < self.end.date()
        if self.is_deadline:
            return self.start.date() == day
        end = self.end
        # Ein Termin bis exakt 00:00 gehört nicht mehr zum Folgetag
        end_day = end.date() if (end.hour, end.minute, end.second) != (0, 0, 0) else (
            end.date().fromordinal(end.date().toordinal() - 1)
        )
        return self.start.date() <= day <= max(end_day, self.start.date())


@dataclass
class Task:
    """Eine Aufgabe, z. B. eine Trello-Karte."""

    title: str
    list_name: str = ""
    board: str = ""
    due: Optional[datetime] = None
    done: bool = False
    labels: list[str] = field(default_factory=list)


@dataclass
class DayWeather:
    day: date
    code: int
    t_max: float
    t_min: float
    precip_prob: Optional[int] = None


@dataclass
class Weather:
    location: str
    current_temp: Optional[float]
    current_code: Optional[int]
    days: list[DayWeather] = field(default_factory=list)

    def for_day(self, day: date) -> Optional[DayWeather]:
        for d in self.days:
            if d.day == day:
                return d
        return None


@dataclass
class DeviceStatus:
    """Was der Kobo bei jeder Abfrage mitschickt."""

    battery_percent: Optional[int] = None
    battery_voltage: Optional[float] = None
    charging: bool = False
    rssi: Optional[int] = None
    firmware: str = ""
    last_seen: Optional[datetime] = None


@dataclass
class DashboardData:
    """Alles, was ein Bildschirm zum Zeichnen braucht."""

    now: datetime
    events: list[Event] = field(default_factory=list)
    tasks: list[Task] = field(default_factory=list)
    weather: Optional[Weather] = None
    errors: list[str] = field(default_factory=list)
    updated: Optional[datetime] = None
    device: Optional[DeviceStatus] = None
