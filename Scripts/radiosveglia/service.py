#!/usr/bin/env python3
"""Radiosveglia: scheduler, Cast/TV controller, and HTTP API for Muse; plays the Rai FVG gazzettino."""

import datetime as dt
import html
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RELINKER = "https://mediapolis.rai.it/relinker/relinkerServlet.htm?cont=1330078&output=7"
VALID_TARGETS = ("mini", "tv", "both", "none")

CONFIG_DIR = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config")) / "radiosveglia"
DATA_DIR = pathlib.Path(os.environ.get("XDG_DATA_HOME", pathlib.Path.home() / ".local/share")) / "radiosveglia"
STATE_FILE = DATA_DIR / "state.json"
LOG_FILE = DATA_DIR / "service.log"
SCRIPT_DIR = pathlib.Path(__file__).resolve().parent


def load_config():
    cfg = {}
    path = CONFIG_DIR / "config"
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
    return cfg


CFG = load_config()
MINI_IP = os.environ.get("RADIOSVEGLIA_MINI_IP", CFG.get("RADIOSVEGLIA_MINI_IP", "192.0.2.10"))
MINI_NAME = os.environ.get("RADIOSVEGLIA_MINI_NAME", CFG.get("RADIOSVEGLIA_MINI_NAME", "Bedroom Speaker"))
TV_IP = os.environ.get("RADIOSVEGLIA_TV_IP", CFG.get("RADIOSVEGLIA_TV_IP", "192.0.2.20"))
LAN_IP = os.environ.get("RADIOSVEGLIA_LAN_IP", CFG.get("RADIOSVEGLIA_LAN_IP", "192.0.2.1"))
RELAY_PORT = int(os.environ.get("RADIOSVEGLIA_RELAY_PORT", CFG.get("RADIOSVEGLIA_RELAY_PORT", "8765")))
API_PORT = int(os.environ.get("RADIOSVEGLIA_API_PORT", CFG.get("RADIOSVEGLIA_API_PORT", "8090")))
TV_CTRL = f"http://{TV_IP}:9197/upnp/control/AVTransport1"
TV_RENDER_CTRL = f"http://{TV_IP}:9197/upnp/control/RenderingControl1"
RELAY_URL = f"http://{LAN_IP}:{RELAY_PORT}/gazzettino.mp3"

DEFAULT_STATE = {
    "default_volume": 40,
    "default_tv_volume": None,
    "duration_min": 30,
    "default_targets": {
        "07:19": "mini",
        "08:29": "mini",
        "12:14": "mini",
        "12:29": "mini",
        "14:29": "mini",
        "14:59": "mini",
        "18:29": "mini",
    },
    "overrides": {},
    "skip_dates": [],
    "last_run": None,
    "last_error": None,
    "active_targets": [],
    "active_since": None,
}

LOCK = threading.RLock()
RELAY_SERVER = None
RELAY_LOCK = threading.Lock()
AUTO_STOP_TIMER = None


def log(msg):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{ts} {msg}"
    print(line, flush=True)
    with LOG_FILE.open("a") as f:
        f.write(line + "\n")


def load_state():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text())
            merged = dict(DEFAULT_STATE)
            merged.update(data)
            merged["default_targets"] = {**DEFAULT_STATE["default_targets"], **data.get("default_targets", {})}
            return merged
        except Exception as exc:
            log(f"WARN state load failed: {exc}")
    return json.loads(json.dumps(DEFAULT_STATE))


def save_state(state):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    tmp.replace(STATE_FILE)


STATE = load_state()


