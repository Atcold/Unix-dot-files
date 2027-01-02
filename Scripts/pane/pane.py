#!/usr/bin/env python3
"""pane: the side tmux pane beside Claude, where status, questions, and findings are shown.

Usage: pane send run|keys|show|pane ...   type into the side pane, after checking what runs there
       pane card spec.json                a live status card, redrawn whenever the file changes
       pane form spec.json                a form with one answer field per question
       pane serve                         a home page that opens each form queued in ~/.local/state/pane

Run from Claude's pane, card and form appear in the side pane without anything typed there:
they start in a hidden tmux session and swap places with the side pane's shell, which comes
back when they close. Run in the side pane itself, or with --here, they draw where they are.
"""
import os, shlex, subprocess, sys
from pathlib import Path

HERE = Path(os.path.realpath(__file__)).parent
TOOLS = {"send": "send.py", "card": "card.py", "form": "form.py", "serve": "serve.py"}
TAG = "@claude-side"


def tmux(*args):
    return subprocess.run(["tmux", *args], capture_output=True, text=True).stdout.strip()


def command(tool, args):
    script = str(HERE / TOOLS[tool])
    if tool == "card":
        return ["uv", "run", "--quiet", "--script", script, *args]
    return [sys.executable, script, *args]


def swap(a, b):
    """Swap two panes and move the side tag to whichever is now in the window."""
    tmux("swap-pane", "-d", "-s", a, "-t", b)
    tmux("set", "-pu", "-t", b, TAG)
    tmux("set", "-p", "-t", a, TAG, "1")


if len(sys.argv) < 2 or sys.argv[1] not in TOOLS:
    sys.exit(__doc__)
tool, args = sys.argv[1], sys.argv[2:]
me = os.environ.get("TMUX_PANE")
in_side = me and tmux("show", "-pqv", "-t", me, TAG)

if tool in ("card", "form") and me and not in_side and "--here" not in args:
    side = subprocess.run([sys.executable, str(HERE / "send.py"), "pane"], capture_output=True, text=True).stdout.strip()
    if not side:
        sys.exit("pane: no side pane")
    w, h = tmux("display", "-p", "-t", side, "#{pane_width} #{pane_height}").split()
    paths = [str(Path(a).expanduser().resolve()) if not a.startswith("-") else a for a in args]
    inner = f"CLAUDE_PANE={me} PANE_HOME={side} {shlex.quote(sys.executable)} {shlex.quote(str(HERE / 'pane.py'))} {tool} --here " + " ".join(map(shlex.quote, paths))
    shown = tmux("new-session", "-d", "-P", "-F", "#{pane_id}", "-s", f"pane{side[1:]}", "-x", w, "-y", h, inner)
    tmux("set", "-p", "-t", shown, "@claude-pane", me)
    swap(shown, side)
    sys.exit(0)

args = [a for a in args if a != "--here"]
if os.environ.get("PANE_HOME") and me:
    # Shown in place of the side pane's shell: put the shell back when done.
    try:
        subprocess.run(command(tool, args))
    finally:
        swap(os.environ["PANE_HOME"], me)
else:
    os.execvp(command(tool, args)[0], command(tool, args))
