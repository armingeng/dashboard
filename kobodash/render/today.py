"""Tagesansicht: Termine von heute, Trello-Aufgaben, Ausblick auf morgen."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable

from ..models import DashboardData, Event, Task
from ..sources.weather import describe
from .common import (BLACK, DARK, FAINT, LIGHT, MID, WEEKDAYS, WEEKDAYS_SHORT, WHITE, Canvas, footer,
                     format_date_long, format_time, header_band, iso_week, status_texts, temp)


@dataclass
class Item:
    height: int
    draw: Callable[[int, int, int], None]  # (x, y, width)


def weather_header_lines(c: Canvas, data: DashboardData):
    w = data.weather
    if not w:
        return []
    lines = []
    if w.current_temp is not None:
        lines.append((temp(w.current_temp), c.font(96, bold=True)))
    today = w.for_day(data.now.date())
    desc = describe(w.current_code if w.current_code is not None else (today.code if today else None))
    if desc:
        lines.append((desc, c.font(42)))
    if today:
        lines.append((f"↑ {temp(today.t_max)}   ↓ {temp(today.t_min)}", c.font(42)))
    return lines


def section_heading(c: Canvas, text: str, extra: str = "") -> Item:
    f = c.font(44, bold=True)
    fe = c.font(36)
    h = c.line_height(f) + c.px(14)

    def draw(x, y, w):
        c.text((x, y), text.upper(), f, fill=BLACK)
        if extra:
            c.text((x + w, y + c.px(6)), extra, fe, fill=MID, anchor="ra")
        ly = y + c.line_height(f) + c.px(2)
        c.draw.line([x, ly, x + w, ly], fill=BLACK, width=max(2, c.px(4)))

    return Item(h, draw)


def all_day_item(c: Canvas, ev: Event, width: int) -> Item:
    f = c.font(46, bold=True)
    fl = c.font(32)
    pad = c.px(16)
    label = "GANZTÄGIG"
    label_w = c.text_width(label, fl) + c.px(30)
    h = c.line_height(f) + 2 * pad
    span = ""
    if (ev.end - ev.start).days > 1:
        last = ev.end - timedelta(days=1)
        span = f"  (bis {WEEKDAYS_SHORT[last.weekday()]} {last.day}.{last.month}.)"

    def draw(x, y, w):
        c.draw.rounded_rectangle([x, y + c.px(6), x + w, y + h - c.px(6)], radius=c.px(14),
                                 outline=BLACK, width=max(2, c.px(3)))
        c.text((x + pad + c.px(4), y + h // 2), label, fl, fill=MID, anchor="lm")
        title = c.ellipsize(ev.title + span, f, w - label_w - 2 * pad)
        c.text((x + label_w + pad, y + h // 2), title, f, fill=BLACK, anchor="lm")

    return Item(h + c.px(6), draw)


def event_item(c: Canvas, ev: Event, now: datetime, width: int) -> Item:
    f_time = c.font(48, bold=True)
    f_end = c.font(36)
    f_title = c.font(50, bold=True)
    f_meta = c.font(36)
    time_w = c.px(220)
    pad = c.px(20)
    text_w = width - time_w - c.px(24)
    lines = c.wrap(ev.title, f_title, text_w, max_lines=2)
    meta = " · ".join(p for p in (ev.calendar, ev.location) if p)
    meta = c.ellipsize(meta, f_meta, text_w) if meta else ""
    h = 2 * pad + len(lines) * c.line_height(f_title) + (c.line_height(f_meta) if meta else 0)
    h = max(h, 2 * pad + c.line_height(f_time) + c.line_height(f_end))
    running = ev.start <= now < ev.end
    past = ev.end <= now

    def draw(x, y, w):
        fg, sub = BLACK, MID
        if running:
            c.draw.rounded_rectangle([x - c.px(16), y + c.px(4), x + w + c.px(16), y + h - c.px(4)],
                                     radius=c.px(14), fill=BLACK)
            fg, sub = WHITE, LIGHT
        elif past:
            fg, sub = MID, LIGHT
        ty = y + pad
        c.text((x, ty), format_time(ev.start), f_time, fill=fg)
        if ev.end > ev.start:
            c.text((x, ty + c.line_height(f_time)), format_time(ev.end), f_end, fill=sub)
        tx = x + time_w
        for line in lines:
            c.text((tx, ty), line, f_title, fill=fg)
            ty += c.line_height(f_title)
        if meta:
            c.text((tx, ty), meta, f_meta, fill=sub)
        if not running:
            c.draw.line([x, y + h - 1, x + w, y + h - 1], fill=FAINT, width=max(1, c.px(2)))

    return Item(h, draw)


def past_item(c: Canvas, ev: Event, width: int) -> Item:
    """Vergangene Termine einzeilig und grau, damit der Rest des Tages Platz hat."""
    f = c.font(38)
    fb = c.font(38, bold=True)
    time_w = c.px(220)
    h = c.line_height(f) + c.px(10)

    def draw(x, y, w):
        c.text((x, y + c.px(4)), format_time(ev.start), fb, fill=LIGHT)
        c.text((x + time_w, y + c.px(4)), c.ellipsize(ev.title, f, w - time_w), f, fill=MID)

    return Item(h, draw)


def due_label(task: Task, now: datetime) -> tuple[str, bool]:
    """(Text, hervorheben?) für die Fälligkeit einer Aufgabe."""
    if not task.due or task.done:
        return "", False
    d = task.due
    today = now.date()
    if d < now and d.date() < today:
        return "überfällig", True
    if d.date() == today:
        return ("fällig " + format_time(d)) if (d.hour, d.minute) != (0, 0) else "fällig heute", True
    if d.date() == today + timedelta(days=1):
        return "morgen", False
    if (d.date() - today).days < 7:
        return f"{WEEKDAYS_SHORT[d.weekday()]} {d.day}.{d.month}.", False
    return f"{d.day}.{d.month}.", False


def task_item(c: Canvas, task: Task, now: datetime, width: int) -> Item:
    f = c.font(46)
    f_tag = c.font(34, bold=True)
    box = c.px(42)
    pad = c.px(14)
    tag, urgent = due_label(task, now)
    tag_w = c.text_width(tag, f_tag) + c.px(36) if tag else 0
    text_w = width - box - c.px(28) - tag_w - c.px(10)
    lines = c.wrap(task.title, f, text_w, max_lines=2)
    lh = c.line_height(f)
    h = 2 * pad + len(lines) * lh

    def draw(x, y, w):
        fg = MID if task.done else BLACK
        by = y + pad + (lh - box) // 2
        c.draw.rectangle([x, by, x + box, by + box], outline=fg, width=max(2, c.px(4)))
        if task.done:
            c.draw.line([x + c.px(8), by + box // 2, x + box // 2 - c.px(2), by + box - c.px(8),
                         x + box - c.px(6), by + c.px(6)], fill=fg, width=max(2, c.px(5)))
        ty = y + pad
        for line in lines:
            c.text((x + box + c.px(28), ty), line, f, fill=fg)
            if task.done:
                lw = c.text_width(line, f)
                sy = ty + lh // 2
                c.draw.line([x + box + c.px(28), sy, x + box + c.px(28) + lw, sy], fill=fg,
                            width=max(1, c.px(3)))
            ty += lh
        if tag:
            tx2 = x + w
            ty2 = y + pad + lh // 2
            tw = c.text_width(tag, f_tag)
            if urgent:
                c.draw.rounded_rectangle([tx2 - tw - c.px(32), ty2 - c.px(26), tx2, ty2 + c.px(26)],
                                         radius=c.px(10), fill=BLACK)
                c.text((tx2 - c.px(16), ty2), tag, f_tag, fill=WHITE, anchor="rm")
            else:
                c.text((tx2, ty2), tag, f_tag, fill=DARK, anchor="rm")

    return Item(h, draw)


def more_item(c: Canvas, count: int) -> Item:
    f = c.font(38)
    h = c.line_height(f) + c.px(10)

    def draw(x, y, w):
        c.text((x, y + c.px(8)), f"+ {count} weitere", f, fill=MID)

    return Item(h, draw)


def empty_item(c: Canvas, text: str) -> Item:
    f = c.font(42)
    h = c.line_height(f) + c.px(30)

    def draw(x, y, w):
        c.text((x, y + c.px(18)), text, f, fill=MID)

    return Item(h, draw)


def fit(c: Canvas, items: list[Item], x: int, y: int, w: int, max_h: int, fixed: int = 1) -> int:
    """Zeichnet so viele Elemente wie passen; ``fixed`` = Überschrift(en) am Anfang."""
    used = 0
    for i, it in enumerate(items):
        remaining = len(items) - i - 1
        more = more_item(c, remaining + 1)
        reserve = more.height if remaining > 0 else 0
        if i >= fixed and used + it.height + reserve > max_h:
            if used + more.height <= max_h:
                more.draw(x, y + used, w)
                used += more.height
            break
        it.draw(x, y + used, w)
        used += it.height
    return used


def total(items: list[Item]) -> int:
    return sum(i.height for i in items)


def collect_tasks(data: DashboardData) -> list[Task]:
    now = data.now
    tasks = list(data.tasks)
    titles = {t.title for t in tasks}
    # Fällige Trello-Karten, die in keiner angezeigten Liste stehen, trotzdem zeigen
    for ev in data.events:
        if ev.is_deadline and ev.title not in titles and ev.start.date() <= now.date():
            tasks.append(Task(ev.title, list_name="Fällig", board=ev.calendar, due=ev.start))

    def key(t: Task):
        _, urgent = due_label(t, now)
        return (t.done, not urgent, t.due is None, t.due or now)

    return sorted(tasks, key=key)


def render_today(c: Canvas, data: DashboardData) -> Canvas:
    now = data.now
    day = now.date()
    m = c.px(64)

    header_h = header_band(
        c,
        WEEKDAYS[day.weekday()],
        f"{format_date_long(day)} · KW {iso_week(day)}",
        300,
        weather_header_lines(c, data),
    )
    left, right, warn = status_texts(data)

    todays = [e for e in data.events if e.covers(day) and not e.is_deadline]
    all_day = [e for e in todays if e.all_day]
    timed = [e for e in todays if not e.all_day]
    tasks = collect_tasks(data)
    open_count = sum(1 for t in tasks if not t.done)

    tomorrow = day + timedelta(days=1)
    tom = [e for e in data.events if e.covers(tomorrow) and not e.is_deadline]
    if tom:
        parts = [("ganztägig " if e.all_day else format_time(e.start) + " ") + e.title for e in tom[:4]]
        left = f"Morgen ({WEEKDAYS_SHORT[tomorrow.weekday()]}): " + " · ".join(parts)
    else:
        left = f"Morgen ({WEEKDAYS_SHORT[tomorrow.weekday()]}): keine Termine"
    footer_h = footer(c, left, right, warn)

    top = header_h + c.px(40)
    bottom = c.height - footer_h - c.px(24)

    def event_items(width):
        items = [section_heading(c, "Termine heute", f"{len(timed) + len(all_day)} Termine")]
        items += [all_day_item(c, e, width) for e in all_day]
        items += [past_item(c, e, width) if e.end <= now else event_item(c, e, now, width) for e in timed]
        if not todays:
            items.append(empty_item(c, "Keine Termine – freier Tag für Aufgaben."))
        return items

    def task_items(width):
        items = [section_heading(c, "Aufgaben", f"{open_count} offen")]
        items += [task_item(c, t, now, width) for t in tasks]
        if not tasks:
            items.append(empty_item(c, "Keine Aufgaben in den gewählten Trello-Listen."))
        return items

    if c.landscape:
        gap = c.px(70)
        lw = int((c.width - 2 * m - gap) * 0.57)
        rw = c.width - 2 * m - gap - lw
        fit(c, event_items(lw), m, top, lw, bottom - top)
        c.draw.line([m + lw + gap // 2, top, m + lw + gap // 2, bottom], fill=LIGHT, width=max(1, c.px(2)))
        fit(c, task_items(rw), m + lw + gap, top, rw, bottom - top)
        return c

    w = c.width - 2 * m
    avail = bottom - top
    gap = c.px(44)
    ev_items = event_items(w)
    tk_items = task_items(w)
    need_e, need_t = total(ev_items), total(tk_items)
    if need_e + gap + need_t <= avail:
        h_e = need_e
    else:
        # Aufgaben bekommen mindestens ein gutes Drittel, Termine den Rest
        h_t = min(need_t, max(int(avail * 0.36), avail - gap - need_e))
        h_e = avail - gap - h_t
    used = fit(c, ev_items, m, top, w, h_e)
    fit(c, tk_items, m, top + used + gap, w, bottom - (top + used + gap))
    return c