def _easter_sunday(year):
    """Gregorian Easter Sunday via the anonymous Meeus/Jones/Butcher algorithm."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return dt.date(year, month, day + 1)


def is_italian_holiday(day):
    fixed = {(1, 1), (1, 6), (4, 25), (5, 1), (6, 2), (8, 15), (11, 1), (12, 8), (12, 25), (12, 26)}
    if (day.month, day.day) in fixed:
        return True
    easter = _easter_sunday(day.year)
    return day in (easter, easter + dt.timedelta(days=1))


def schedule_for_date(day):
    if day.isoweekday() == 7 or is_italian_holiday(day):
        return ["08:29", "12:14", "18:29"]
    if day.isoweekday() == 6:
        return ["07:19", "12:29", "14:29", "18:29"]
    return ["07:19", "12:29", "14:59", "18:29"]


def effective_target(date_str, hhmm):
    with LOCK:
        if date_str in STATE["skip_dates"]:
            return "none"
        key = f"{date_str} {hhmm}"
        if key in STATE["overrides"]:
            return STATE["overrides"][key]
        return STATE["default_targets"].get(hhmm, "mini")


def next_broadcast(now=None):
    now = now or dt.datetime.now()
    for offset in range(0, 8):
        day = (now + dt.timedelta(days=offset)).date()
        date_str = day.isoformat()
        for hhmm in schedule_for_date(day):
            hour, minute = map(int, hhmm.split(":"))
            when = dt.datetime(day.year, day.month, day.day, hour, minute)
            if when > now:
                return when, date_str, hhmm, effective_target(date_str, hhmm)
    return None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def resolve_hls_url():
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(RELINKER, headers={"User-Agent": "rainet/1.0"})
    try:
        opener.open(req, timeout=10)
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308):
            return e.headers["Location"]
        raise
    raise RuntimeError("Relinker did not redirect")


def run_catt(args, timeout=20):
    return subprocess.run(
        ["catt", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def mini_play(volume):
    url = resolve_hls_url()
    log(f"mini_play url={url} vol={volume}")
    subprocess.run(["ping", "-c", "3", "-i", "1", MINI_IP], capture_output=True, timeout=10)
    try:
        run_catt(["-d", MINI_IP, "status"], timeout=10)
    except Exception:
        pass
    for attempt in (1, 2, 3):
        dev = MINI_NAME if attempt == 3 else MINI_IP
        try:
            run_catt(["-d", dev, "volume", str(volume)], timeout=15)
            run_catt(["-d", dev, "cast", url], timeout=20)
            for _ in range(6):
                time.sleep(5)
                res = run_catt(["-d", dev, "status"], timeout=15)
                out = (res.stdout + "\n" + res.stderr).strip()
                if "PLAYING" in out:
                    log(f"mini_play ok attempt={attempt} dev={dev}")
                    return
                if "Error" in out:
                    log(f"mini_play attempt={attempt} dev={dev} status={out.splitlines()[0]}")
            run_catt(["-d", dev, "stop"], timeout=10)
        except Exception as exc:
            log(f"mini_play attempt={attempt} dev={dev} exc={exc}")
        time.sleep(3)
    raise RuntimeError("Mini playback did not enter PLAYING state")


def mini_stop():
    for dev in (MINI_IP, MINI_NAME):
        try:
            res = run_catt(["-d", dev, "stop"], timeout=12)
            if res.returncode == 0:
                log(f"mini_stop ok dev={dev}")
                return
        except Exception as exc:
            log(f"mini_stop dev={dev} exc={exc}")


def tv_dlna_soap(action, body, ctrl=TV_CTRL, svc="urn:schemas-upnp-org:service:AVTransport:1", timeout=8):
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        f'<s:Body><u:{action} xmlns:u="{svc}">{body}</u:{action}></s:Body>'
        "</s:Envelope>"
    ).encode()
    req = urllib.request.Request(
        ctrl,
        data=xml,
        headers={
            "Content-Type": 'text/xml; charset="utf-8"',
            "SOAPAction": f'"{svc}#{action}"',
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = r.read().decode(errors="replace")
        log(f"tv_dlna {action}: {r.status}")
        return resp


def tv_get_volume(timeout=8):
    try:
        resp = tv_dlna_soap(
            "GetVolume",
            "<InstanceID>0</InstanceID><Channel>Master</Channel>",
            ctrl=TV_RENDER_CTRL,
            svc="urn:schemas-upnp-org:service:RenderingControl:1",
            timeout=timeout,
        )
        m = re.search(r"<CurrentVolume>(\d+)</CurrentVolume>", resp)
        return int(m.group(1)) if m else None
    except Exception:
        return None


def tv_set_volume(volume):
    vol = max(0, min(100, int(volume)))
    tv_dlna_soap(
        "SetVolume",
        f"<InstanceID>0</InstanceID><Channel>Master</Channel><DesiredVolume>{vol}</DesiredVolume>",
        ctrl=TV_RENDER_CTRL,
        svc="urn:schemas-upnp-org:service:RenderingControl:1",
    )
    log(f"tv_set_volume {vol}")
    return vol


def mini_get_volume(timeout=8):
    """The Mini's current volume, from catt status, or None when it does not answer."""
    try:
        res = run_catt(["-d", MINI_IP, "status"], timeout=timeout)
        for line in res.stdout.splitlines():
            if line.startswith("Volume:"):
                return int(line.split(":")[1])
    except Exception as exc:
        log(f"mini_get_volume exc={exc}")
    return None


