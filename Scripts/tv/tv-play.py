#!/usr/bin/env python3
"""Relay a Jellyfin static video stream over the LAN and play it on a Samsung Tizen TV via DLNA."""

import os
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from dlna import dlna_play, load_config

_CFG = load_config()
TV_IP = os.environ.get("TV_IP", _CFG.get("TV_IP", _CFG.get("GAZZETTINO_TV_IP", "192.0.2.20")))
LAN_IP = os.environ.get("TV_LAN_IP", _CFG.get("TV_LAN_IP", _CFG.get("GAZZETTINO_LAN_IP", "192.0.2.1")))
PORT = int(os.environ.get("TV_RELAY_PORT", _CFG.get("TV_RELAY_PORT", "8096")))
JELLYFIN = os.environ.get("TV_JELLYFIN_URL", _CFG.get("TV_JELLYFIN_URL", "http://198.51.100.10:8096")).rstrip("/")


def make_handler(upstream):
    class Handler(BaseHTTPRequestHandler):
        def proxy(self, method):
            if not self.path.startswith("/video.mkv"):
                self.send_error(404)
                return
            headers = {}
            if "Range" in self.headers:
                headers["Range"] = self.headers["Range"]
            print(f"[HTTP] {self.client_address[0]} {method} {self.path} {headers}", flush=True)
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
                        while True:
                            chunk = up.read(65536)
                            if not chunk:
                                break
                            self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as e:
                print(f"[ERR] {e}", flush=True)

        def do_HEAD(self):
            self.proxy("HEAD")

        def do_GET(self):
            self.proxy("GET")

        def log_message(self, *args):
            pass

    return Handler


def main():
    if len(sys.argv) < 2:
        sys.exit(f"Usage: {sys.argv[0]} <jellyfin-item-id> [title]")
    item_id = sys.argv[1]
    title = sys.argv[2] if len(sys.argv) > 2 else item_id
    upstream = f"{JELLYFIN}/Videos/{item_id}/stream.mkv?static=true"
    media_url = f"http://{LAN_IP}:{PORT}/video.mkv"
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), make_handler(upstream))
    print(f"[READY] {media_url} -> {upstream}", flush=True)
    threading.Timer(0.5, dlna_play, args=(TV_IP, media_url, title, "video/x-matroska")).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n[STOP]", flush=True)


if __name__ == "__main__":
    main()
