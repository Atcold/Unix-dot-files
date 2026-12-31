#!/usr/bin/env python3
"""Relay the live Rai FVG HLS audio stream as HTTP MP3 for a Samsung Tizen TV DLNA player."""

import html
import os
import pathlib
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RELINKER = "https://mediapolis.rai.it/relinker/relinkerServlet.htm?cont=1330078&output=7"


def load_config():
    cfg = {}
    path = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config")) / "gazzettino" / "config"
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
    return cfg


_CFG = load_config()
TV_IP = os.environ.get("GAZZETTINO_TV_IP", _CFG.get("GAZZETTINO_TV_IP", "192.0.2.20"))
LAN_IP = os.environ.get("GAZZETTINO_LAN_IP", _CFG.get("GAZZETTINO_LAN_IP", "192.0.2.1"))
PORT = int(os.environ.get("GAZZETTINO_RELAY_PORT", _CFG.get("GAZZETTINO_RELAY_PORT", "8765")))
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
    svc = "urn:schemas-upnp-org:service:AVTransport:1"

    def soap(action, body):
        xml = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
            f'<s:Body><u:{action} xmlns:u="{svc}">{body}</u:{action}></s:Body>'
            "</s:Envelope>"
        ).encode()
        req = urllib.request.Request(
            TV_CTRL,
            data=xml,
            headers={
                "Content-Type": 'text/xml; charset="utf-8"',
                "SOAPAction": f'"{svc}#{action}"',
            },
        )
        with urllib.request.urlopen(req, timeout=8) as r:
            print(f"[DLNA] {action}: {r.status}", flush=True)

    meta = html.escape(
        '<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
        '<item id="0" parentID="-1" restricted="1">'
        "<dc:title>Rai FVG GR Regionale</dc:title>"
        "<upnp:class>object.item.audioItem.audioBroadcast</upnp:class>"
        f'<res protocolInfo="http-get:*:audio/mpeg:*">{html.escape(media_url)}</res>'
        "</item></DIDL-Lite>"
    )
    soap(
        "SetAVTransportURI",
        f"<InstanceID>0</InstanceID><CurrentURI>{html.escape(media_url)}</CurrentURI>"
        f"<CurrentURIMetaData>{meta}</CurrentURIMetaData>",
    )
    soap("Play", "<InstanceID>0</InstanceID><Speed>1</Speed>")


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
