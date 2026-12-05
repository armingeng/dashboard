"""Bildschirme rendern. Neue Bildschirme hier eintragen (siehe README)."""

from __future__ import annotations

from ..config import Config, DeviceConfig
from ..models import DashboardData
from .common import Canvas
from .today import render_today
from .week import render_week


def render(screen: str, data: DashboardData, device: DeviceConfig, cfg: Config) -> bytes:
    c = Canvas(device.width, device.height, cfg.font_regular, cfg.font_bold)
    if screen == "today":
        render_today(c, data)
    elif screen == "week":
        render_week(c, data, cfg.week_start, cfg.compact_weekend)
    else:
        raise ValueError(f"Unbekannter Bildschirm: {screen}")
    return c.to_png()
