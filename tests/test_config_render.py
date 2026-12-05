from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from kobodash import config as config_mod
from kobodash.demo import sample_data
from kobodash.models import DeviceStatus
from kobodash.render import render
from kobodash.render.common import status_texts

TZ = ZoneInfo("Europe/Berlin")


def test_env_expansion(monkeypatch):
    monkeypatch.setenv("ICS_ARBEIT", "https://example.com/secret.ics")
    monkeypatch.setenv("TRELLO_KEY", "k")
    monkeypatch.setenv("TRELLO_TOKEN", "t")
    cfg = config_mod.from_dict({
        "google": {"calendars": [{"name": "Arbeit", "ics_url": "${ICS_ARBEIT}"}, {"name": "leer", "ics_url": ""}]},
        "trello": {"boards": [{"id": "abc", "lists": ["Heute"]}]},
    })
    assert [c.ics_url for c in cfg.calendars] == ["https://example.com/secret.ics"]
    assert cfg.trello.enabled and cfg.trello.key == "k"
    assert cfg.devices[0].width == 1440


def test_invalid_screen():
    with pytest.raises(config_mod.ConfigError):
        config_mod.from_dict({"screens": ["kaffee"]})


@pytest.mark.parametrize("size", [(1440, 1920), (1920, 1440), (758, 1024), (1072, 1448)])
@pytest.mark.parametrize("screen", ["today", "week"])
@pytest.mark.parametrize("hour", [7, 10, 23])
def test_render_all_sizes(size, screen, hour):
    cfg = config_mod.from_dict({"display": {"width": size[0], "height": size[1]}})
    data = sample_data(datetime(2026, 12, 8, hour, 0, tzinfo=TZ), TZ)
    png = render(screen, data, cfg.devices[0], cfg)
    assert png[:4] == b"\x89PNG"


def test_render_empty_day():
    cfg = config_mod.from_dict({})
    from kobodash.models import DashboardData
    data = DashboardData(now=datetime(2026, 12, 8, 10, tzinfo=TZ))
    for s in ("today", "week"):
        assert render(s, data, cfg.devices[0], cfg)[:4] == b"\x89PNG"


def test_low_battery_warning():
    data = sample_data(datetime(2026, 12, 8, 10, tzinfo=TZ), TZ)
    data.device = DeviceStatus(battery_percent=9)
    _, right, warn = status_texts(data)
    assert "Akku 9 %" in right and "bitte laden" in warn


def test_env_file_next_to_config(tmp_path, monkeypatch):
    monkeypatch.delenv("ICS_TEST_X", raising=False)
    (tmp_path / "kobodash.env").write_text("# Kommentar\nICS_TEST_X=https://example.com/a.ics\n")
    (tmp_path / "config.yaml").write_text(
        "google:\n  calendars:\n    - name: A\n      ics_url: ${ICS_TEST_X}\n")
    cfg = config_mod.load(str(tmp_path / "config.yaml"))
    assert cfg.calendars[0].ics_url == "https://example.com/a.ics"
