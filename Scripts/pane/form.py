"""Answer form for the pane: one input field per item, Tab to move, Enter to send.

Usage: pane form spec.json
  spec: {"title", "context": [lines], "items": [{"n", "name", "text", "default", "options"}]}
  Vim keys: j k move, h l pick an option, i (or c) types free text, Enter starts typing (inside, a new line; Esc ends it), or keeps an option's pick; Enter on Submit sends; e edits the field in $EDITOR.
  Context lines take the card markup: {T|teal text}, **bold**.
On Enter the answers go to <spec>.answers.json, and a line naming that file is typed into
the Claude pane: CLAUDE_PANE, or else the pane that last drove this one with `pane send`.
"""
import json, os, re, select, shutil, signal, subprocess, sys, tempfile, textwrap, termios, tty, unicodedata

C = {'B': '128;177;211', 'T': '141;211;199', 'O': '253;180;98', 'G': '179;222;105',
     'Y': '255;255;179', 'R': '251;128;114', 'P': '188;128;189', 'D': '150;150;150'}


def fg(k, s, bold=False):
    return f"\033[{'1;' if bold else ''}38;2;{C[k]}m{s}\033[0m"


def markup(s):
    s = re.sub(r'\*\*([^*]+)\*\*', '\033[1m\\1\033[22m', s)
    return re.sub(r'\{(\w)\|([^}]*)\}', lambda m: fg(m[1], m[2]), s)


def segments(text, width):
    """Wrap text at word boundaries, returning (start, end) offsets into text."""
    out, i = [], 0
    for line in text.split("\n"):
        s = 0
        while len(line) - s > width:
            cut = line.rfind(" ", s, s + width + 1)
            cut = cut if cut > s else s + width
            out.append((i + s, i + cut))
            s = cut + 1 if cut < len(line) and line[cut] == " " else cut
        out.append((i + s, i + len(line)))
        i += len(line) + 1
    return out


spec_path = sys.argv[1]
spec = json.load(open(spec_path))
items = spec["items"]
vals = [it.get("default", "") for it in items]
ctx = spec.get("context", [])


