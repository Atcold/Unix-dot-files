#!/usr/bin/env python3
r"""pane send: type into the side pane of the caller's tmux window, only after checking what runs there.

Usage: pane send [-p ID] run 'command'          run a shell command at the pane's prompt
       pane send [-p ID] keys PROGRAM KEY...   send keys, only while PROGRAM is in front
       pane send [-p ID] show PROGRAM [cmd]    bring PROGRAM to the front, starting it with cmd if needed
       pane send pane                          print the side pane's id

The side pane is the one tagged @claude-side in the caller's window. Without a tag:
no other pane opens one (side by side on a wide window, stacked on a tall one), one
other pane becomes it, and several show their numbers so the one you press becomes it.

A shell command needs the pane at its two-line prompt, 'user@machine folder' then '$',
with bash and ble.sh in vi mode. Keys are tmux key names (Enter, Escape, C-z) or text.
Anything else in front is refused, with what was found, and nothing is typed.
"""
import os, re, subprocess, sys, time

TAG = "@claude-side"


def tmux(*args):
    return subprocess.run(["tmux", *args], capture_output=True, text=True).stdout.strip()


def window_panes(me):
    rows = tmux("list-panes", "-t", me, "-F", "#{window_index}.#{pane_index} #{pane_id} #{pane_current_command}").splitlines()
    parts = []
    for row in rows:
        f = row.split(None, 2)
        if len(f) < 3:
            continue
        tag = " [@claude-side]" if tmux("show", "-pqv", "-t", f[1], TAG) else ""
        parts.append(f"{f[0]} {f[1]} {f[2]}{tag}")
    return ", ".join(parts)


def die(msg):
    me = os.environ.get("TMUX_PANE")
    extra = f"\nwindow panes: {window_panes(me)}" if me else ""
    sys.exit(f"pane send: {msg}{extra}")


def side_pane():
    """The tagged pane in the caller's window, tagging one first when there is none."""
    me = os.environ.get("TMUX_PANE") or die("not inside tmux")
    others = [p for p in tmux("list-panes", "-t", me, "-F", "#{pane_id}").split() if p != me]
    tagged = [p for p in others if tmux("show", "-pqv", "-t", p, TAG)]
    if len(tagged) == 1:
        return tagged[0]
    if not others:
        w, h = map(int, tmux("display", "-p", "-t", me, "#{window_width} #{window_height}").split())
        pane = tmux("split-window", "-d", "-h" if w > 2 * h else "-v", "-t", me, "-P", "-F", "#{pane_id}")
    elif len(others) == 1:
        pane = others[0]
    else:
        for p in tagged:
            tmux("set", "-pu", "-t", p, TAG)
        tmux("display-panes", "-d", "0", f"set -p -t '%%' {TAG} 1")
        for _ in range(300):
            pane = next((p for p in others if tmux("show", "-pqv", "-t", p, TAG)), None)
            if pane:
                return pane
            time.sleep(0.1)
        die("no pane chosen")
    tmux("set", "-p", "-t", pane, TAG, "1")
    return pane


def procs(pane, flag):
    """The words of the pane's commands whose ps state holds flag: '+' in front, 'T' stopped."""
    tty = tmux("display", "-p", "-t", pane, "#{pane_tty}").removeprefix("/dev/")
    out = subprocess.run(["ps", "-o", "stat=,command=", "-t", tty], capture_output=True, text=True).stdout
    names = []
    for line in out.splitlines():
        stat, _, cmd = line.strip().partition(" ")
        if flag in stat:
            names += [os.path.basename(w) for w in cmd.split()]
    return names


def front(pane):
    return procs(pane, "+")


def wait(test, seconds=5):
    for _ in range(seconds * 10):
        if test():
            return True
        time.sleep(0.1)
    return False


def shell_ready(pane):
    return any(n in ("bash", "-bash") for n in front(pane)) and at_prompt(pane)


def show(pane, program, launch):
    """Bring program to the front: suspend what is there, then fg its job, or start it."""
    if program in front(pane):
        return
    if not shell_ready(pane):
        tmux("send-keys", "-t", pane, "C-z")
        if not wait(lambda: shell_ready(pane)):
            die(f"{pane} did not return to the prompt; in front: {' '.join(front(pane))}")
    if program in procs(pane, "T"):
        run(pane, f"fg %?{program}")
    elif launch:
        run(pane, launch)
    else:
        die(f"{program} is not running in {pane}; add the command that starts it")
    if not wait(lambda: program in front(pane)):
        die(f"{program} did not come to the front; in front: {' '.join(front(pane))}")


def at_prompt(pane):
    lines = [l for l in tmux("capture-pane", "-p", "-t", pane).splitlines() if l.strip()]
    return len(lines) > 1 and lines[-1].strip() == "$" and bool(re.match(r"\w+@[\w-]+ ", lines[-2]))


def run(pane, command):
    found = front(pane)
    if not any(n in ("bash", "-bash") for n in found) or not at_prompt(pane):
        die(f"{pane} is not at a shell prompt; in front: {' '.join(found) or 'nothing'}")
    tmux("send-keys", "-t", pane, "Escape", "dd")
    time.sleep(0.2)
    if not at_prompt(pane):
        die(f"{pane}: the command line did not empty")
    tmux("send-keys", "-t", pane, "i")
    tmux("send-keys", "-t", pane, "-l", command)
    tmux("send-keys", "-t", pane, "C-j")


def keys(pane, program, args):
    found = front(pane)
    if program not in found:
        die(f"{pane} has {' '.join(found) or 'nothing'} in front, not {program}")
    tmux("send-keys", "-t", pane, *args)


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        sys.exit(__doc__)
    pane = None
    if a[0] in ("-p", "--pane"):
        if len(a) < 2:
            die("-p needs a pane id (e.g. %15)")
        pane = a[1]
        a = a[2:]
        if not a:
            sys.exit(__doc__)
    if pane is None:
        pane = side_pane()
    # The side pane remembers who drives it, so a form there knows where to report.
    if os.environ.get("TMUX_PANE"):
        tmux("set", "-p", "-t", pane, "@claude-pane", os.environ["TMUX_PANE"])
    if a[0] == "pane":
        print(pane)
    elif a[0] == "show":
        show(pane, a[1] if len(a) > 1 else die("show what?"), " ".join(a[2:]))
    elif a[0] == "run":
        run(pane, " ".join(a[1:]) or die("no command"))
    elif a[0] == "keys":
        keys(pane, a[1] if len(a) > 1 else die("keys for which program?"), a[2:] or die("no keys"))
    else:
        die(f"unknown command {a[0]}; see pane send --help")


main()
