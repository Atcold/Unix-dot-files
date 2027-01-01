#!/usr/bin/env python3
"""tv: control a Samsung Tizen TV and play Jellyfin media via DLNA.

Subcommands:
  tv on                         wake the TV with Wake-on-LAN
  tv off                        power the TV off over the Tizen WebSocket remote
  tv status                     show TV online state and what is playing
  tv library [query]            list or search Jellyfin movies and episodes
  tv play <query|id> [s e]      play a movie or episode on the TV (copies it first if not cached)
  tv cache <query|id> [s e]     copy a movie or episode to the local cache
  tv stop                       stop DLNA playback on the TV
  tv volume <0-100>             set master volume on the TV
  tv serve                      run the HTTP API (:8091) and LAN relay (:8096)
"""

import asyncio
import base64
import datetime as dt
import html
import json
import os
import pathlib
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent


def load_config():
    """Read key=value settings from ~/.config/tv/config, falling back to ~/.config/radiosveglia/config."""
    cfg = {}
    xdg = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config"))
    for name in ("radiosveglia", "tv"):
        path = xdg / name / "config"
        if path.exists():
            for line in path.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    cfg[k.strip()] = v.strip().strip('"').strip("'")
    return cfg


_CFG = load_config()
_XDG = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config"))
TV_IP = os.environ.get("TV_IP", _CFG.get("TV_IP", _CFG.get("RADIOSVEGLIA_TV_IP", "192.0.2.20")))
TV_MAC = os.environ.get("TV_MAC", _CFG.get("TV_MAC", _CFG.get("RADIOSVEGLIA_TV_MAC", "00:00:5E:00:53:00")))
TV_BROADCAST = os.environ.get("TV_BROADCAST", _CFG.get("TV_BROADCAST", _CFG.get("RADIOSVEGLIA_TV_BROADCAST", "192.0.2.255")))
LAN_IP = os.environ.get("TV_LAN_IP", _CFG.get("TV_LAN_IP", _CFG.get("RADIOSVEGLIA_LAN_IP", "192.0.2.1")))
API_PORT = int(os.environ.get("TV_PORT", _CFG.get("TV_PORT", "8091")))
RELAY_PORT = int(os.environ.get("TV_RELAY_PORT", _CFG.get("TV_RELAY_PORT", "8096")))
JELLYFIN_URL = os.environ.get("TV_JELLYFIN_URL", _CFG.get("TV_JELLYFIN_URL", "http://198.51.100.10:8096")).rstrip("/")
JELLYFIN_KEY = os.environ.get("TV_JELLYFIN_API_KEY", _CFG.get("TV_JELLYFIN_API_KEY", ""))
TOKEN_FILE = pathlib.Path(os.environ.get("TV_TOKEN_FILE", _CFG.get("RADIOSVEGLIA_TV_TOKEN_FILE", _XDG / "radiosveglia" / "tv-token.txt")))
# The TV approved this remote under this name; a new name asks for approval again on the TV.
CLIENT_NAME = base64.b64encode(b"gazzettino").decode()

CACHE_DIR = pathlib.Path(os.environ.get("TV_CACHE_DIR", _CFG.get("TV_CACHE_DIR", pathlib.Path.home() / ".local" / "share" / "tv" / "cache")))

LOCK = threading.Lock()
STATE = {"item": None, "upstream": None, "local": None, "since": None}
CACHING = {}  # item id -> {"title", "since"} while a copy is running


def log(msg):
    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"{ts} {msg}", flush=True)


def tv_online(timeout=2):
    try:
        with socket.create_connection((TV_IP, 9197), timeout=timeout):
            return True
    except OSError:
        return False


def wol():
    mac = bytes.fromhex(TV_MAC.replace(":", ""))
    pkt = b"\xff" * 6 + mac * 16
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    for port in (9, 7):
        s.sendto(pkt, (TV_BROADCAST, port))
    s.sendto(pkt, (TV_IP, 9))
    print(f"WoL sent to {TV_MAC}")


