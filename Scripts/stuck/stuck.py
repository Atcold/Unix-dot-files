#!/usr/bin/env python3
"""stuck: say why this Mac is slow, in plain words, and offer to quit the app behind it.

It samples the load, the CPU, and the memory, picks one verdict (out of memory, CPU hog,
waiting on disk, or healthy), lists the apps holding the most memory and CPU, and, when
something is wrong, offers to quit or force quit the app it blames."""
import os, re, signal, subprocess, sys, time
from collections import defaultdict

TTY = sys.stdout.isatty()
def paint(code, s): return f"\033[{code}m{s}\033[0m" if TTY else s
bold = lambda s: paint("1", s); head = lambda s: paint("1;36", s); dim = lambda s: paint("2", s)
red = lambda s: paint("31", s); yellow = lambda s: paint("33", s); green = lambda s: paint("32", s)
LEVEL = {"ok": green, "warn": yellow, "bad": red}

# A line of explanation for processes whose names say little.
GLOSS = {
    "fileproviderd": "Dropbox and iCloud sync", "pmd": "Cortex XDR, NYU security",
    "com.paloaltonetworks.traps.securityextension": "Cortex XDR, NYU security",
    "BESAgent": "BigFix, NYU management", "bf-scanner": "BigFix, NYU management",
    "WindowServer": "draws the screen", "kernel_task": "macOS kernel, also cools the CPU",
    "coreaudiod": "sound", "MacInCallService": "FaceTime and phone calls",
    "mds_stores": "Spotlight indexing", "mdworker_shared": "Spotlight indexing",
    "backupd": "Time Machine", "Dropbox": "Dropbox sync",
    "nesessionmanager": "network filters and VPNs",
    "claude": "Claude Code", "photoanalysisd": "Photos analysis",
}
# Processes macOS needs: never offered for quitting.
PROTECTED = {"kernel_task", "launchd", "WindowServer", "loginwindow", "coreaudiod",
             "fileproviderd", "pmd", "BESAgent", "claude", "Terminal", "tmux", "bash", "zsh"}

def sh(*cmd): return subprocess.run(cmd, capture_output=True, text=True).stdout

def app_of(path):
    """An app's name from its process path: the outermost X.app, else the file name."""
    m = re.search(r"/([^/]+)\.app/", path + "/")
    return (m.group(1), path[:m.end() - 1]) if m else (os.path.basename(path), None)

def size(s):
    """A top memory figure such as 1099M+ or 6128K, in bytes."""
    m = re.match(r"([\d.]+)([BKMGT]?)", s)
    return float(m.group(1)) * 1024 ** "BKMGT".index(m.group(2) or "B") if m else 0

def human(b): return f"{b / 2**30:.1f}G" if b >= 2**30 else f"{b / 2**20:.0f}M"

def sample():
    """Two top samples one second apart; the second has real CPU figures."""
    out = sh("top", "-l", "2", "-s", "1", "-stats", "pid,cpu,mem")
    second = out.split("Processes:")[-1]
    idle = float(re.search(r"([\d.]+)% idle", second).group(1))
    phys = re.search(r"PhysMem: (\S+) used .*?(\S+) compressor\), (\S+) unused", second)
    procs = {}
    for line in second.splitlines():
        f = line.split()
        if len(f) == 3 and f[0].isdigit():
            procs[int(f[0])] = (float(f[1]), size(f[2]))
    return idle, size(phys.group(2)), size(phys.group(3)), procs

