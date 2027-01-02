"""Keep the pane on a home page, with Postie blinking, and open each screen Claude queues.

Usage: pane serve
Claude writes a form spec to ~/.local/state/pane/next.json. The server moves it to
current.json, runs the form on it, and returns to the home page once it is sent.
The home page shows Postie above the lines Claude writes to home.json ({"lines": [...]},
card markup, at most five).
"""
import json, os, random, re, select, shutil, signal, subprocess, sys, termios, time, tty
from pathlib import Path

DIR = Path.home() / ".local" / "state" / "pane"
DIR.mkdir(parents=True, exist_ok=True)
NEXT, CUR = DIR / "next.json", DIR / "current.json"
FORM = Path(__file__).with_name("form.py")
BLUE, DIM = "128;177;211", "150;150;150"


HOME = DIR / "home.json"
COL = {'B': '128;177;211', 'T': '141;211;199', 'O': '253;180;98', 'G': '179;222;105',
       'Y': '255;255;179', 'R': '251;128;114', 'P': '188;128;189', 'D': '150;150;150'}


def postie(eyes, mouth):
    W = 7
    inner = f"{eyes}{mouth}{eyes}"
    pad = (W - len(inner)) // 2
    # Eighth blocks sit on the cell edges, so the strokes meet at the corners.
    return ["▁" * (W + 2), "▏╲" + "▁" * (W - 2) + "╱▕",
            "▏" + " " * pad + inner + " " * (W - len(inner) - pad) + "▕", "🭼" + "▁" * W + "🭿"]

# A chunky capital font, drawn with half blocks. Each glyph is 3 pixels wide and 4 tall,
# with a blank pixel row above and below so the word spans three text rows and sits
# centred beside Postie, whose top stroke runs along the bottom of his first row.
GLYPHS = {
    "t": ["###", ".#.", ".#.", ".#."],
    "g": ["###", "#..", "#.#", "###"],
    "-": ["...", "###", "...", "..."],
    "p": ["###", "#.#", "###", "#.."],
    "a": [".##", "#.#", "###", "#.#"],
    "n": ["###", "#.#", "#.#", "#.#"],
    "e": ["###", "#..", "##.", "###"],
}


def blocky(word):
    rows = ["." * (4 * len(word) - 1)]
    rows += [".".join(GLYPHS[c][r] for c in word) for r in range(4)]
    rows += [rows[0]]
    pick = {("#", "#"): "█", ("#", "."): "▀", (".", "#"): "▄", (".", "."): " "}
    return [""] + ["".join(pick[p] for p in zip(rows[i], rows[i + 1])) for i in range(0, 6, 2)]


def markup(s):
    s = re.sub(r'\*\*([^*]+)\*\*', '\033[1m\\1\033[22m', s)
    return re.sub(r'\{(\w)\|([^}]*)\}', lambda m: f"\033[38;2;{COL[m[1]]}m{m[2]}\033[39m", s)


def visible(s):
    return len(re.sub(r'\{\w\|([^}]*)\}', r'\1', s).replace('**', ''))


def home(note, shut):
    W, H = shutil.get_terminal_size()
    try:
        extra = json.loads(HOME.read_text()).get("lines", [])[:5]
    except (OSError, ValueError):
        extra = []
    face = postie("-" if shut else "◕", "‿")
    word = blocky("pane")
    lines = [(f"\033[38;2;{COL['B']}m{l}   \033[1m{w}\033[0m", len(l) + 3 + len(w))
             for l, w in zip(face, word)]
    lines += [("", 0), (f"\033[38;2;{COL['D']}m{note}\033[0m", len(note))]
    if extra:
        lines.append(("", 0))
        width = max(visible(l) for l in extra)
        lines += [(markup(l), width) for l in extra]
    top = max(0, (H - len(lines)) // 2)
    out = "\033[2J\033[H\033[?25l" + "\r\n" * top
    left = " " * max(0, (W - max(n for _, n in lines)) // 2)
    out += "\r\n".join(left + l for l, _ in lines)
    sys.stdout.write(out)
    sys.stdout.flush()


fd = sys.stdin.fileno()
old = termios.tcgetattr(fd)
note = "waiting for Claude"
next_blink = time.monotonic() + 2
in_form = False


def resumed(*_):
    # `fg` hands the terminal back in line mode; put the home page back in
    # key-by-key mode, unless a form owns the terminal and does it itself.
    if not in_form:
        tty.setcbreak(fd)


signal.signal(signal.SIGCONT, resumed)
try:
    while True:
        # The next form waits until Claude has read and removed the last answers.
        if NEXT.exists() and not (DIR / "current.answers.json").exists():
            NEXT.replace(CUR)
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
            in_form = True
            subprocess.run([sys.executable, str(FORM), str(CUR), "--quiet"])
            in_form = False
            # A form closed without Submit is usually one Claude closed after an answer in
            # chat, so the page goes back to waiting rather than reporting a cancel.
            note = "sent, waiting for Claude" if (DIR / "current.answers.json").exists() else "waiting for Claude"
        tty.setcbreak(fd)
        now = time.monotonic()
        if now >= next_blink:
            home(note, True)
            time.sleep(0.15)
            next_blink = now + random.uniform(3, 7)
        home(note, False)
        k = os.read(fd, 1) if select.select([fd], [], [], 0.3)[0] else b""
        if k == b"q":
            break
        if k == b"\x1a":
            # cbreak mode reads ^Z as a byte, so suspend by hand; `fg` resumes.
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
            sys.stdout.write("\033[?25h\033[2J\033[H")
            sys.stdout.flush()
            os.killpg(os.getpgrp(), signal.SIGTSTP)
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, old)
    sys.stdout.write("\033[?25h\033[2J\033[H")
