from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from PIL import Image
import io

from kobodash import config as config_mod
from kobodash.data import DataStore
from kobodash.server import create_app, seconds_until_wake

TZ = ZoneInfo("Europe/Berlin")


@pytest.fixture
def cfg(tmp_path):
    return config_mod.from_dict({
        "demo": True,
        "data_dir": str(tmp_path),
        "device": {"id": "kobo-forma", "token": "geheim"},
        "screens": ["today", "week"],
        "refresh": {"seconds": 900, "night_start": "21:00", "night_end": "06:00"},
    })


@pytest.fixture
def client(cfg):
    store = DataStore(cfg)
    store.now = lambda: datetime(2026, 12, 8, 10, 20, tzinfo=TZ)
    return create_app(cfg, store).test_client()


HEADERS = {"ID": "kobo-forma", "Access-Token": "geheim", "Percent-Charged": "12", "RSSI": "-60"}


def test_display_rotates_and_serves_png(client):
    r1 = client.get("/api/display", headers=HEADERS).get_json()
    r2 = client.get("/api/display", headers=HEADERS).get_json()
    assert r1["status"] == 0 and r1["refresh_rate"] == 900
    assert "-today-" in r1["filename"] and "-week-" in r2["filename"]
    img = client.get(r1["image_url"].replace("http://localhost", ""))
    assert img.status_code == 200
    im = Image.open(io.BytesIO(img.data))
    assert im.size == (1440, 1920) and im.mode == "L"


def test_wrong_token_rejected(client):
    assert client.get("/api/display", headers={"ID": "kobo-forma", "Access-Token": "x"}).status_code == 401
    assert client.get("/api/display", headers={"ID": "anders", "Access-Token": "x"}).status_code == 401


def test_setup_and_log(client):
    r = client.get("/api/setup", headers=HEADERS).get_json()
    assert r["api_key"] == "geheim" and r["friendly_id"] == "kobo-forma"
    r = client.post("/api/log", headers=HEADERS, json={"logs": [{"message": "hallo", "creation_timestamp": 1}]})
    assert r.status_code == 200
    client.get("/api/display", headers=HEADERS)
    page = client.get("/").get_data(as_text=True)
    assert "hallo" in page and "12 %" in page


def test_preview(client):
    for s in ("today", "week"):
        r = client.get(f"/preview/{s}.png")
        assert r.status_code == 200 and r.data[:4] == b"\x89PNG"
    assert client.get("/preview/gibtsnicht.png").status_code == 404


def test_night_sleeps_until_morning(cfg):
    assert seconds_until_wake(datetime(2026, 12, 8, 12, 0, tzinfo=TZ), cfg) == 900
    late = seconds_until_wake(datetime(2026, 12, 8, 22, 0, tzinfo=TZ), cfg)
    assert late == 8 * 3600 + 30
    early = seconds_until_wake(datetime(2026, 12, 9, 5, 50, tzinfo=TZ), cfg)
    assert early == 900  # nie kürzer als das normale Intervall