def mini_set_volume(volume):
    vol = max(0, min(100, int(volume)))
    for dev in (MINI_IP, MINI_NAME):
        try:
            res = run_catt(["-d", dev, "volume", str(vol)], timeout=12)
            if res.returncode == 0:
                log(f"mini_set_volume {vol} dev={dev}")
                return vol
        except Exception as exc:
            log(f"mini_set_volume dev={dev} exc={exc}")
    raise RuntimeError("Failed to set Mini volume")


BATTERY = pathlib.Path("/sys/class/power_supply/battery")
BATTERY_LOW = 20  # percent: at or below it, and not charging, Muse asks for a charge


def battery():
    try:
        level = int((BATTERY / "capacity").read_text())
        charging = (BATTERY / "status").read_text().strip() in ("Charging", "Full")
    except (OSError, ValueError):
        return None
    return {"level": level, "charging": charging, "low": level <= BATTERY_LOW and not charging}


def tv_online(timeout=2):
    try:
        with urllib.request.urlopen(f"http://{TV_IP}:9197/dmr", timeout=timeout):
            return True
    except Exception:
        return False


def ensure_relay():
    global RELAY_SERVER
    with RELAY_LOCK:
        if RELAY_SERVER is not None:
            return

        class RelayHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                log("relay " + (fmt % args))

            def do_HEAD(self):
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("transferMode.dlna.org", "Streaming")
                self.send_header("contentFeatures.dlna.org", "DLNA.ORG_PN=MP3;DLNA.ORG_OP=00;DLNA.ORG_CI=1")
                self.end_headers()

            def do_GET(self):
                if not self.path.startswith("/gazzettino.mp3"):
                    self.send_error(404)
                    return
                hls = resolve_hls_url()
                log(f"relay GET {self.client_address[0]} -> {hls}")
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("transferMode.dlna.org", "Streaming")
                self.send_header("contentFeatures.dlna.org", "DLNA.ORG_PN=MP3;DLNA.ORG_OP=00;DLNA.ORG_CI=1")
                self.end_headers()
                proc = subprocess.Popen(
                    [
                        "ffmpeg",
                        "-loglevel", "warning",
                        "-reconnect", "1",
                        "-reconnect_streamed", "1",
                        "-reconnect_delay_max", "5",
                        "-i", hls,
                        "-vn",
                        "-c:a", "libmp3lame",
                        "-b:a", "128k",
                        "-ar", "44100",
                        "-f", "mp3",
                        "pipe:1",
                    ],
                    stdout=subprocess.PIPE,
                )
                try:
                    while chunk := proc.stdout.read(8192):
                        self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    log("relay client disconnected")
                finally:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()

        RELAY_SERVER = ThreadingHTTPServer(("0.0.0.0", RELAY_PORT), RelayHandler)
        threading.Thread(target=RELAY_SERVER.serve_forever, daemon=True).start()
        log(f"relay started on {RELAY_URL}")


