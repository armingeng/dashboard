"""Wochenansicht: sieben Tage, hochkant als Zeilen, quer als Spalten."""

from __future__ import annotations

from datetime import date, timedelta

from ..models import DashboardData, Event
from ..sources.weather import symbol
from .common import (BLACK, DARK, FAINT, LIGHT, MID, MONTHS, WEEKDAYS_SHORT, WHITE, Canvas, footer,
                     format_time, header_band, iso_week, status_texts, temp)
from .today import weather_header_lines


def week_days(data: DashboardData, start_mode: str) -> list[date]:
    today = data.now.date()
    first = today if start_mode == "today" else today - timedelta(days=today.weekday())
    return [first + timedelta(days=i) for i in range(7)]


def day_entries(data: DashboardData, day: date) -> list[Event]:
    evs = [e for e in data.events if e.covers(day)]
    # Ganztägig zuerst, dann nach Uhrzeit; Deadlines nach ihrer Uhrzeit
    return sorted(evs, key=lambda e: (not e.all_day, e.start if not e.all_day else e.start.replace(hour=0),
                                      e.title))


def range_title(days: list[date]) -> str:
    a, b = days[0], days[-1]
    if a.month == b.month:
        return f"{a.day}.–{b.day}. {MONTHS[b.month - 1]} {b.year}"
    if a.year == b.year:
        return f"{a.day}. {MONTHS[a.month - 1]} – {b.day}. {MONTHS[b.month - 1]} {b.year}"
    return f"{a.day}.{a.month}.{a.year} – {b.day}.{b.month}.{b.year}"


def entry_parts(e: Event) -> tuple[str, str, bool]:
    """(Präfix, Titel, fett?)"""
    if e.is_deadline:
        when = "" if (e.start.hour, e.start.minute) == (0, 0) else " " + format_time(e.start)
        return "◆" + when, e.title, True
    if e.all_day:
        return "▪", e.title, True
    return format_time(e.start), e.title, False


def render_week(c: Canvas, data: DashboardData, start_mode: str = "monday", compact_weekend: bool = True) -> Canvas:
    days = week_days(data, start_mode)
    today = data.now.date()
    m = c.px(64)

    header_h = header_band(
        c,
        f"Woche {iso_week(days[0])}" if start_mode == "monday" else "Nächste 7 Tage",
        range_title(days),
        250,
        weather_header_lines(c, data)[:2],
    )
    left, right, warn = status_texts(data)
    open_deadlines = sum(1 for e in data.events if e.is_deadline and days[0] <= e.start.date() <= days[-1])
    left = f"◆ = Trello-Fälligkeit ({open_deadlines} diese Woche) · ▪ = ganztägig"
    footer_h = footer(c, left, right, warn)

    top = header_h + c.px(20)
    bottom = c.height - footer_h - c.px(10)
    small = 0.75 if c.landscape else 0.62
    weights = [small if (compact_weekend and d.weekday() >= 5) else 1.0 for d in days]

    if c.landscape:
        _columns(c, data, days, today, weights, m, top, bottom)
    else:
        _rows(c, data, days, today, weights, m, top, bottom)
    return c


def row_heights(c, entries_per_day, weights, avail, lh, label_h):
    """Zeilenhöhen: jeder Tag bekommt Platz nach Bedarf, Rest nach Gewichtung."""
    pad = c.px(32)
    desired = [max(label_h, pad + max(1, n) * lh) for n in entries_per_day]
    if sum(desired) <= avail:
        extra = avail - sum(desired)
        return [d + int(extra * w / sum(weights)) for d, w in zip(desired, weights)]
    minimum = [min(d, max(label_h, pad + lh)) for d in desired]
    spare = max(0, avail - sum(minimum))
    over = [d - mn for d, mn in zip(desired, minimum)]
    total_over = sum(over) or 1
    return [mn + int(spare * o / total_over) for mn, o in zip(minimum, over)]


