#!/usr/bin/env -S uv run --quiet --script
# /// script
# dependencies = ["rich"]
# ///
"""pane card: a live status card for the side pane. It draws a JSON spec with Rich and redraws whenever the file changes.

Usage: pane card spec.json    (q quits)
spec: {"sections": [{"title", "context", "colour", "columns": [...], "rows": [[...], ...]}]}
A row's last cell is a status (open, waiting, done) and gets its colour; other cells take Rich markup.
"""
import json, os, select, sys, termios, tty
from rich import box
from rich.align import Align
from rich.console import Console, Group
from rich.table import Table
from rich.text import Text

GREY = "#969696"
STATUS = {"open": "#fb8072", "waiting": "#fdb462", "done": "#b3de69"}


def build(spec):
    # One width per column across all sections, so the tables line up under each other.
    widths = {}
    for s in spec["sections"]:
        for r in [s["columns"]] + s["rows"]:
            for i, c in enumerate(r):
                widths[i] = max(widths.get(i, 0), Text.from_markup(c).cell_len)
    parts = []
    for s in spec["sections"]:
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
    return Group(*parts[:-4])


path = sys.argv[1]
console = Console()
fd = sys.stdin.fileno()
old = termios.tcgetattr(fd)
seen = None
try:
    tty.setcbreak(fd)
    with console.screen(hide_cursor=True) as screen:
        while True:
            try:
                stamp = os.stat(path).st_mtime_ns
                if stamp != seen:
                    seen = stamp
                    screen.update(Align.center(build(json.load(open(path))), vertical="middle",
                                               height=console.height))
            except (json.JSONDecodeError, FileNotFoundError, KeyError):
                pass  # a half-written file: keep the last good screen
            if select.select([sys.stdin], [], [], 0.5)[0] and sys.stdin.read(1) == "q":
                break
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, old)
