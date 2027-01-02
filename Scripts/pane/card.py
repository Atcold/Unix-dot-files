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
    """Sections in as few pages as fit the pane, split so the pages come out as even as possible.

    A section takes its title, a blank, the header, the rule, and its rows; four blanks separate sections.
    """
    need = [4 + len(s["rows"]) for s in spec["sections"]]
    tall = lambda group: sum(group) + 4 * (len(group) - 1)
    count, used = 1, 0
    for h in need:
        if used and used + 4 + h > height:
            count, used = count + 1, h
        else:
            used += (4 if used else 0) + h
    # Of the ways to cut the sections into that many pages, keep the one whose tallest page is shortest.
    best = None
    def cut(start, left, acc):
        nonlocal best
        if left == 1:
            split = acc + [(start, len(need))]
            worst = max(tall(need[i:j]) for i, j in split)
            if best is None or worst < best[0]:
                best = (worst, split)
            return
        for end in range(start + 1, len(need) - left + 2):
            cut(end, left - 1, acc + [(start, end)])
    cut(0, count, [])
    return [spec["sections"][i:j] for i, j in best[1]]


def screen_for(spec, height, n):
    book = pages(spec, height - 2)
    n = max(0, min(n, len(book) - 1))
    body = Group(*build(spec, book[n]))
    if len(book) == 1:
        return Align.center(body, vertical="middle", height=height), n, 1
    # The page number sits on the pane's last line, under the right edge of the tables.
    width = console.measure(body).maximum
    number = Text(f"{n + 1}/{len(book)}".rjust(width), style=GREY)
    return Group(Align.center(body, vertical="middle", height=height - 1), Align.center(number)), n, len(book)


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
                    screen.update(view)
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