async def send_key(key):
    import websockets

    params = {"name": CLIENT_NAME}
    if TOKEN_FILE.exists():
        params["token"] = TOKEN_FILE.read_text().strip()
    url = f"wss://{TV_IP}:8002/api/v2/channels/samsung.remote.control?{urllib.parse.urlencode(params)}"
    ctx = ssl._create_unverified_context()
    print(f"Connecting to {TV_IP}:8002 (approve prompt on TV if shown)...", flush=True)
    async with websockets.connect(url, ssl=ctx, open_timeout=15) as ws:
        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=30))
        event = msg.get("event")
        print(f"TV response: {event}", flush=True)
        token = msg.get("data", {}).get("token")
        if token:
            TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
            TOKEN_FILE.write_text(token + "\n")
            print(f"Saved token to {TOKEN_FILE}", flush=True)
        if event != "ms.channel.connect":
            raise RuntimeError(f"Unexpected event: {msg}")
        payload = {
            "method": "ms.remote.control",
            "params": {"Cmd": "Click", "DataOfCmd": key, "Option": "false", "TypeOfRemote": "SendRemoteKey"},
        }
        await ws.send(json.dumps(payload))
        print(f"Sent {key}", flush=True)
        await asyncio.sleep(0.5)


def soap(tv_ip, path, service, action, body, timeout=8):
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        f'<s:Body><u:{action} xmlns:u="{service}">{body}</u:{action}></s:Body>'
        "</s:Envelope>"
    ).encode()
    req = urllib.request.Request(
        f"http://{tv_ip}:9197{path}",
        data=xml,
        headers={"Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": f'"{service}#{action}"'},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status


def dlna_play(tv_ip, media_url, title, mime, upnp_class="object.item.videoItem"):
    svc = "urn:schemas-upnp-org:service:AVTransport:1"
    features = (
        "DLNA.ORG_OP=01;DLNA.ORG_CI=0;DLNA.ORG_FLAGS=01700000000000000000000000000000"
        if upnp_class == "object.item.videoItem"
        else "*"
    )
    meta = html.escape(
        '<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
        '<item id="0" parentID="-1" restricted="1">'
        f"<dc:title>{html.escape(title)}</dc:title>"
        f"<upnp:class>{upnp_class}</upnp:class>"
        f'<res protocolInfo="http-get:*:{mime}:{features}">{html.escape(media_url)}</res>'
        "</item></DIDL-Lite>"
    )
    s1 = soap(
        tv_ip,
        "/upnp/control/AVTransport1",
        svc,
        "SetAVTransportURI",
        f"<InstanceID>0</InstanceID><CurrentURI>{html.escape(media_url)}</CurrentURI>"
        f"<CurrentURIMetaData>{meta}</CurrentURIMetaData>",
    )
    print(f"[DLNA] SetAVTransportURI: {s1}", flush=True)
    s2 = soap(tv_ip, "/upnp/control/AVTransport1", svc, "Play", "<InstanceID>0</InstanceID><Speed>1</Speed>")
    print(f"[DLNA] Play: {s2}", flush=True)


def dlna_stop(tv_ip):
    return soap(tv_ip, "/upnp/control/AVTransport1", "urn:schemas-upnp-org:service:AVTransport:1", "Stop", "<InstanceID>0</InstanceID>")


def dlna_pause(tv_ip):
    return soap(tv_ip, "/upnp/control/AVTransport1", "urn:schemas-upnp-org:service:AVTransport:1", "Pause", "<InstanceID>0</InstanceID>")


def dlna_resume(tv_ip):
    return soap(tv_ip, "/upnp/control/AVTransport1", "urn:schemas-upnp-org:service:AVTransport:1", "Play", "<InstanceID>0</InstanceID><Speed>1</Speed>")


def dlna_position(tv_ip):
    svc = "urn:schemas-upnp-org:service:AVTransport:1"
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        f'<s:Body><u:GetPositionInfo xmlns:u="{svc}"><InstanceID>0</InstanceID></u:GetPositionInfo></s:Body>'
        "</s:Envelope>"
    ).encode()
    req = urllib.request.Request(
        f"http://{tv_ip}:9197/upnp/control/AVTransport1",
        data=xml,
        headers={"Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": f'"{svc}#GetPositionInfo"'},
    )
    import re

    with urllib.request.urlopen(req, timeout=5) as r:
        txt = r.read().decode()
    rel = re.search(r"<RelTime>([^<]+)</RelTime>", txt)
    dur = re.search(r"<TrackDuration>([^<]+)</TrackDuration>", txt)
    return rel.group(1) if rel else None, dur.group(1) if dur else None


