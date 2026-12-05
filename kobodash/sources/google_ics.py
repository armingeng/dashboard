"""Google Calendar über die „geheime Adresse im iCal-Format“ (ICS) lesen.

Kein OAuth nötig: Der ICS-Link ist ein privater, nur lesbarer Feed. Er
funktioniert genauso mit Outlook, iCloud oder Nextcloud.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import icalendar
import recurring_ical_events
import requests

from ..models import Event

TIMEOUT = 20


def _to_dt(value, tz: ZoneInfo) -> tuple[datetime, bool]:
    """ICS-Datum in eine zeitzonenbewusste Ortszeit umwandeln."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=tz)
        return value.astimezone(tz), False
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=tz), True
    raise TypeError(f"Unerwarteter Datumstyp: {type(value)!r}")


def parse_ics(text: str | bytes, calendar_name: str, start: datetime, end: datetime, tz: ZoneInfo,
              deadlines: bool = False) -> list[Event]:
    cal = icalendar.Calendar.from_ical(text)
    events: list[Event] = []
    for comp in recurring_ical_events.of(cal).between(start, end):
        if str(comp.get("STATUS", "")).upper() == "CANCELLED":
            continue
        # Als "frei" markierte Erinnerungen bleiben drin; Absagen fliegen raus
        dtstart = comp.get("DTSTART")
        if dtstart is None:
            continue
        s, all_day = _to_dt(dtstart.dt, tz)
        dtend = comp.get("DTEND")
        if dtend is not None:
            e, _ = _to_dt(dtend.dt, tz)
        elif comp.get("DURATION") is not None:
            e = s + comp.get("DURATION").dt
        else:
            e = s + (timedelta(days=1) if all_day else timedelta(0))
        events.append(
            Event(
                title=str(comp.get("SUMMARY", "")).strip() or "(ohne Titel)",
                start=s,
                end=e,
                all_day=all_day,
                calendar=calendar_name,
                location=str(comp.get("LOCATION", "") or "").strip(),
            )
        )
        if deadlines:
            ev = events[-1]
            ev.is_deadline = True
            ev.all_day = False
            # Ganztägige Fälligkeit: als "fällig am Tag" um 00:00 führen
            ev.end = ev.start
    return events


def fetch(url: str, calendar_name: str, start: datetime, end: datetime, tz: ZoneInfo,
          session: requests.Session | None = None, deadlines: bool = False) -> list[Event]:
    http = session or requests
    resp = http.get(url, timeout=TIMEOUT)
    resp.raise_for_status()
    return parse_ics(resp.content, calendar_name, start, end, tz, deadlines)
