#!/usr/bin/env python3
"""HTTP API and LAN relay for playing Jellyfin movies and episodes on a Samsung Tizen TV via DLNA."""

import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from dlna import dlna_play, dlna_set_volume, dlna_stop, load_config

_CFG = load_config()
TV_IP = os.environ.get("TV_IP", _CFG.get("TV_IP", _CFG.get("GAZZETTINO_TV_IP", "192.0.2.20")))
LAN_IP = os.environ.get("TV_LAN_IP", _CFG.get("TV_LAN_IP", _CFG.get("GAZZETTINO_LAN_IP", "192.0.2.1")))
API_PORT = int(os.environ.get("TV_PORT", _CFG.get("TV_PORT", "8091")))
RELAY_PORT = int(os.environ.get("TV_RELAY_PORT", _CFG.get("TV_RELAY_PORT", "8096")))
JELLYFIN_URL = os.environ.get("TV_JELLYFIN_URL", _CFG.get("TV_JELLYFIN_URL", "http://198.51.100.10:8096")).rstrip("/")
JELLYFIN_KEY = os.environ.get("TV_JELLYFIN_API_KEY", _CFG.get("TV_JELLYFIN_API_KEY", ""))

LOCK = threading.Lock()
STATE = {"item": None, "upstream": None, "since": None}


def log(msg):
    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"{ts} {msg}", flush=True)


def tv_online(timeout=2):
    import socket

    try:
        with socket.create_connection((TV_IP, 9197), timeout=timeout):
            return True
    except OSError:
        return False


def jellyfin_items(query=None):
    params = {
        "Recursive": "true",
        "IncludeItemTypes": "Movie,Episode",
        "Fields": "SeriesName,ParentIndexNumber,IndexNumber",
        "SortBy": "SeriesName,ParentIndexNumber,IndexNumber,SortName",
    }
    url = f"{JELLYFIN_URL}/Items?{urllib.parse.urlencode(params)}"
    headers = {}
    if JELLYFIN_KEY:
        headers["Authorization"] = f'MediaBrowser Token="{JELLYFIN_KEY}"'
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as r:
        data = json.loads(r.read().decode())
    items = []
    q = (query or "").strip().lower()
    for x in data.get("Items", []):
        rec = {
            "id": x["Id"],
            "type": x.get("Type"),
            "series": x.get("SeriesName"),
            "season": x.get("ParentIndexNumber"),
            "episode": x.get("IndexNumber"),
            "title": x.get("Name"),
        }
        hay = " ".join(str(v) for v in (rec["series"], rec["title"], rec["id"]) if v).lower()
        if not q or q in hay:
            items.append(rec)
    return items


def format_title(item):
    if item.get("type") == "Episode" and item.get("series"):
        s = item.get("season") or 0
        e = item.get("episode") or 0
        return f"{item['series']} S{s:02d}E{e:02d} - {item.get('title') or ''}".strip(" -")
    return item.get("title") or item["id"]


def ensure_tv_awake():
    if tv_online():
        return
    subprocess.run([sys.executable, str(SCRIPT_DIR / "tv-power.py"), "on"], check=True, timeout=15)
    for _ in range(25):
        if tv_online():
            return
        time.sleep(1)
    raise RuntimeError("TV did not come online after Wake-on-LAN")


def pick_item(body):
    item_id = body.get("id")
    items = jellyfin_items(body.get("query"))
    if item_id:
        match = [i for i in items if i["id"].lower() == item_id.lower()]
        if match:
            return match[0]
        return {"id": item_id, "title": body.get("title") or item_id}
    season = body.get("season")
    episode = body.get("episode")
    if season is not None:
        items = [i for i in items if i.get("season") == int(season)]
    if episode is not None:
        items = [i for i in items if i.get("episode") == int(episode)]
    if not items:
        raise ValueError("no matching item found in Jellyfin")
    return items[0]


class RelayHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _proxy(self, method):
        if not self.path.startswith("/video.mkv"):
            self.send_error(404)
            return
        with LOCK:
            upstream = STATE["upstream"]
        if not upstream:
            self.send_error(404, "nothing queued")
            return
        headers = {}
        if "Range" in self.headers:
            headers["Range"] = self.headers["Range"]
        log(f"relay {self.client_address[0]} {method} {self.path} {headers}")
        req = urllib.request.Request(upstream, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as up:
                self.send_response(up.status)
                for h in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
                    v = up.headers.get(h)
                    if v:
                        self.send_header(h, v)
                self.send_header("transferMode.dlna.org", "Streaming")
                self.end_headers()
                if method == "GET":
                    while chunk := up.read(65536):
                        self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            log(f"relay err={exc}")

    def do_HEAD(self):
        self._proxy("HEAD")

    def do_GET(self):
        self._proxy("GET")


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
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/status":
            with LOCK:
                item = STATE["item"]
                since = STATE["since"]
            self._send_json(200, {"tv_online": tv_online(), "playing": item, "since": since})
            return
        if parsed.path == "/library":
            qs = urllib.parse.parse_qs(parsed.query)
            q = qs.get("q", [None])[0]
            try:
                self._send_json(200, {"items": jellyfin_items(q)})
            except Exception as exc:
                self._send_json(502, {"error": str(exc)})
            return
        self._send_json(404, {"error": "not found"})

    def do_POST(self):
        if not self._allowed():
            self._send_json(403, {"error": "forbidden"})
            return
        try:
            body = self._read_json()
            if self.path == "/play":
                item = pick_item(body)
                title = format_title(item)
                upstream = f"{JELLYFIN_URL}/Videos/{item['id']}/stream.mkv?static=true"
                media_url = f"http://{LAN_IP}:{RELAY_PORT}/video.mkv"
                with LOCK:
                    STATE["item"] = {"id": item["id"], "title": title}
                    STATE["upstream"] = upstream
                    STATE["since"] = dt.datetime.now().isoformat(timespec="seconds")
                ensure_tv_awake()
                if "volume" in body and body["volume"] is not None:
                    dlna_set_volume(TV_IP, max(0, min(100, int(body["volume"]))))
                dlna_play(TV_IP, media_url, title, "video/x-matroska")
                self._send_json(200, {"playing": title, "id": item["id"]})
            elif self.path == "/stop":
                dlna_stop(TV_IP)
                with LOCK:
                    STATE["item"] = None
                    STATE["upstream"] = None
                    STATE["since"] = None
                self._send_json(200, {"stopped": True})
            elif self.path == "/volume":
                if "volume" not in body:
                    raise ValueError("volume is required (0-100)")
                vol = max(0, min(100, int(body["volume"])))
                status = dlna_set_volume(TV_IP, vol)
                self._send_json(200, {"volume": vol, "status": status})
            elif self.path == "/off":
                try:
                    dlna_stop(TV_IP)
                except Exception as exc:
                    log(f"stop before off err={exc}")
                with LOCK:
                    STATE["item"] = None
                    STATE["upstream"] = None
                    STATE["since"] = None
                r = subprocess.run([sys.executable, str(SCRIPT_DIR / "tv-power.py"), "off"], capture_output=True, text=True, timeout=20)
                self._send_json(200 if r.returncode == 0 else 502, {"rc": r.returncode, "out": (r.stdout + r.stderr).strip()})
            else:
                self._send_json(404, {"error": "not found"})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception as exc:
            log(f"api err={exc}")
            self._send_json(502, {"error": str(exc)})


def main():
    relay = ThreadingHTTPServer(("0.0.0.0", RELAY_PORT), RelayHandler)
    threading.Thread(target=relay.serve_forever, daemon=True).start()
    log(f"relay listening on :{RELAY_PORT}")
    api = ThreadingHTTPServer(("0.0.0.0", API_PORT), APIHandler)
    log(f"api listening on :{API_PORT}")
    api.serve_forever()


if __name__ == "__main__":
    main()