def draw(cur):
    global insert, back
    W, H = shutil.get_terminal_size()
    w = min(96, W - 4)
    lines = [fg('B', spec["title"], True), ""]
    for l in ctx:
        # Wrap to the field width, hanging after a leading "N  " so the text stays in one column.
        m = re.match(r'\s*\d+\s+', l)
        hang = len(m[0]) if m else 0
        body = l[hang:]
        for j, (a, b) in enumerate(segments(body, w - hang)):
            lines.append((l[:hang] if j == 0 else " " * hang) + markup(body[a:b].strip()))
    if ctx:
        lines.append("")
    field_row = {}
    for i, it in enumerate(items):
        num = fg('Y', f"{it['n']:>3}", True) if it.get('n') is not None else '   '
        name = f"{fg('T', it['name'])}  " if it.get('name') else ''
        # Wrap the question too, hanging under its first word.
        hang = 5 + (len(it['name']) + 2 if it.get('name') else 0)
        for j, (a, b) in enumerate(segments(it['text'], w - hang)):
            part = markup(it['text'][a:b].strip())
            lines.append(f"{num}  {name}{part}" if j == 0 else " " * hang + part)
        mark = fg('O', '›', True) if i == cur else ' '
        opts = it.get("options", [])
        field_row[i] = len(lines)
        if opts and vals[i] in opts:
            shown = "   ".join(fg('O', o, True) if o == vals[i] else fg('D', o) for o in opts)
            lines.append(f"   {mark} {shown}")
        else:
            style = "\033[1m" if i == cur else ""
            parts = [vals[i][a:b] for a, b in segments(vals[i], w - 8)]
            for j, part in enumerate(parts):
                lines.append(f"   {mark if j == 0 else ' '} {style}{part[: w - 8]}\033[0m")
        lines.append("")
    sub = len(items)
    btn = " Submit "
    lines.append("   " + (fg('O', '›', True) + " " + f"\033[1;7;38;2;{C['O']}m{btn}\033[0m" if cur == sub
                         else "  " + fg('D', f"[{btn.strip()}]")))
    hint = ("-- INSERT --   Enter new line   Esc done" if insert
            else "j k move   h l pick   i insert   Enter type or keep   e Neovim   Enter on Submit sends   q cancel")
    # Break the hint between its key groups, never inside one, so it fits the field width.
    rows = []
    for g in hint.split("   "):
        if rows and len(rows[-1]) + 3 + len(g) <= w:
            rows[-1] += "   " + g
        else:
            rows.append(g)
    # Centre on the widest line actually drawn, so a narrow form sits in the middle.
    drawn = max(len(re.sub(r'\033\[[0-9;?]*[A-Za-z]', '', l)) for l in lines + rows)
    left = max(0, (W - drawn) // 2)
    top = max(0, (H - len(lines) - len(rows)) // 2)
    out = "\033[2J\033[H" + "\r\n" * top + "\r\n".join(" " * left + l for l in lines)
    for j, r in enumerate(rows):
        out += f"\033[{H - len(rows) + 1 + j};1H" + " " * left + fg('O' if insert else 'D', r)
    if cur == len(items):
        sys.stdout.write(out + "\033[?25l")
        sys.stdout.flush()
        return
    r = top + field_row[cur] + 1
    at = len(vals[cur]) - back
    segs = segments(vals[cur], w - 8)
    row = next((j for j, (a, b) in enumerate(segs) if a <= at <= b), len(segs) - 1)
    r += row
    c = left + 6 + sum(2 if unicodedata.east_asian_width(ch) in 'WF' else 1 for ch in vals[cur][segs[row][0]:at])
    sys.stdout.write(out + (f"\033[{r};{c}H\033[?25h" if insert else "\033[?25l"))
    sys.stdout.flush()


def key(fd):
    ch = os.read(fd, 1)
    if ch == b'\x1b':
        if select.select([fd], [], [], 0.03)[0]:
            seq = os.read(fd, 8)
            return {b'[Z': 'BTAB', b'[A': 'UP', b'[B': 'DOWN', b'[C': 'RIGHT', b'[D': 'LEFT'}.get(seq, '')
        return 'ESC'
    if ch >= b'\xc0':
        n = 1 if ch < b'\xe0' else 2 if ch < b'\xf0' else 3
        ch += os.read(fd, n)
    return ch.decode(errors='ignore')


fd = sys.stdin.fileno()
old = termios.tcgetattr(fd)
cur, sent, insert, back = 0, False, False, 0


def resumed(*_):
    # `fg` hands the terminal back in line mode; take raw mode again and redraw.
    tty.setraw(fd)
    draw(cur)


signal.signal(signal.SIGCONT, resumed)


def pick(step):
    o = items[cur].get("options", []) if cur < len(items) else []
    if o:
        j = o.index(vals[cur]) if vals[cur] in o else 0
        vals[cur] = o[(j + step) % len(o)]


try:
    tty.setraw(fd)
    while True:
        draw(cur)
        k = key(fd)
        N = len(items) + 1
        opts = items[cur].get("options", []) if cur < len(items) else []
        if k in ('\r', '\n'):
            if cur == len(items):
                sent = True
                break
            if insert:
                at = len(vals[cur]) - back
                vals[cur] = vals[cur][:at] + "\n" + vals[cur][at:]
            elif opts and vals[cur] in opts:
                cur += 1
            else:
                insert, back = True, 0
            continue
        if insert:
            if k == 'ESC':
                insert = False
                if not vals[cur] and opts:
                    vals[cur] = items[cur].get("default", opts[0])
            v, at = vals[cur], len(vals[cur]) - back
            if k in ('\x7f', '\b'):
                if at > 0:
                    vals[cur] = v[:at - 1] + v[at:]
            elif k == '\x15':
                vals[cur], back = '', 0
            elif k == 'LEFT':
                back = min(back + 1, len(v))
            elif k == 'RIGHT':
                back = max(back - 1, 0)
            elif k in ('UP', 'DOWN'):
                W2 = min(96, shutil.get_terminal_size()[0] - 4) - 8
                segs = segments(v, W2)
                row = next((j for j, (a, b) in enumerate(segs) if a <= at <= b), len(segs) - 1)
                to = row + (-1 if k == 'UP' else 1)
                if 0 <= to < len(segs):
                    col = at - segs[row][0]
                    a, b = segs[to]
                    back = len(v) - min(a + col, b)
            elif k in ('\t', 'TAB', 'BTAB'):
                insert = False
                cur = (cur + (-1 if k == 'BTAB' else 1)) % N
            elif k not in ('TAB', 'BTAB', 'LEFT', 'RIGHT', 'UP', 'DOWN', 'ESC', '') and k.isprintable():
                vals[cur] = v[:at] + k + v[at:]
        else:
            if k in ('j', '\t', 'TAB', 'DOWN'):
                cur = (cur + 1) % N
            elif k in ('k', 'BTAB', 'UP'):
                cur = (cur - 1) % N
            elif k in ('h', 'LEFT'):
                pick(-1)
            elif k in ('l', 'RIGHT'):
                pick(1)
            elif k == 'e' and cur < len(items):
                termios.tcsetattr(fd, termios.TCSADRAIN, old)
                with tempfile.NamedTemporaryFile("w+", suffix=".txt", delete=False) as t:
                    t.write(vals[cur] if vals[cur] not in opts else "")
                subprocess.run([os.environ.get("EDITOR", "nvim"), t.name])
                vals[cur] = open(t.name).read().rstrip("\n")
                os.unlink(t.name)
                tty.setraw(fd)
            elif k in ('i', 'a', 'A', 'c', 'S') and cur < len(items):
                insert, back = True, 0
                if k in ('c', 'S') or vals[cur] in opts:
                    vals[cur] = ''
            elif k in ('q', '\x03'):
                break
        if k == '\x1a':
            # Raw mode reads ^Z as a byte, so suspend by hand: hand the terminal
            # back, stop the whole job, and take it again on `fg`.
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
            sys.stdout.write("\033[2J\033[H\033[?25h")
            sys.stdout.flush()
            os.killpg(os.getpgrp(), signal.SIGTSTP)
            tty.setraw(fd)
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, old)
    sys.stdout.write("\033[2J\033[H")

if sent:
    out = spec_path.replace(".json", ".answers.json")
    json.dump({str(it.get("n") if it.get("n") is not None else it.get("name") or i): v for i, (it, v) in enumerate(zip(items, vals))}, open(out, "w"), ensure_ascii=False, indent=1)
    pane = os.environ.get("CLAUDE_PANE") or subprocess.run(
        ["tmux", "show", "-pqv", "-t", os.environ.get("TMUX_PANE", ""), "@claude-pane"],
        capture_output=True, text=True).stdout.strip()
    if pane:
        subprocess.run(["tmux", "send-keys", "-t", pane, "-l", f"answers in {out}"])
        subprocess.run(["tmux", "send-keys", "-t", pane, "Enter"])
    if "--quiet" not in sys.argv:
        print(fg('G', "sent"))
