#!/usr/bin/env python3
"""Relay the live Rai FVG HLS audio stream as HTTP MP3 for a Samsung Tizen TV DLNA player."""

import html
import os
import pathlib
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tv"))
from tv import dlna_play as _dlna_play

RELINKER = "https://mediapolis.rai.it/relinker/relinkerServlet.htm?cont=1330078&output=7"


def load_config():
    cfg = {}
    path = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config")) / "radiosveglia" / "config"
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
    return cfg


_CFG = load_config()
TV_IP = os.environ.get("RADIOSVEGLIA_TV_IP", _CFG.get("RADIOSVEGLIA_TV_IP", "192.0.2.20"))
LAN_IP = os.environ.get("RADIOSVEGLIA_LAN_IP", _CFG.get("RADIOSVEGLIA_LAN_IP", "192.0.2.1"))
PORT = int(os.environ.get("RADIOSVEGLIA_RELAY_PORT", _CFG.get("RADIOSVEGLIA_RELAY_PORT", "8765")))
TV_CTRL = f"http://{TV_IP}:9197/upnp/control/AVTransport1"
STREAM_URL = f"http://{LAN_IP}:{PORT}/gazzettino.mp3"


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


def dlna_play(media_url):
    _dlna_play(TV_IP, media_url, "Rai FVG GR Regionale", "audio/mpeg", "object.item.audioItem.audioBroadcast")


class Handler(BaseHTTPRequestHandler):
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
        print(f"[HTTP] {self.client_address[0]} requested stream -> {hls}", flush=True)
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
            print("[HTTP] TV disconnected", flush=True)
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"[Relay] Serving {STREAM_URL} (Ctrl+C to stop)", flush=True)
    threading.Thread(target=lambda: (time.sleep(0.5), dlna_play(STREAM_URL)), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[Relay] Stopped.", flush=True)
