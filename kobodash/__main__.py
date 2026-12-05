"""Kommandozeile.

    python -m kobodash serve   [--config PFAD] [--host 0.0.0.0] [--port 8080] [--demo]
    python -m kobodash render  [--config PFAD] [--demo] [--screen today] [--out bild.png]
    python -m kobodash check   [--config PFAD]   # Quellen testen, ohne zu rendern
"""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from . import config as config_mod
from .data import DataStore
from .render import render


def _load(args) -> config_mod.Config:
    if args.demo and not args.config:
        try:
            cfg = config_mod.load()
        except config_mod.ConfigError:
            cfg = config_mod.from_dict({})
    else:
        cfg = config_mod.load(args.config)
    if args.demo:
        cfg = replace(cfg, demo=True)
    return cfg


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="kobodash", description="E-Ink-Dashboard für Kobo (TRMNL-kompatibel)")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--config", help="Pfad zur config.yaml")
        sp.add_argument("--demo", action="store_true", help="Beispieldaten statt echter Quellen")

    s = sub.add_parser("serve", help="Server starten")
    common(s)
    s.add_argument("--host", default="0.0.0.0")
    s.add_argument("--port", type=int, default=8080)

    r = sub.add_parser("render", help="Einen Bildschirm als PNG speichern")
    common(r)
    r.add_argument("--screen", default="today", choices=config_mod.SCREENS)
    r.add_argument("--device", help="Geräte-ID aus der Konfiguration")
    r.add_argument("--width", type=int)
    r.add_argument("--height", type=int)
    r.add_argument("--out", default="dashboard.png")
    r.add_argument("--now", help="Uhrzeit festlegen, z. B. 2026-12-08T10:15 (für Tests/Screenshots)")

    c = sub.add_parser("check", help="Alle Quellen einmal abrufen und Ergebnis zeigen")
    common(c)

    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    try:
        cfg = _load(args)
    except config_mod.ConfigError as exc:
        print(f"Konfigurationsfehler: {exc}", file=sys.stderr)
        return 2

    if args.cmd == "serve":
        from waitress import serve

        from .server import create_app

        store = DataStore(cfg)
        store.start()
        app = create_app(cfg, store)
        print(f"Kobo-Dashboard läuft auf http://{args.host}:{args.port}/")
        serve(app, host=args.host, port=args.port, threads=4)
        return 0

    store = DataStore(cfg)
    if getattr(args, "now", None):
        fixed = datetime.fromisoformat(args.now)
        fixed = fixed.replace(tzinfo=cfg.timezone) if fixed.tzinfo is None else fixed
        store.now = lambda: fixed  # type: ignore[method-assign]
    store.refresh()
    data = store.snapshot()

    if args.cmd == "check":
        print(f"Termine: {sum(1 for e in data.events if not e.is_deadline)}")
        print(f"Trello-Fälligkeiten: {sum(1 for e in data.events if e.is_deadline)}")
        print(f"Aufgaben: {len(data.tasks)}")
        print(f"Wetter: {'ja' if data.weather else 'nein'}")
        for e in data.errors:
            print(f"FEHLER: {e}")
        return 1 if data.errors else 0

    dev = cfg.device(args.device) if args.device else cfg.devices[0]
    if dev is None:
        print(f"Gerät {args.device!r} nicht in der Konfiguration", file=sys.stderr)
        return 2
    if args.width or args.height:
        dev = replace(dev, width=args.width or dev.width, height=args.height or dev.height)
    Path(args.out).write_bytes(render(args.screen, data, dev, cfg))
    print(f"Gespeichert: {args.out} ({dev.width}×{dev.height})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
