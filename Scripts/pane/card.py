#!/usr/bin/env -S uv run --quiet --script
# /// script
# dependencies = ["rich"]
# ///
"""pane card: a live status card for the side pane. It draws a JSON spec with Rich and redraws whenever the file changes.

Usage: pane card spec.json    (scroll, j, or space next page; k previous; q quits)
spec: {"sections": [{"title", "context", "colour", "columns": [...], "rows": [[...], ...]}]}
A row's last cell is a status (open, waiting, done) and gets its colour; other cells take Rich markup.
Sections that do not fit the pane go on further pages; a change to the file shows the last page,
where a new section lands.
"""
import json, os, select, sys, termios, tty
from rich import box
from rich.align import Align
from rich.console import Console, Group
from rich.table import Table
from rich.text import Text

GREY = "#969696"
STATUS = {"open": "#fb8072", "waiting": "#fdb462", "done": "#b3de69"}


def build(spec, sections):
    # One width per column across all sections, so the tables line up on every page.
    widths = {}
    for s in spec["sections"]:
        for r in [s["columns"]] + s["rows"]:
            for i, c in enumerate(r):
                widths[i] = max(widths.get(i, 0), Text.from_markup(c).cell_len)
    parts = []
    for s in sections:
        t = Table(box=box.SIMPLE_HEAD, show_edge=False, pad_edge=False,
                  header_style=f"bold {s['colour']}", border_style=GREY)
        for i, c in enumerate(s["columns"]):
            t.add_column(c, style="bold" if i == 0 else None, min_width=widths[i], no_wrap=True)
        for r in s["rows"]:
            *cells, status = r
            t.add_row(*[Text.from_markup(c) for c in cells],
                      Text(status, style=f"bold {STATUS.get(status, GREY)}"))
        head = Text.assemble((s["title"], f"bold {s['colour']}"), ("   " + s.get("context", ""), GREY))
        parts += [head, Text(), t] + [Text()] * 4
    return parts[:-4]


def pages(spec, height):
    """Sections packed into pages of the pane's height: title, blank, header, rule, rows, then four blanks."""
    out, page, used = [], [], 0
    for s in spec["sections"]:
        need = 4 + len(s["rows"]) + (4 if page else 0)
        if page and used + need > height:
            out.append(page)
            page, used, need = [], 0, need - 4
        page.append(s)
        used += need
    return out + [page] if page else out


def screen_for(spec, height, n):
    book = pages(spec, height - 2)
    n = max(0, min(n, len(book) - 1))
    parts = build(spec, book[n])
    if len(book) > 1:
        parts += [Text(), Text(f"{n + 1}/{len(book)}", style=GREY, justify="right")]
    return Group(*parts), n, len(book)


path = sys.argv[1]
console = Console()
fd = sys.stdin.fileno()
old = termios.tcgetattr(fd)
seen, size, spec, page, redraw = None, None, None, 0, False
try:
    tty.setcbreak(fd)
    with console.screen(hide_cursor=True) as screen:
        while True:
            try:
                stamp = os.stat(path).st_mtime_ns
                if stamp != seen:
                    seen, spec, page, redraw = stamp, json.load(open(path)), 10**6, True
            except (json.JSONDecodeError, FileNotFoundError, KeyError):
                pass  # a half-written file: keep the last good screen
            if console.size != size:
                size, redraw = console.size, True
            if spec and redraw:
                try:
                    view, page, count = screen_for(spec, console.height, page)
                    screen.update(Align.center(view, vertical="middle", height=console.height))
                except KeyError:
                    pass
                redraw = False
            if select.select([sys.stdin], [], [], 0.5)[0]:
                # Trackpad scrolling arrives as a burst of arrow keys: one burst turns one page.
                key = os.read(fd, 64).decode(errors="ignore")
                if key == "q":
                    break
                if key[:1] in ("j", " ", "n", "l") or key.startswith(("\x1b[B", "\x1b[6~")):
                    page, redraw = page + 1, True
                elif key[:1] in ("k", "p", "h", "b") or key.startswith(("\x1b[A", "\x1b[5~")):
                    page, redraw = max(0, page - 1), True
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, old)