def _parse_hms(s):
    parts = [float(p) for p in s.strip().split(":")]
    while len(parts) < 3:
        parts.insert(0, 0.0)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def _fmt_hms(sec):
    sec = max(0, int(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def dlna_seek(tv_ip, target_sec):
    return soap(
        tv_ip,
        "/upnp/control/AVTransport1",
        "urn:schemas-upnp-org:service:AVTransport:1",
        "Seek",
        f"<InstanceID>0</InstanceID><Unit>REL_TIME</Unit><Target>{_fmt_hms(target_sec)}</Target>",
    )


def dlna_set_volume(tv_ip, volume):
    return soap(
        tv_ip,
        "/upnp/control/RenderingControl1",
        "urn:schemas-upnp-org:service:RenderingControl:1",
        "SetVolume",
        f"<InstanceID>0</InstanceID><Channel>Master</Channel><DesiredVolume>{int(volume)}</DesiredVolume>",
    )


def jellyfin_items(query=None):
    params = {
        "Recursive": "true",
        "IncludeItemTypes": "Movie,Episode",
        "Fields": "SeriesName,ParentIndexNumber,IndexNumber",
        "SortBy": "SeriesName,ParentIndexNumber,IndexNumber,SortName",
    }
    url = f"{JELLYFIN_URL}/Items?{urllib.parse.urlencode(params)}"
    headers = {"Authorization": f'MediaBrowser Token="{JELLYFIN_KEY}"'} if JELLYFIN_KEY else {}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=10) as r:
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
        return f"{item['series']} S{item.get('season') or 0:02d}E{item.get('episode') or 0:02d} - {item.get('title') or ''}".strip(" -")
    return item.get("title") or item["id"]


def cache_path(item_id):
    return CACHE_DIR / f"{item_id}.mkv"


def audio_and_subtitles(path):
    """Return the first audio track's language and the number of subtitle tracks."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type:stream_tags=language", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    streams = json.loads(out).get("streams", [])
    audio = [x for x in streams if x.get("codec_type") == "audio"]
    subs = [x for x in streams if x.get("codec_type") == "subtitle"]
    lang = (audio[0].get("tags", {}).get("language") or "").lower() if audio else ""
    return lang, len(subs)


def cache_item(item):
    """Copy a Jellyfin item into the cache.

    The Samsung TV shows the first embedded subtitle track over DLNA whatever its flags say,
    and forgets when it is turned off, so a copy with Italian audio loses its subtitle tracks.
    """
    final = cache_path(item["id"])
    title = format_title(item)
    with LOCK:
        if final.exists() or item["id"] in CACHING:
            return
        CACHING[item["id"]] = {"id": item["id"], "title": title, "since": dt.datetime.now().isoformat(timespec="seconds")}
    part = final.with_name(final.stem + ".part.mkv")
    stripped = final.with_name(final.stem + ".nosubs.mkv")
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        log(f"cache start {title}")
        upstream = f"{JELLYFIN_URL}/Videos/{item['id']}/stream.mkv?static=true"
        with urllib.request.urlopen(upstream, timeout=30) as r, open(part, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
        lang, subs = audio_and_subtitles(part)
        if subs and lang in ("ita", "it"):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(part), "-map", "0", "-map", "-0:s", "-c", "copy", str(stripped)], check=True)
            part.unlink()
            stripped.rename(final)
            log(f"cache done {title}: Italian audio, {subs} subtitle tracks removed")
        else:
            part.rename(final)
            log(f"cache done {title}: audio {lang or 'unknown'}, {subs} subtitle tracks kept")
    except Exception as exc:
        log(f"cache err {title}: {exc}")
        for leftover in (part, stripped):
            leftover.unlink(missing_ok=True)
    finally:
        with LOCK:
            CACHING.pop(item["id"], None)


def cache_in_background(item):
    threading.Thread(target=cache_item, args=(item,), daemon=True).start()


def next_episode(item):
    """Return the episode after this one in the same series, or None."""
    if item.get("type") != "Episode" or not item.get("series"):
        return None
    eps = [i for i in jellyfin_items(item["series"]) if i.get("type") == "Episode" and i.get("series") == item["series"]]
    eps.sort(key=lambda i: (i.get("season") or 0, i.get("episode") or 0))
    ids = [i["id"] for i in eps]
    if item["id"] not in ids:
        return None
    k = ids.index(item["id"])
    return eps[k + 1] if k + 1 < len(eps) else None


def ensure_tv_awake():
    if tv_online():
        return
    wol()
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
        return match[0] if match else {"id": item_id, "title": body.get("title") or item_id}
    if body.get("season") is not None:
        items = [i for i in items if i.get("season") == int(body["season"])]
    if body.get("episode") is not None:
        items = [i for i in items if i.get("episode") == int(body["episode"])]
    if not items:
        raise ValueError("no matching item found in Jellyfin")
    return items[0]


class RelayHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _serve_local(self, path, method):
        size = path.stat().st_size
        start, end, status = 0, size - 1, 200
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            s_part, _, e_part = rng[6:].partition("-")
            if s_part:
                start = int(s_part)
            if e_part:
                end = int(e_part)
            status = 206
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", "video/x-matroska")
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("transferMode.dlna.org", "Streaming")
        self.send_header("contentFeatures.dlna.org", "DLNA.ORG_OP=01;DLNA.ORG_CI=0;DLNA.ORG_FLAGS=01700000000000000000000000000000")
        self.end_headers()
        if method == "GET":
            with open(path, "rb") as f:
                f.seek(start)
                left = length
                while left > 0 and (chunk := f.read(min(65536, left))):
                    self.wfile.write(chunk)
                    left -= len(chunk)

    def _proxy(self, method):
        if not self.path.startswith("/video.mkv"):
            self.send_error(404)
            return
        with LOCK:
            upstream = STATE["upstream"]
            local = STATE["local"]
        if local and local.exists():
            log(f"relay-local {self.client_address[0]} {method} {local.name} {self.headers.get('Range', '')}")
            try:
                self._serve_local(local, method)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        if not upstream:
            self.send_error(404, "nothing queued")
            return
        headers = {"Range": self.headers["Range"]} if "Range" in self.headers else {}
        log(f"relay {self.client_address[0]} {method} {self.path} {headers}")
        try:
            with urllib.request.urlopen(urllib.request.Request(upstream, headers=headers, method=method), timeout=15) as up:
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
        return {} if length == 0 else json.loads(self.rfile.read(length).decode())

    def do_GET(self):
        if not self._allowed():
            return self._send_json(403, {"error": "forbidden"})
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/status":
            with LOCK:
                item, since = STATE["item"], STATE["since"]
            online = tv_online()
            pos = dur = None
            if online:
                try:
                    pos, dur = dlna_position(TV_IP)
                except Exception:
                    pass
            with LOCK:
                caching = list(CACHING.values())
            return self._send_json(200, {"tv_online": online, "playing": item, "since": since, "position": pos, "duration": dur, "caching": caching})
        if parsed.path == "/library":
            q = urllib.parse.parse_qs(parsed.query).get("q", [None])[0]
            try:
                return self._send_json(200, {"items": jellyfin_items(q)})
            except Exception as exc:
                return self._send_json(502, {"error": str(exc)})
        self._send_json(404, {"error": "not found"})

    def do_POST(self):
        if not self._allowed():
            return self._send_json(403, {"error": "forbidden"})
        try:
            body = self._read_json()
            if self.path == "/cache":
                item = pick_item(body)
                if cache_path(item["id"]).exists():
                    return self._send_json(200, {"cached": format_title(item), "id": item["id"]})
                cache_in_background(item)
                return self._send_json(202, {"caching": format_title(item), "id": item["id"], "minutes": 10})
            if self.path == "/play":
                item = pick_item(body)
                title = format_title(item)
                upstream = f"{JELLYFIN_URL}/Videos/{item['id']}/stream.mkv?static=true"
                local = cache_path(item["id"])
                # A live relay from the server stutters on the TV: copy first, play when ready,
                # unless the caller asks for the live stream with "live": true.
                if not local.exists() and not body.get("live"):
                    cache_in_background(item)
                    return self._send_json(202, {"caching": title, "id": item["id"], "minutes": 10,
                                                 "message": "copying to the cache; play again once /status no longer lists it under caching"})
                media_url = f"http://{LAN_IP}:{RELAY_PORT}/video.mkv"
                with LOCK:
                    STATE["item"] = {"id": item["id"], "title": title}
                    STATE["upstream"] = upstream
                    STATE["local"] = local if local.exists() else None
                    STATE["since"] = dt.datetime.now().isoformat(timespec="seconds")
                ensure_tv_awake()
                if body.get("volume") is not None:
                    dlna_set_volume(TV_IP, max(0, min(100, int(body["volume"]))))
                dlna_play(TV_IP, media_url, title, "video/x-matroska")
                nxt = None
                try:
                    nxt = next_episode(item)
                    if nxt:
                        cache_in_background(nxt)
                except Exception as exc:
                    log(f"prefetch err={exc}")
                self._send_json(200, {"playing": title, "id": item["id"], "cached": local.exists(),
                                      "prefetching": format_title(nxt) if nxt else None})
            elif self.path == "/pause":
                self._send_json(200, {"paused": True, "status": dlna_pause(TV_IP)})
            elif self.path == "/resume":
                self._send_json(200, {"resumed": True, "status": dlna_resume(TV_IP)})
            elif self.path == "/seek":
                if "to" in body:
                    target = _parse_hms(str(body["to"]))
                elif "delta" in body:
                    rel, _ = dlna_position(TV_IP)
                    target = (_parse_hms(rel) if rel else 0) + float(body["delta"])
                else:
                    raise ValueError("provide 'to' (HH:MM:SS) or 'delta' (seconds)")
                status = dlna_seek(TV_IP, target)
                self._send_json(200, {"target": _fmt_hms(target), "status": status})
            elif self.path == "/key":
                key = body.get("key")
                if not key:
                    raise ValueError("key is required (e.g. KEY_CAPTION, KEY_SUBTITLE)")
                asyncio.run(send_key(key))
                self._send_json(200, {"key": key})
            elif self.path == "/stop":
                dlna_stop(TV_IP)
                with LOCK:
                    STATE["item"] = STATE["upstream"] = STATE["local"] = STATE["since"] = None
                self._send_json(200, {"stopped": True})
            elif self.path == "/volume":
                if "volume" not in body:
                    raise ValueError("volume is required (0-100)")
                vol = max(0, min(100, int(body["volume"])))
                self._send_json(200, {"volume": vol, "status": dlna_set_volume(TV_IP, vol)})
            elif self.path == "/off":
                try:
                    dlna_stop(TV_IP)
                except Exception as exc:
                    log(f"stop before off err={exc}")
                with LOCK:
                    STATE["item"] = STATE["upstream"] = STATE["local"] = STATE["since"] = None
                asyncio.run(send_key("KEY_POWER"))
                self._send_json(200, {"off": True})
            else:
                self._send_json(404, {"error": "not found"})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception as exc:
            log(f"api err={exc}")
            self._send_json(502, {"error": str(exc)})


def serve():
    relay = ThreadingHTTPServer(("0.0.0.0", RELAY_PORT), RelayHandler)
    threading.Thread(target=relay.serve_forever, daemon=True).start()
    log(f"relay listening on :{RELAY_PORT}")
    api = ThreadingHTTPServer(("0.0.0.0", API_PORT), APIHandler)
    log(f"api listening on :{API_PORT}")
    api.serve_forever()


def _cli_post(path, payload):
    req = urllib.request.Request(
        f"http://127.0.0.1:{API_PORT}{path}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        print(r.read().decode())


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        sys.exit(__doc__)
    cmd, rest = args[0], args[1:]
    if cmd == "on":
        wol()
    elif cmd == "off":
        asyncio.run(send_key("KEY_POWER"))
    elif cmd == "stop":
        print("Stop:", dlna_stop(TV_IP))
    elif cmd == "pause":
        print("Pause:", dlna_pause(TV_IP))
    elif cmd == "resume":
        print("Resume:", dlna_resume(TV_IP))
    elif cmd == "seek":
        if not rest:
            sys.exit("Usage: tv seek <delta-seconds | HH:MM:SS>")
        val = rest[0]
        if ":" in val:
            t = _parse_hms(val)
        else:
            rel, _ = dlna_position(TV_IP)
            t = (_parse_hms(rel) if rel else 0) + float(val)
        print("Seek:", _fmt_hms(t), dlna_seek(TV_IP, t))
    elif cmd == "key":
        if not rest:
            sys.exit("Usage: tv key <KEY_NAME>")
        asyncio.run(send_key(rest[0]))
    elif cmd == "volume":
        if not rest:
            sys.exit("Usage: tv volume <0-100>")
        print("SetVolume:", dlna_set_volume(TV_IP, max(0, min(100, int(rest[0])))))
    elif cmd == "status":
        print("TV online:", tv_online())
    elif cmd == "library":
        for item in jellyfin_items(" ".join(rest) or None):
            print(f"{item['id']}  {format_title(item)}")
    elif cmd == "play":
        if not rest:
            sys.exit("Usage: tv play <query|id> [season episode]")
        payload = {"id": rest[0]} if len(rest[0]) == 32 and all(c in "0123456789abcdefABCDEF" for c in rest[0]) else {"query": rest[0]}
        if len(rest) >= 3:
            payload["season"], payload["episode"] = int(rest[1]), int(rest[2])
        _cli_post("/play", payload)
    elif cmd == "cache":
        if not rest:
            sys.exit("Usage: tv cache <query|id> [season episode]")
        payload = {"id": rest[0]} if len(rest[0]) == 32 and all(c in "0123456789abcdefABCDEF" for c in rest[0]) else {"query": rest[0]}
        if len(rest) >= 3:
            payload["season"], payload["episode"] = int(rest[1]), int(rest[2])
        _cli_post("/cache", payload)
    elif cmd == "serve":
        serve()
    else:
        sys.exit(f"Unknown command: {cmd}\n\n{__doc__}")


if __name__ == "__main__":
    main()
