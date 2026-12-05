"""Trello-Karten über die REST-API lesen (API-Key + Token, nur Lesezugriff).

Pro Board kann man festlegen,
- welche Listen als Aufgabenliste angezeigt werden (z. B. „Heute“, „Diese Woche“),
- ob Karten mit Fälligkeitsdatum als Deadline im Kalender erscheinen.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from ..config import TrelloConfig
from ..models import Event, Task

API = "https://api.trello.com/1"
TIMEOUT = 20


def _parse_due(value: str | None, tz: ZoneInfo) -> datetime | None:
    if not value:
        return None
    # Trello liefert z. B. "2026-12-07T14:00:00.000Z"
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(tz)


def _get(http, path: str, cfg: TrelloConfig, **params):
    resp = http.get(
        f"{API}{path}",
        params=params,
        headers={"Authorization": f'OAuth oauth_consumer_key="{cfg.key}", oauth_token="{cfg.token}"'},
        timeout=TIMEOUT,
    )
    if resp.status_code == 401:
        raise RuntimeError("Trello: Key oder Token ungültig")
    if resp.status_code == 404:
        raise RuntimeError(f"Trello: {path} nicht gefunden (Board-ID prüfen)")
    resp.raise_for_status()
    return resp.json()


def fetch(cfg: TrelloConfig, tz: ZoneInfo, session: requests.Session | None = None) -> tuple[list[Task], list[Event]]:
    """Gibt (Aufgaben aus den gewählten Listen, Deadlines) zurück."""
    http = session or requests
    my_id = None
    if cfg.only_my_cards:
        my_id = _get(http, "/members/me", cfg, fields="id")["id"]

    tasks: list[Task] = []
    deadlines: list[Event] = []
    for board in cfg.boards:
        info = _get(http, f"/boards/{board.id}", cfg, fields="name")
        board_name = info.get("name", "")
        lists = _get(
            http,
            f"/boards/{board.id}/lists",
            cfg,
            cards="open",
            card_fields="name,due,dueComplete,idMembers,labels",
            fields="name",
            filter="open",
        )
        wanted = {name.strip().lower() for name in board.lists}
        for lst in lists:
            list_name = lst.get("name", "")
            in_task_list = list_name.strip().lower() in wanted
            for card in lst.get("cards") or []:
                if my_id and my_id not in (card.get("idMembers") or []):
                    continue
                due = _parse_due(card.get("due"), tz)
                done = bool(card.get("dueComplete"))
                if in_task_list:
                    tasks.append(Task(
                        title=card.get("name", "").strip(),
                        list_name=list_name,
                        board=board_name,
                        due=due,
                        done=done,
                        labels=[lab.get("name", "") for lab in card.get("labels") or [] if lab.get("name")],
                    ))
                if board.due_cards and due and not done:
                    deadlines.append(Event(
                        title=card.get("name", "").strip(),
                        start=due,
                        end=due,
                        calendar=f"Trello · {board_name}",
                        is_deadline=True,
                    ))
    return tasks, deadlines
