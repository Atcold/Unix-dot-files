#!/usr/bin/env python3
"""pane: the side tmux pane beside Claude, where status, questions, and findings are shown.

Usage: pane send run|keys|show|pane ...   type into the side pane, after checking what runs there
       pane card spec.json                a live status card, redrawn whenever the file changes
       pane form spec.json                a form with one answer field per question
       pane serve                         a home page that opens each form queued in ~/.local/state/pane
"""
import os, sys
from pathlib import Path

HERE = Path(os.path.realpath(__file__)).parent
TOOLS = {"send": "send.py", "card": "card.py", "form": "form.py", "serve": "serve.py"}

if len(sys.argv) < 2 or sys.argv[1] not in TOOLS:
    sys.exit(__doc__)
script = str(HERE / TOOLS[sys.argv[1]])
args = sys.argv[2:]
if sys.argv[1] == "card":
    os.execvp("uv", ["uv", "run", "--quiet", "--script", script, *args])
os.execv(sys.executable, [sys.executable, script, *args])
