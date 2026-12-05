"""Beispieldaten, damit man das Layout ohne Zugangsdaten ansehen kann."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .models import DashboardData, DayWeather, Event, Task, Weather


def sample_data(now: datetime, tz: ZoneInfo) -> DashboardData:
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    monday = today - timedelta(days=today.weekday())

    def at(day_offset: int, h: int, m: int = 0, base=today) -> datetime:
        return (base + timedelta(days=day_offset)).replace(hour=h, minute=m)

    events = [
        Event("Urlaub Kollegin Sabine", at(0, 0), at(2, 0), all_day=True, calendar="Team"),
        Event("Stand-up", at(0, 8, 30), at(0, 8, 45), calendar="Arbeit", location="Teams"),
        Event("Kundentermin Müller GmbH", at(0, 10), at(0, 11, 30), calendar="Arbeit",
              location="Besprechungsraum 2"),
        Event("Mittagessen mit Tom", at(0, 12, 30), at(0, 13, 30), calendar="Privat"),
        Event("Angebot Projekt Nord prüfen", at(0, 14), at(0, 15), calendar="Arbeit"),
        Event("Wochenplanung mit dem Team, inkl. Rückblick auf die letzten Sprints",
              at(0, 15, 30), at(0, 16, 30), calendar="Arbeit", location="Teams"),
        Event("Zahnarzt", at(1, 9), at(1, 10), calendar="Privat"),
        Event("Workshop Prozessoptimierung", at(2, 9), at(2, 16), calendar="Arbeit", location="Stuttgart"),
        Event("Präsentation Quartalszahlen", at(3, 11), at(3, 12), calendar="Arbeit"),
        Event("Feierabendrunde", at(4, 17), at(4, 19), calendar="Privat"),
        Event("Messe Stuttgart", at(5, 0), at(7, 0), all_day=True, calendar="Arbeit"),
        Event("Angebot Projekt Nord abschicken", at(1, 17), at(1, 17), calendar="Trello · Vertrieb",
              is_deadline=True),
        Event("Rechnung Oktober", at(-1, 12), at(-1, 12), calendar="Trello · Büro", is_deadline=True),
    ]
    # Ein paar Termine in der ganzen aktuellen Woche, damit die Wochenansicht voll ist
    for d in range(7):
        day = monday + timedelta(days=d)
        if day.weekday() < 5 and day.date() != today.date():
            events.append(Event("Stand-up", day.replace(hour=8, minute=30), day.replace(hour=8, minute=45),
                                calendar="Arbeit"))
    events.append(Event("Jour fixe Vertrieb", at(0, 9, base=monday + timedelta(days=1)),
                        at(0, 10, base=monday + timedelta(days=1)), calendar="Arbeit"))
    events.sort(key=lambda e: (e.start, not e.all_day, e.title))

    tasks = [
        Task("Angebot Projekt Nord abschicken", "Heute", "Vertrieb", due=at(1, 17)),
        Task("Rechnung Oktober", "Heute", "Büro", due=at(-1, 12)),
        Task("Rückruf Frau Schmidt", "Heute", "Vertrieb"),
        Task("Folien für Quartalszahlen", "Heute", "Büro", due=at(3, 9)),
        Task("Reisekosten einreichen", "Heute", "Büro", done=True),
        Task("Urlaubsplanung 2027 abstimmen", "Diese Woche", "Büro"),
        Task("Neue Mitarbeiterin einarbeiten", "Diese Woche", "Team"),
    ]

    weather = Weather(
        location="Stuttgart",
        current_temp=3.4,
        current_code=3,
        days=[
            DayWeather((today + timedelta(days=i)).date(), code, tmax, tmin, prob)
            for i, (code, tmax, tmin, prob) in enumerate([
                (3, 5.2, -0.8, 20), (61, 6.0, 1.5, 70), (2, 4.1, -2.0, 10), (0, 3.0, -4.2, 0),
                (71, 1.2, -3.0, 60), (80, 7.5, 2.0, 50), (1, 6.1, 0.0, 5), (3, 5.0, 1.0, 20),
            ])
        ],
    )
    return DashboardData(now=now, events=events, tasks=tasks, weather=weather, updated=now)
