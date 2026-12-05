"""Web-Server mit TRMNL-kompatibler API für den Kobo.

Endpunkte (wie bei TRMNL „Bring Your Own Server“):
- ``GET  /api/setup``   – liefert dem Gerät seinen Token
- ``GET  /api/display`` – rendert den nächsten Bildschirm, liefert Bild-URL + Schlafdauer
- ``POST /api/log``     – nimmt Log-Zeilen vom Kobo an
- ``GET  /images/<f>``  – die gerenderten PNGs

Dazu für den Browser:
- ``GET /``                       – Vorschau aller Bildschirme + Gerätestatus
- ``GET /preview/<screen>.png``  – einen Bildschirm sofort rendern
"""

from __future__ import annotations

import hmac
import logging
import threading
import time as _time
from collections import deque
from dataclasses import replace
from datetime import datetime, timedelta
from html import escape
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory

from .config import SCREENS, Config, DeviceConfig
from .data import DataStore
from .models import DeviceStatus
from .render import render

log = logging.getLogger(__name__)

KEEP_IMAGES = 6


def seconds_until_wake(now: datetime, cfg: Config) -> int:
    """Schlafdauer bis zur nächsten Abfrage. Nachts bis zum Ende der Nachtruhe."""
    r = cfg.refresh
    if r.night_start and r.night_end and r.night_start != r.night_end:
        t = now.time()
        if r.night_start < r.night_end:
            in_night = r.night_start <= t < r.night_end
        else:  # über Mitternacht, z. B. 21:00–06:00
            in_night = t >= r.night_start or t < r.night_end
        if in_night:
            wake = now.replace(hour=r.night_end.hour, minute=r.night_end.minute, second=0, microsecond=0)
            if wake <= now:
                wake += timedelta(days=1)
            return max(r.seconds, int((wake - now).total_seconds()) + 30)
    return r.seconds