def main():
    host = sh("scutil", "--get", "LocalHostName").strip()
    boot = int(re.search(r"sec = (\d+)", sh("sysctl", "-n", "kern.boottime")).group(1))
    cores = int(sh("sysctl", "-n", "hw.ncpu"))
    ram = int(sh("sysctl", "-n", "hw.memsize"))
    load = float(sh("sysctl", "-n", "vm.loadavg").split()[1])
    swap = dict(re.findall(r"(total|used) = ([\d.]+)M", sh("sysctl", "-n", "vm.swapusage")))
    swap_used, swap_total = float(swap["used"]) * 2**20, float(swap["total"]) * 2**20
    idle, compressed, free, procs = sample()

    # Group processes into apps, so Chrome's forty helpers count as one Google Chrome. macOS
    # records which process is responsible for each one, so a web view that Apple's WebKit
    # runs for Muse counts as Muse.
    table = {}
    for line in sh("ps", "-Ao", "pid=,user=,comm=").splitlines():
        pid, user, path = line.split(None, 2)
        table[int(pid)] = (user, path)
    apps = defaultdict(lambda: {"cpu": 0.0, "mem": 0.0, "pids": [], "bundle": None,
                                "mine": False, "webview": False})
    for pid, (user, path) in table.items():
        if pid not in procs: continue
        owner = responsible(pid)
        name, bundle = app_of(table.get(owner, table[pid])[1])
        a = apps[name]; cpu, mem = procs[pid]
        a["cpu"] += cpu; a["mem"] += mem; a["pids"].append(pid)
        a["webview"] |= "WebKit.WebContent" in path and owner != pid
        if bundle and bundle.startswith("/Applications/"): a["bundle"] = bundle
        a["mine"] |= user == os.environ.get("USER")
    by_mem = sorted(apps.items(), key=lambda kv: -kv[1]["mem"])
    by_cpu = sorted(apps.items(), key=lambda kv: -kv[1]["cpu"])

    # Each measure gets a level: ok, warn, or bad.
    queued = load / cores
    load_lv = "bad" if queued > 4 else "warn" if queued > 1.5 else "ok"
    cpu_lv = "bad" if idle < 10 else "warn" if idle < 30 else "ok"
    swap_full = swap_used / swap_total if swap_total else 0
    # macOS keeps free memory low on purpose, filling it with cache; its own pressure level
    # (1 normal, 2 warning, 4 critical) says whether apps actually wait for memory.
    pressure = int(sh("sysctl", "-n", "kern.memorystatus_vm_pressure_level") or 1)
    mem_lv = ("bad" if pressure >= 4 or (pressure == 2 and load_lv == "bad")
              else "warn" if pressure == 2 else "ok")

    quittable = lambda items: next(((n, a) for n, a in items
                                    if n not in PROTECTED and a.get("mine")), (None, None))
    if mem_lv == "bad":
        name, app = quittable(by_mem)
        verdict = (red("OUT OF MEMORY"), "apps are waiting for memory, not for the CPU",
                   f"Quit {name} ({human(app['mem'])}) and it should recover." if name else "")
    elif cpu_lv == "bad":
        name, app = quittable(by_cpu)
        verdict = (red("CPU HOG"), "the CPU is busy all the time",
                   f"Quit {name} ({app['cpu']:.0f}% CPU) and it should recover." if name else "")
    elif load_lv == "bad":
        name = None
        verdict = (yellow("WAITING ON DISK"), "processes wait while the CPU and memory are fine",
                   "Look at the CPU list for sync or scanning; it usually passes.")
    else:
        name = None
        verdict = (green("HEALTHY"), "nothing is holding this Mac up", "")

    days = (time.time() - boot) / 86400
    print(dim(f"{host} · {time.strftime('%H:%M')} · up {days:.0f} days"))
    print()
    print(f"  {head(f'{"Verdict":<10}')}  {verdict[0]} — {verdict[1]}")
    if verdict[2]: print(" " * 14 + verdict[2])
    print()

    # Compressed memory and swap get their own levels; the verdict uses only the pressure.
    comp_lv = "warn" if compressed > ram / 3 else "ok"
    swap_lv = "bad" if swap_full > 0.8 else "warn" if swap_full > 0.6 else "ok"
    pressure_word = {1: "normal", 2: "warning", 4: "critical"}.get(pressure, str(pressure))
    # Each bar fills with its measure: the queue against 4 programs per core, the CPU's busy
    # share, macOS's pressure level, compressed memory against RAM, and swap against its size.
    def bar(frac, lv):
        n = max(0, min(10, round(frac * 10)))
        return LEVEL[lv]("■" * n) + dim("·" * (10 - n)) + "  " + LEVEL[lv](lv)
    rows = [("Waiting", f"{load:.0f} programs running or queued, {cores} cores", queued / 4, load_lv),
            ("CPU", f"{100 - idle:.0f}% busy", 1 - idle / 100, cpu_lv),
            ("Memory", f"{human(ram)} total, pressure {pressure_word}",
             {1: 0.2, 2: 0.6}.get(pressure, 1.0), mem_lv),
            ("Compressed", f"{human(compressed):<6} unused memory packed to fit in RAM",
             compressed / ram, comp_lv),
            ("Swap", f"{human(swap_used)} of {human(swap_total)}  memory moved to disk, slow",
             swap_full, swap_lv)]
    for label, text, frac, lv in rows:
        print(f"  {head(f'{label:<10}')}  {text:<44}{bar(frac, lv)}")
    print()

    def gloss(n, a):
        if n == "Google Chrome": return chrome_gloss()
        if a["webview"]: return "web view included"
        return GLOSS.get(n, "")
    def top3(label, items, fmt):
        for i, (n, a) in enumerate(items[:3]):
            print(f"  {head(f'{label if i == 0 else "":<10}')}  {n[:20]:<20} {fmt(a):>6}   "
                  f"{dim(gloss(n, a))}")
        print()
    top3("Memory", by_mem, lambda a: human(a["mem"]))
    top3("CPU", by_cpu, lambda a: f"{a['cpu']:.0f}%")

    if name and sys.stdin.isatty(): offer(name, apps[name])

def responsible(pid):
    """The process macOS holds responsible for pid: the app behind an XPC helper."""
    try:
        import ctypes
        owner = ctypes.CDLL(None).responsibility_get_pid_responsible_for_pid(pid)
        return owner if owner > 0 else pid
    except (AttributeError, OSError):
        return pid

def chrome_gloss():
    """Chrome's open tabs and installed extensions, the usual reasons for its memory."""
    try:
        tabs = subprocess.run(["osascript", "-e", 'tell application "Google Chrome" to '
                               "count (tabs of every window)"],
                              capture_output=True, text=True, timeout=3).stdout
        tabs = sum(int(n) for n in re.findall(r"\d+", tabs))
    except subprocess.TimeoutExpired:
        return ""
    ext = os.path.expanduser("~/Library/Application Support/Google/Chrome/Default/Extensions")
    count = len(os.listdir(ext)) if os.path.isdir(ext) else 0
    return f"{tabs} tabs, {count} extensions"

def offer(name, app):
    """Ask to quit the blamed app: gently (it saves its state), or by force."""
    try:
        answer = input(f"  Quit {bold(name)}?  {bold('q')} quit · {bold('f')} force quit · "
                       f"{bold('Enter')} leave it  ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print(); return
    if answer == "q":
        if app["bundle"]:   # a real app quits itself, saving tabs and documents
            subprocess.run(["osascript", "-e", f'tell application "{app["bundle"]}" to quit'])
        else:
            kill(app["pids"], signal.SIGTERM)
        print(f"  Asked {name} to quit. Run stuck again in a minute.")
    elif answer == "f":
        kill(app["pids"], signal.SIGKILL)
        print(f"  Force quit {name}: unsaved work in it is lost. Run stuck again in a minute.")

def kill(pids, sig):
    for pid in pids:
        try: os.kill(pid, sig)
        except (ProcessLookupError, PermissionError): pass

if __name__ == "__main__":
    main()
