from datetime import datetime
from zoneinfo import ZoneInfo

from kobodash.config import TrelloBoardConfig, TrelloConfig
from kobodash.sources import google_ics, trello, weather

TZ = ZoneInfo("Europe/Berlin")

ICS = b"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Test//DE
BEGIN:VEVENT
UID:1
DTSTART:20261207T080000Z
DTEND:20261207T083000Z
RRULE:FREQ=WEEKLY;BYDAY=MO,WE
SUMMARY:Stand-up
LOCATION:Teams
END:VEVENT
BEGIN:VEVENT
UID:2
DTSTART;VALUE=DATE:20261208
DTEND;VALUE=DATE:20261210
SUMMARY:Urlaub
END:VEVENT
BEGIN:VEVENT
UID:3
DTSTART;TZID=Europe/Berlin:20261209T140000
DTEND;TZID=Europe/Berlin:20261209T150000
SUMMARY:Abgesagt
STATUS:CANCELLED
END:VEVENT
END:VCALENDAR
"""


def test_parse_ics_recurring_allday_cancelled():
    start = datetime(2026, 12, 7, tzinfo=TZ)
    end = datetime(2026, 12, 14, tzinfo=TZ)
    evs = google_ics.parse_ics(ICS, "Arbeit", start, end, TZ)
    titles = sorted(e.title for e in evs)
    assert titles == ["Stand-up", "Stand-up", "Urlaub"]
    standup = min((e for e in evs if e.title == "Stand-up"), key=lambda e: e.start)
    assert standup.start.hour == 9  # 08:00 UTC = 09:00 MEZ
    assert standup.location == "Teams"
    urlaub = next(e for e in evs if e.title == "Urlaub")
    assert urlaub.all_day
    assert urlaub.covers(datetime(2026, 12, 9).date())
    assert not urlaub.covers(datetime(2026, 12, 10).date())


def test_parse_ics_as_deadlines():
    start = datetime(2026, 12, 7, tzinfo=TZ)
    end = datetime(2026, 12, 14, tzinfo=TZ)
    evs = google_ics.parse_ics(ICS, "Trello", start, end, TZ, deadlines=True)
    assert all(e.is_deadline and not e.all_day for e in evs)


class FakeResp:
    def __init__(self, data, status=200):
        self._data = data
        self.status_code = status

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class FakeSession:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, params, headers))
        for suffix, data in self.routes.items():
            if url.endswith(suffix):
                return FakeResp(data)
        return FakeResp({}, 404)


def test_trello_lists_and_deadlines():
    routes = {
        "/members/me": {"id": "me"},
        "/boards/abc": {"name": "Vertrieb"},
        "/boards/abc/lists": [
            {"name": "Heute", "cards": [
                {"name": "Angebot", "due": "2026-12-08T16:00:00.000Z", "dueComplete": False,
                 "idMembers": ["me"], "labels": [{"name": "Wichtig"}]},
                {"name": "Fremde Karte", "due": None, "idMembers": ["other"]},
            ]},
            {"name": "Später", "cards": [
                {"name": "Erledigt", "due": "2026-12-09T10:00:00.000Z", "dueComplete": True, "idMembers": ["me"]},
                {"name": "Fällig", "due": "2026-12-10T10:00:00.000Z", "dueComplete": False, "idMembers": ["me"]},
            ]},
        ],
    }
    cfg = TrelloConfig(key="k", token="t", boards=[TrelloBoardConfig(id="abc", lists=["heute"])],
                       only_my_cards=True)
    session = FakeSession(routes)
    tasks, deadlines = trello.fetch(cfg, TZ, session)
    assert [t.title for t in tasks] == ["Angebot"]
    assert tasks[0].due.hour == 17
    assert tasks[0].labels == ["Wichtig"]
    assert sorted(d.title for d in deadlines) == ["Angebot", "Fällig"]
    # Zugangsdaten gehen im Header mit, nicht in der URL
    assert all("k" not in (p or {}).values() for _, p, _ in session.calls)
    assert 'oauth_token="t"' in session.calls[0][2]["Authorization"]


def test_weather_parse():
    w = weather.parse({
        "current": {"temperature_2m": 2.6, "weather_code": 61},
        "daily": {"time": ["2026-12-08"], "weather_code": [61], "temperature_2m_max": [4.0],
                  "temperature_2m_min": [-1.0], "precipitation_probability_max": [80]},
    }, "Stuttgart")
    assert w.current_temp == 2.6
    assert w.days[0].precip_prob == 80
    assert weather.describe(61) == "Leichter Regen"
    assert weather.symbol(73) == "❄"