def _rows(c, data, days, today, weights, m, top, bottom):
    avail = bottom - top
    label_w = c.px(220)
    f_day = c.font(60, bold=True)
    f_date = c.font(36)
    f_wx = c.font(32)
    f_entry = c.font(38)
    f_entry_b = c.font(38, bold=True)
    lh = c.line_height(f_entry)
    label_h = c.px(28) + c.line_height(f_day) + c.line_height(f_date)
    heights = row_heights(c, [len(day_entries(data, d)) for d in days], weights, avail, lh, label_h)
    y = top
    for i, day in enumerate(days):
        h = heights[i]
        past = day < today
        is_today = day == today
        fg = MID if past else BLACK
        # Tagesspalte links
        if is_today:
            c.draw.rectangle([0, y, m + label_w - c.px(20), y + h], fill=BLACK)
        dfg = WHITE if is_today else fg
        c.text((m, y + c.px(14)), WEEKDAYS_SHORT[day.weekday()], f_day, fill=dfg)
        c.text((m, y + c.px(14) + c.line_height(f_day)), f"{day.day}.{day.month}.", f_date,
               fill=LIGHT if is_today else MID)
        wx = data.weather.for_day(day) if data.weather else None
        wy = y + c.px(14) + c.line_height(f_day) + c.line_height(f_date)
        if wx and wy + c.line_height(f_wx) < y + h:
            c.text((m, wy), f"{symbol(wx.code)} {temp(wx.t_max)}/{temp(wx.t_min)}", f_wx,
                   fill=LIGHT if is_today else DARK)

        # Einträge rechts
        x = m + label_w + c.px(10)
        w = c.width - m - x
        entries = day_entries(data, day)
        max_lines = max(1, (h - c.px(20)) // lh)
        shown = entries if len(entries) <= max_lines else entries[: max_lines - 1]
        ey = y + c.px(16)
        prefix_w = c.text_width("00:00", f_entry_b) + c.px(22)
        for e in shown:
            prefix, title, bold = entry_parts(e)
            efg = MID if (past or (not e.all_day and not e.is_deadline and e.end <= data.now)) else BLACK
            c.text((x, ey), prefix, f_entry_b, fill=efg)
            pw = max(prefix_w, c.text_width(prefix, f_entry_b) + c.px(16))
            font = f_entry_b if bold else f_entry
            c.text((x + pw, ey), c.ellipsize(title, font, w - pw), font, fill=efg)
            ey += lh
        if len(entries) > len(shown):
            c.text((x, ey), f"+ {len(entries) - len(shown)} weitere", f_entry, fill=MID)
        if not entries:
            c.text((x, y + c.px(16)), "–", f_entry, fill=LIGHT)
        if i < len(days) - 1:
            c.draw.line([m, y + h, c.width - m, y + h], fill=LIGHT if not is_today else BLACK,
                        width=max(1, c.px(2)))
        y += h


def _columns(c, data, days, today, weights, m, top, bottom):
    total_w = c.width - 2 * m
    gap = c.px(14)
    f_day = c.font(46, bold=True)
    f_wx = c.font(30)
    f_time = c.font(30, bold=True)
    f_entry = c.font(34)
    f_entry_b = c.font(34, bold=True)
    x = m
    for i, day in enumerate(days):
        w = int((total_w - gap * 6) * weights[i] / sum(weights))
        past = day < today
        is_today = day == today
        head_h = c.line_height(f_day) + c.line_height(f_wx) + c.px(24)
        if is_today:
            c.draw.rounded_rectangle([x, top, x + w, top + head_h], radius=c.px(12), fill=BLACK)
        else:
            c.draw.rounded_rectangle([x, top, x + w, top + head_h], radius=c.px(12),
                                     outline=MID if past else BLACK, width=max(2, c.px(3)))
        hfg = WHITE if is_today else (MID if past else BLACK)
        wd = WEEKDAYS_SHORT[day.weekday()]
        label = next((t for t in (f"{wd} {day.day}.{day.month}.", f"{wd} {day.day}.", wd)
                      if c.text_width(t, f_day) <= w - c.px(12)), wd)
        c.text((x + w // 2, top + c.px(10)), label, f_day, fill=hfg, anchor="ma")
        wx = data.weather.for_day(day) if data.weather else None
        if wx:
            c.text((x + w // 2, top + c.px(10) + c.line_height(f_day)),
                   f"{symbol(wx.code)} {temp(wx.t_max)}/{temp(wx.t_min)}", f_wx,
                   fill=LIGHT if is_today else DARK, anchor="ma")

        y = top + head_h + c.px(16)
        pad = c.px(8)
        entries = day_entries(data, day)
        for n, e in enumerate(entries):
            prefix, title, bold = entry_parts(e)
            efg = MID if (past or (not e.all_day and not e.is_deadline and e.end <= data.now)) else BLACK
            font = f_entry_b if bold else f_entry
            lines = c.wrap(title, font, w - 2 * pad, max_lines=2)
            need = c.line_height(f_time) + len(lines) * c.line_height(font) + c.px(12)
            remaining = len(entries) - n
            reserve = c.line_height(f_entry) if remaining > 1 else 0
            if y + need + reserve > bottom:
                c.text((x + pad, y), f"+ {remaining} weitere", f_entry, fill=MID)
                break
            label = prefix if not e.all_day else "ganztägig"
            c.text((x + pad, y), label, f_time, fill=efg if not e.is_deadline else efg)
            y += c.line_height(f_time)
            for line in lines:
                c.text((x + pad, y), line, font, fill=efg)
                y += c.line_height(font)
            y += c.px(4)
            c.draw.line([x + pad, y, x + w - pad, y], fill=FAINT, width=max(1, c.px(2)))
            y += c.px(8)
        x += w + gap