def tv_play(tv_volume=None):
    ensure_relay()
    if not tv_online():
        subprocess.run([sys.executable, str(SCRIPT_DIR.parent / "tv" / "tv.py"), "on"], check=True, timeout=15)
        for _ in range(25):
            if tv_online():
                break
            time.sleep(1)
        if not tv_online():
            raise RuntimeError("TV did not come online after Wake-on-LAN")
    if tv_volume is not None:
        tv_set_volume(tv_volume)
    meta = html.escape(
        '<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
        '<item id="0" parentID="-1" restricted="1">'
        "<dc:title>Rai FVG GR Regionale</dc:title>"
        "<upnp:class>object.item.audioItem.audioBroadcast</upnp:class>"
        f'<res protocolInfo="http-get:*:audio/mpeg:*">{html.escape(RELAY_URL)}</res>'
        "</item></DIDL-Lite>"
    )
    tv_dlna_soap(
        "SetAVTransportURI",
        f"<InstanceID>0</InstanceID><CurrentURI>{html.escape(RELAY_URL)}</CurrentURI>"
        f"<CurrentURIMetaData>{meta}</CurrentURIMetaData>",
    )
    tv_dlna_soap("Play", "<InstanceID>0</InstanceID><Speed>1</Speed>")


def tv_stop(power_off=True):
    try:
        tv_dlna_soap("Stop", "<InstanceID>0</InstanceID>")
    except Exception as exc:
        log(f"tv_stop dlna exc={exc}")
    if power_off and tv_online():
        try:
            res = subprocess.run(
                [sys.executable, str(SCRIPT_DIR.parent / "tv" / "tv.py"), "off"],
                capture_output=True,
                text=True,
                timeout=25,
            )
            log(f"tv_power off rc={res.returncode} {res.stdout.strip()} {res.stderr.strip()}")
        except Exception as exc:
            log(f"tv_power off exc={exc}")


def target_list(target):
    if target == "both":
        return ["mini", "tv"]
    if target in ("mini", "tv"):
        return [target]
    return []


def schedule_auto_stop(minutes):
    global AUTO_STOP_TIMER
    if AUTO_STOP_TIMER is not None:
        AUTO_STOP_TIMER.cancel()
    if minutes and minutes > 0:
        AUTO_STOP_TIMER = threading.Timer(minutes * 60, lambda: stop_playback("both", power_off_tv=False))
        AUTO_STOP_TIMER.daemon = True
        AUTO_STOP_TIMER.start()


def start_playback(target, volume=None, tv_volume=None, duration_min=None, source="api"):
    targets = target_list(target)
    if not targets:
        raise ValueError(f"invalid target: {target}")
    with LOCK:
        vol = int(volume if volume is not None else STATE["default_volume"])
        tv_vol = tv_volume if tv_volume is not None else STATE.get("default_tv_volume")
        dur = int(duration_min if duration_min is not None else STATE["duration_min"])
    errors = {}
    started = []
    threads = []

    def run_one(dev):
        try:
            if dev == "mini":
                mini_play(vol)
            elif dev == "tv":
                tv_play(tv_volume=tv_vol)
            started.append(dev)
        except Exception as exc:
            errors[dev] = str(exc)
            log(f"start_playback {dev} failed: {exc}")

    for dev in targets:
        t = threading.Thread(target=run_one, args=(dev,), daemon=True)
        t.start()
        threads.append(t)
    for t in threads:
        t.join()

    now_iso = dt.datetime.now().isoformat(timespec="seconds")
    with LOCK:
        STATE["last_run"] = {"at": now_iso, "source": source, "target": target, "started": started, "errors": errors}
        if errors:
            STATE["last_error"] = {"at": now_iso, "errors": errors}
        if started:
            STATE["active_targets"] = sorted(set(STATE["active_targets"]) | set(started))
            STATE["active_since"] = now_iso
        save_state(STATE)
    if started and dur > 0:
        schedule_auto_stop(dur)
    return {"started": started, "errors": errors}


