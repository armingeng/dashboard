"""Zeichen-Hilfen: Schriften, Textumbruch, deutsche Datumsnamen."""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
WEEKDAYS_SHORT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
MONTHS = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
          "September", "Oktober", "November", "Dezember"]

BLACK = 0
DARK = 70
MID = 120
LIGHT = 200
FAINT = 230
WHITE = 255

REGULAR_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/Library/Fonts/Arial.ttf",
    "C:/Windows/Fonts/arial.ttf",
]
BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def _first_existing(paths: list[str]) -> Optional[str]:
    for p in paths:
        if p and Path(p).is_file():
            return p
    return None


@lru_cache(maxsize=128)
def _font(path: Optional[str], size: int) -> ImageFont.FreeTypeFont:
    if path:
        return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def format_date_long(d: date) -> str:
    return f"{d.day}. {MONTHS[d.month - 1]} {d.year}"


def format_time(dt: datetime) -> str:
    return dt.strftime("%H:%M")


def iso_week(d: date) -> int:
    return d.isocalendar()[1]


def temp(t: Optional[float]) -> str:
    if t is None:
        return ""
    v = round(t)
    return f"{0 if v == 0 else v}°"


@dataclass
class Canvas:
    """Ein Graustufenbild mit Schriften, die zur Auflösung passen."""

    width: int
    height: int
    font_regular: Optional[str] = None
    font_bold: Optional[str] = None

    def __post_init__(self):
        self.image = Image.new("L", (self.width, self.height), WHITE)
        self.draw = ImageDraw.Draw(self.image)
        # Alle Maße sind für 1440 px Breite (Kobo Forma hochkant) entworfen
        self.scale = min(self.width, self.height) / 1440
        self._regular = _first_existing([self.font_regular or ""] + REGULAR_CANDIDATES)
        self._bold = _first_existing([self.font_bold or ""] + BOLD_CANDIDATES) or self._regular

    @property
    def landscape(self) -> bool:
        return self.width > self.height

    def px(self, value: float) -> int:
        return int(round(value * self.scale))

    def font(self, size: float, bold: bool = False) -> ImageFont.FreeTypeFont:
        return _font(self._bold if bold else self._regular, max(8, self.px(size)))

    # -- Text ---------------------------------------------------------------
    def text_width(self, text: str, font) -> int:
        return int(self.draw.textlength(text, font=font))

    def line_height(self, font) -> int:
        ascent, descent = font.getmetrics()
        return int((ascent + descent) * 1.12)

    def ellipsize(self, text: str, font, max_width: int) -> str:
        if self.text_width(text, font) <= max_width:
            return text
        ell = "…"
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.text_width(text[:mid].rstrip() + ell, font) <= max_width:
                lo = mid
            else:
                hi = mid - 1
        return text[:lo].rstrip() + ell

    def wrap(self, text: str, font, max_width: int, max_lines: int = 2) -> list[str]:
        words = text.split()
        lines: list[str] = []
        current = ""
        for i, word in enumerate(words):
            candidate = f"{current} {word}".strip()
            if self.text_width(candidate, font) <= max_width:
                current = candidate
                continue
            if current:
                lines.append(current)
            current = word
            if len(lines) == max_lines - 1:
                rest = " ".join(words[i:])
                lines.append(self.ellipsize(rest, font, max_width))
                return lines
        if current:
            lines.append(self.ellipsize(current, font, max_width))
        return lines[:max_lines] or [""]

    def text(self, xy, text: str, font, fill=BLACK, anchor="la"):
        self.draw.text(xy, text, font=font, fill=fill, anchor=anchor)

    # -- Ausgabe ------------------------------------------------------------
    def to_png(self, levels: int = 16) -> bytes:
        img = self.image
        if levels and levels < 256:
            step = 255 / (levels - 1)
            lut = [int(round(round(v / step) * step)) for v in range(256)]
            img = img.point(lut)
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue()


def header_band(c: Canvas, title: str, subtitle: str, height: float, right_lines: list[tuple[str, object]]):
    """Schwarzer Kopfbalken mit weißer Schrift. ``right_lines`` = [(Text, Font)]."""
    h = c.px(height)
    m = c.px(64)
    c.draw.rectangle([0, 0, c.width, h], fill=BLACK)
    f_title = c.font(104, bold=True)
    f_sub = c.font(50)
    title_h = c.line_height(f_title)
    sub_h = c.line_height(f_sub)
    top = (h - title_h - sub_h) // 2
    c.text((m, top), title, f_title, fill=WHITE)
    c.text((m, top + title_h), subtitle, f_sub, fill=LIGHT)

    y = (h - sum(c.line_height(f) for _, f in right_lines)) // 2
    for text, f in right_lines:
        c.text((c.width - m, y), text, f, fill=WHITE, anchor="ra")
        y += c.line_height(f)
    return h


def footer(c: Canvas, left: str, right: str, warn: str = "") -> int:
    """Fußzeile; gibt ihre Höhe zurück."""
    f = c.font(34)
    m = c.px(64)
    lh = c.line_height(f)
    h = lh + c.px(36)
    y = c.height - h
    c.draw.line([m, y, c.width - m, y], fill=LIGHT, width=max(1, c.px(3)))
    ty = y + c.px(18)
    right_w = c.text_width(right, f)
    if warn:
        fb = c.font(34, bold=True)
        c.text((m, ty), c.ellipsize(warn, fb, c.width - 2 * m - right_w - c.px(40)), fb, fill=BLACK)
    else:
        c.text((m, ty), c.ellipsize(left, f, c.width - 2 * m - right_w - c.px(40)), f, fill=MID)
    c.text((c.width - m, ty), right, f, fill=MID, anchor="ra")
    return h


def status_texts(data) -> tuple[str, str, str]:
    """(links, rechts, Warnung) für die Fußzeile."""
    right = f"Stand {format_time(data.updated or data.now)}"
    warn = ""
    dev = data.device
    if dev and dev.battery_percent is not None:
        right = f"Akku {dev.battery_percent} % · " + right
        if dev.battery_percent <= 15 and not dev.charging:
            warn = f"Akku fast leer ({dev.battery_percent} %) – bitte laden"
    if data.errors and not warn:
        warn = " · ".join(data.errors)
    return "", right, warn
