"""AlfDROID's status page, built when it is asked for: which services run and answer on their
port, the battery, load, memory, storage and uptime, and the Wi-Fi and Tailscale addresses.
Load and uptime, and the Wi-Fi name, are readable only as root, through su."""
import html
import json
import os
import re
import shutil
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

BOOT = Path("~/.termux/boot").expanduser()


def boot_services():
    """Each service as (name, what pgrep -f looks for, port it answers on or None, what it is),
    from the lines `# status: name | pattern | port or - | what` in the boot scripts, so a
    service shows here as soon as the script that starts it is in the boot folder."""
    found = []
    for script in sorted(BOOT.iterdir()):
        try:
            lines = script.read_text().splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        for line in lines:
            if line.startswith("# status:"):
                name, pattern, port, what = (f.strip() for f in line[9:].split("|"))
                found.append((name, pattern, None if port == "-" else int(port), what))
    return found


def run(cmd, timeout=5):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""


def answers(port):
    try:
        socket.create_connection(("127.0.0.1", port), 0.5).close()
        return True
    except OSError:
        return False


def span(seconds):
    d, rest = divmod(int(seconds), 86400)
    h, m = rest // 3600, rest % 3600 // 60
    return f"{d} d {h} h" if d else f"{h} h {m} min"


def gb(n):
    return f"{n / 1e9:.1f}"


def services(public_name):
    rows = []
    for name, pattern, port, what in boot_services():
        running = bool(run(["pgrep", "-f", pattern]).strip())
        up = running and (port is None or answers(port))
        note = what
        if name == "radio" and up:
            try:
                s = json.load(urllib.request.urlopen("http://127.0.0.1:8080/api/status", timeout=3))
                note += ", on" if s.get("powered") else ", off"
            except Exception:
                pass
        if name == "droid-serve" and running and not public_name:
            # Its process runs before it logs in; without a name Funnel serves nothing
            up = False
            note += ", not logged in"
        elif running and not up:
            note += ", not answering"
        rows.append((up, name, f":{port}" if port else "", note))
    return rows


def page(public_name):
    root = run(["su", "-c", "cat /proc/loadavg /proc/uptime; cmd wifi status"]).splitlines()
    load = root[0].split()[:3] if root else ["?"] * 3
    uptime = float(root[1].split()[0]) if len(root) > 1 else None
    ssid = next((m[1] for l in root if (m := re.search(r'SSID: "?([^",]+)', l))), "?")

    try:
        bat = json.loads(run(["timeout", "10", "termux-battery-status"], 12))
        state = bat["status"].lower().replace("_", " ")
        battery = f'{bat["percentage"]}%, {state}, {bat["temperature"]:.0f} °C, health {bat["health"].lower()}'
    except Exception:
        battery = "?"
    mem = dict(l.split(":", 1) for l in open("/proc/meminfo") if ":" in l)
    total, avail = (int(mem[k].split()[0]) * 1024 for k in ("MemTotal", "MemAvailable"))
    disk = shutil.disk_usage(os.path.expanduser("~"))
    try:
        wifi = json.loads(run(["timeout", "10", "termux-wifi-connectioninfo"], 12))
        wifi = f'{ssid}, {wifi["ip"]}, {wifi["rssi"]} dBm, {wifi["link_speed_mbps"]} Mb/s'
    except Exception:
        wifi = ssid
    tun = re.search(r"inet (100\.\d+\.\d+\.\d+)", run(["ifconfig"]))

    phone = [
        ("battery", battery),
        ("load", f'{" ".join(load)} over 1, 5 and 15 min, {os.cpu_count()} CPUs'),
        ("memory", f"{gb(total - avail)} of {gb(total)} GB in use"),
        ("storage", f"{gb(disk.free)} of {gb(disk.total)} GB free"),
    ]
    if uptime is not None:
        boot = time.localtime(time.time() - uptime)
        phone.append(("uptime", f'{span(uptime)}, since {time.strftime("%a", boot)} '
                                f'{boot.tm_mday} {time.strftime("%b", boot)} {boot.tm_hour}:{boot.tm_min:02d}'))
    network = [("Wi-Fi", wifi), ("Tailscale", tun[1] if tun else "?")]
    if public_name:
        network.append(("droid-serve", public_name))

    svc = "".join(
        f'<tr><td class="{"on" if up else "off"}">{"●" if up else "○"}</td><td>{name}</td>'
        f"<td>{port}</td><td>{html.escape(note)}</td></tr>"
        for up, name, port, note in services(public_name))
    table = lambda rows: "".join(f"<tr><th>{k}</th><td>{html.escape(v)}</td></tr>" for k, v in rows)
    now = time.localtime()
    stamp = f'{time.strftime("%a", now)} {now.tm_mday} {time.strftime("%b", now)} {now.tm_hour}:{now.tm_min:02d}'
    return f"""<!doctype html>
<html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1">
<title>AlfDROID status</title>
<link rel=icon href="/favicon.ico" type="image/svg+xml">
<style>
:root{{color-scheme:dark}}
*{{box-sizing:border-box}}
body{{margin:0;background:#111;color:#ddd;font:15px -apple-system,system-ui,sans-serif;padding:24px 16px}}
h1{{font-size:22px;font-weight:600;margin:0 0 4px}}
.when{{color:#7a7a7a;font-size:13px;margin:0 0 18px}}
.when a{{color:#9a9a9a}}
.card{{border:1px solid #333;border-left:4px solid var(--c);border-radius:12px;padding:12px 14px;margin:0 0 14px;max-width:620px;overflow-x:auto}}
.card h2{{font-size:16px;margin:0 0 6px;color:var(--c)}}
table{{border-collapse:collapse;font-variant-numeric:tabular-nums}}
td,th{{padding:3px 10px 3px 0;vertical-align:top;text-align:left;font-weight:normal}}
th{{color:#9a9a9a;white-space:nowrap}}
td:nth-child(3){{color:#7a7a7a}}
.on{{color:#b3de69}}.off{{color:#fb8072}}
</style></head><body>
<h1>AlfDROID status</h1>
<p class=when>As of {stamp}. <a href="/status">Refresh</a> · <a href="/">Home</a></p>
<div class=card style="--c:#bebada"><h2>Services</h2><table>{svc}</table></div>
<div class=card style="--c:#80b1d3"><h2>Phone</h2><table>{table(phone)}</table></div>
<div class=card style="--c:#fdb462"><h2>Network</h2><table>{table(network)}</table></div>
</body></html>"""