def stop_playback(target="both", power_off_tv=True):
    global AUTO_STOP_TIMER
    targets = target_list(target)
    if not targets:
        raise ValueError(f"invalid target: {target}")
    with LOCK:
        active = list(STATE["active_targets"])
    to_stop = [d for d in targets if d in active] or targets
    for dev in to_stop:
        if dev == "mini":
            mini_stop()
        elif dev == "tv":
            tv_stop(power_off=power_off_tv)
    with LOCK:
        STATE["active_targets"] = [d for d in STATE["active_targets"] if d not in to_stop]
        if not STATE["active_targets"]:
            STATE["active_since"] = None
            if AUTO_STOP_TIMER is not None:
                AUTO_STOP_TIMER.cancel()
                AUTO_STOP_TIMER = None
        save_state(STATE)
    return {"stopped": to_stop}


def scheduler_loop():
    # Schedule times are one minute before the real start. Every minute, take the next
    # edition whose real start is still ahead, and fire it once it is 90 s away or less.
    last_fired = None
    while True:
        time.sleep(60)
        try:
            now = dt.datetime.now()
            nxt = next_broadcast(now - dt.timedelta(minutes=1))
            if nxt is None:
                continue
            when, date_str, hhmm, target = nxt
            key = f"{date_str} {hhmm}"
            real_start = when + dt.timedelta(minutes=1)
            if (real_start - now).total_seconds() > 90 or last_fired == key:
                continue
            last_fired = key
            target = effective_target(date_str, hhmm)
            with LOCK:
                already_active = list(STATE["active_targets"])
            if already_active:
                log(f"schedule skipping {key} target={target}: already active {already_active}")
                continue
            log(f"schedule firing {key} target={target}")
            if target == "none":
                with LOCK:
                    STATE["last_run"] = {
                        "at": dt.datetime.now().isoformat(timespec="seconds"),
                        "source": "schedule",
                        "target": "none",
                        "started": [],
                        "errors": {},
                    }
                    save_state(STATE)
            else:
                start_playback(target, source="schedule")
        except Exception as exc:
            log(f"scheduler error: {exc}")
            with LOCK:
                STATE["last_error"] = {"at": dt.datetime.now().isoformat(timespec="seconds"), "errors": {"scheduler": str(exc)}}
                save_state(STATE)
            time.sleep(10)


class APIHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        log(f"api {self.client_address[0]} " + (fmt % args))

    def _allowed(self):
        ip = self.client_address[0]
        return ip.startswith("127.") or ip.startswith("100.") or ip.startswith("192.168.")

    def _send_json(self, code, data):
        body = json.dumps(data, indent=2).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode())

    def do_GET(self):
        if not self._allowed():
            self._send_json(403, {"error": "forbidden"})
            return
        if self.path == "/status":
            nxt = next_broadcast()
            online = tv_online(timeout=0.3)
            mini_volume = mini_get_volume()
            with LOCK:
                data = {
                    "now": dt.datetime.now().isoformat(timespec="seconds"),
                    "active_targets": STATE["active_targets"],
                    "active_since": STATE["active_since"],
                    "next": (
                        {
                            "at": nxt[0].isoformat(timespec="seconds"),
                            "date": nxt[1],
                            "time": nxt[2],
                            "target": nxt[3],
                        }
                        if nxt
                        else None
                    ),
                    "default_volume": STATE["default_volume"],
                    "default_tv_volume": STATE.get("default_tv_volume"),
                    "duration_min": STATE["duration_min"],
                    "default_targets": STATE["default_targets"],
                    "overrides": STATE["overrides"],
                    "skip_dates": STATE["skip_dates"],
                    "last_run": STATE["last_run"],
                    "last_error": STATE["last_error"],
                    "tv_online": online,
                    "mini_volume": mini_volume,
                    "tv_volume": tv_get_volume(timeout=0.5) if online else None,
                    "battery": battery(),
                }
            self._send_json(200, data)
            return
        self._send_json(404, {"error": "not found"})

    def do_POST(self):
        if not self._allowed():
            self._send_json(403, {"error": "forbidden"})
            return
        try:
            body = self._read_json()
            if self.path == "/play":
                res = start_playback(
                    body.get("target", "mini"),
                    volume=body.get("volume"),
                    tv_volume=body.get("tv_volume"),
                    duration_min=body.get("duration_min"),
                    source="api",
                )
                self._send_json(200 if not res["errors"] else 502, res)
            elif self.path == "/volume":
                if "volume" not in body:
                    raise ValueError("volume is required (0-100)")
                vol = max(0, min(100, int(body["volume"])))
                target = body.get("target", "tv")
                targets = target_list(target)
                if not targets:
                    raise ValueError(f"invalid target: {target}")
                applied = {}
                errors = {}
                for dev in targets:
                    try:
                        if dev == "mini":
                            applied["mini"] = mini_set_volume(vol)
                        elif dev == "tv":
                            applied["tv"] = tv_set_volume(vol)
                    except Exception as exc:
                        errors[dev] = str(exc)
                if body.get("default"):
                    with LOCK:
                        if "mini" in targets:
                            STATE["default_volume"] = vol
                        if "tv" in targets:
                            STATE["default_tv_volume"] = vol
                        save_state(STATE)
                self._send_json(200 if not errors else 502, {"applied": applied, "errors": errors})
            elif self.path == "/stop":
                res = stop_playback(body.get("target", "both"), power_off_tv=body.get("power_off_tv", False))
                self._send_json(200, res)
            elif self.path == "/off":
                res = stop_playback("tv", power_off_tv=True)
                self._send_json(200, {"off": res["stopped"]})
            elif self.path == "/move":
                to = body.get("to")
                if to not in ("mini", "tv", "both"):
                    raise ValueError("to must be mini, tv, or both")
                new_set = set(target_list(to))
                with LOCK:
                    old_set = set(STATE["active_targets"])
                to_start = sorted(new_set - old_set)
                to_stop = sorted(old_set - new_set)
                started = []
                errors = {}
                for dev in to_start:
                    r = start_playback(dev, volume=body.get("volume"), source="move")
                    started.extend(r["started"])
                    errors.update(r["errors"])
                for dev in to_stop:
                    stop_playback(dev, power_off_tv=body.get("power_off_tv", False))
                self._send_json(200 if not errors else 502, {"started": started, "stopped": to_stop, "errors": errors})
            elif self.path == "/target":
                target = body.get("target")
                hhmm = body.get("time")
                date_str = body.get("date")
                if target not in VALID_TARGETS:
                    raise ValueError(f"target must be one of {VALID_TARGETS}")
                if not hhmm:
                    raise ValueError("time is required (HH:MM)")
                with LOCK:
                    if date_str:
                        STATE["overrides"][f"{date_str} {hhmm}"] = target
                    else:
                        STATE["default_targets"][hhmm] = target
                    save_state(STATE)
                self._send_json(200, {"ok": True, "date": date_str, "time": hhmm, "target": target})
            elif self.path == "/skip":
                date_str = body.get("date")
                if not date_str:
                    raise ValueError("date is required (YYYY-MM-DD)")
                with LOCK:
                    if date_str not in STATE["skip_dates"]:
                        STATE["skip_dates"].append(date_str)
                        STATE["skip_dates"].sort()
                        save_state(STATE)
                self._send_json(200, {"ok": True, "skip_dates": STATE["skip_dates"]})
            elif self.path == "/restore":
                date_str = body.get("date")
                if not date_str:
                    raise ValueError("date is required (YYYY-MM-DD)")
                with LOCK:
                    STATE["skip_dates"] = [d for d in STATE["skip_dates"] if d != date_str]
                    save_state(STATE)
                self._send_json(200, {"ok": True, "skip_dates": STATE["skip_dates"]})
            else:
                self._send_json(404, {"error": "not found"})
        except Exception as exc:
            log(f"api error {self.path}: {exc}")
            self._send_json(400, {"error": str(exc)})


if __name__ == "__main__":
    ensure_relay()
    threading.Thread(target=scheduler_loop, daemon=True).start()
    server = ThreadingHTTPServer(("0.0.0.0", API_PORT), APIHandler)
    log(f"radiosveglia service listening on 0.0.0.0:{API_PORT} (relay {RELAY_PORT})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("radiosveglia service stopped")