def create_app(cfg: Config, store: DataStore | None = None) -> Flask:
    app = Flask(__name__)
    store = store or DataStore(cfg)
    image_dir = (cfg.data_dir / "images").resolve()
    image_dir.mkdir(parents=True, exist_ok=True)

    lock = threading.Lock()
    rotation: dict[str, int] = {}
    statuses: dict[str, DeviceStatus] = {}
    device_logs: deque[str] = deque(maxlen=200)

    app.config["store"] = store

    def find_device() -> DeviceConfig:
        dev_id = request.headers.get("ID", "")
        token = request.headers.get("Access-Token", "")
        dev = cfg.device(dev_id)
        if dev is None and len(cfg.devices) == 1 and not dev_id:
            dev = cfg.devices[0]
        if dev is None:
            # Unbekannte ID: über den Token zuordnen
            dev = next((d for d in cfg.devices if d.token and hmac.compare_digest(d.token, token)), None)
        if dev is None:
            abort(401)
        if dev.token and not hmac.compare_digest(dev.token, token):
            abort(401)
        return dev

    def update_status(dev: DeviceConfig) -> DeviceStatus:
        h = request.headers

        def num(name, typ):
            try:
                return typ(h.get(name)) if h.get(name) not in (None, "") else None
            except ValueError:
                return None

        st = DeviceStatus(
            battery_percent=num("Percent-Charged", lambda v: int(float(v))),
            battery_voltage=num("Battery-Voltage", float),
            charging=h.get("Battery-Charging", "0") in ("1", "true"),
            rssi=num("RSSI", int),
            firmware=h.get("FW-Version", ""),
            last_seen=store.now(),
        )
        statuses[dev.id] = st
        return st

    def cleanup_images(prefix: str):
        files = sorted(image_dir.glob(f"{prefix}-*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[KEEP_IMAGES:]:
            old.unlink(missing_ok=True)

    @app.get("/api/setup")
    @app.get("/api/setup/")
    def setup():
        dev = find_device()
        return jsonify(status=200, api_key=dev.token, friendly_id=dev.id,
                       image_url=None, message="Willkommen beim Kobo-Dashboard")

    @app.get("/api/display")
    @app.get("/api/display/")
    def display():
        dev = find_device()
        st = update_status(dev)
        with lock:
            idx = rotation.get(dev.id, 0)
            rotation[dev.id] = idx + 1
        screen = dev.screens[idx % len(dev.screens)]
        data = replace(store.snapshot(), device=st)
        png = render(screen, data, dev, cfg)
        safe_id = "".join(ch for ch in dev.id if ch.isalnum() or ch in "-_") or "kobo"
        filename = f"{safe_id}-{screen}-{int(_time.time())}.png"
        (image_dir / filename).write_bytes(png)
        cleanup_images(safe_id)
        refresh = seconds_until_wake(data.now, cfg)
        log.info("%s: %s (Akku %s %%), nächste Abfrage in %s s", dev.id, screen, st.battery_percent, refresh)
        return jsonify(
            status=0,
            image_url=request.host_url.rstrip("/") + "/images/" + filename,
            filename=filename,
            refresh_rate=refresh,
            update_firmware=False,
            firmware_url=None,
            reset_firmware=False,
            special_function="none",
        )

    @app.post("/api/log")
    @app.post("/api/log/")
    def device_log():
        dev = find_device()
        payload = request.get_json(silent=True) or {}
        entries = payload.get("logs") or payload.get("log") or []
        for e in entries if isinstance(entries, list) else [entries]:
            msg = e.get("message") if isinstance(e, dict) else str(e)
            line = f"{store.now():%d.%m. %H:%M:%S} {dev.id}: {msg}"
            device_logs.append(line)
            log.info("Kobo-Log %s", line)
        return jsonify(status=200)

    @app.get("/images/<path:filename>")
    def images(filename):
        return send_from_directory(image_dir, filename, mimetype="image/png")

    @app.get("/preview/<screen>.png")
    def preview(screen):
        if screen not in SCREENS:
            abort(404)
        dev = cfg.device(request.args.get("device", "")) or cfg.devices[0]
        data = replace(store.snapshot(), device=statuses.get(dev.id))
        return app.response_class(render(screen, data, dev, cfg), mimetype="image/png",
                                  headers={"Cache-Control": "no-store"})

    @app.get("/")
    def index():
        snap = store.snapshot()
        rows = []
        for d in cfg.devices:
            st = statuses.get(d.id)
            seen = f"{st.last_seen:%d.%m. %H:%M}" if st and st.last_seen else "noch nie"
            akku = f"{st.battery_percent} %" if st and st.battery_percent is not None else "–"
            rows.append(f"<tr><td>{escape(d.id)}</td><td>{d.width}×{d.height}</td>"
                        f"<td>{escape(', '.join(d.screens))}</td><td>{seen}</td><td>{akku}</td></tr>")
        imgs = "".join(
            f'<figure><a href="/preview/{s}.png?device={escape(cfg.devices[0].id)}">'
            f'<img src="/preview/{s}.png?device={escape(cfg.devices[0].id)}" alt="{s}"></a>'
            f"<figcaption>{s}</figcaption></figure>"
            for s in cfg.devices[0].screens
        )
        errors = "".join(f"<li>{escape(e)}</li>" for e in snap.errors) or "<li>keine</li>"
        logs = escape("\n".join(list(device_logs)[-30:])) or "–"
        mode = " (Demo-Daten)" if cfg.demo else ""
        return f"""<!doctype html><html lang="de"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kobo-Dashboard</title>
<style>body{{font-family:system-ui,sans-serif;margin:2rem;max-width:1100px;color:#111}}
img{{width:100%;border:1px solid #999}}figure{{margin:0}}.grid{{display:grid;
grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:1.5rem}}table{{border-collapse:collapse}}
td,th{{border:1px solid #ccc;padding:.3rem .6rem;text-align:left}}pre{{background:#f4f4f4;padding:1rem;
overflow:auto}}</style>
<h1>Kobo-Dashboard{mode}</h1>
<p>Daten zuletzt geholt: {snap.updated:%d.%m.%Y %H:%M} · {len(snap.events)} Termine · {len(snap.tasks)} Aufgaben</p>
<h2>Geräte</h2><table><tr><th>ID</th><th>Auflösung</th><th>Bildschirme</th><th>Zuletzt gesehen</th>
<th>Akku</th></tr>{''.join(rows)}</table>
<h2>Probleme</h2><ul>{errors}</ul>
<h2>Vorschau</h2><div class="grid">{imgs}</div>
<h2>Kobo-Log</h2><pre>{logs}</pre></html>"""

    return app
