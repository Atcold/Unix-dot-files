#!/usr/bin/env python3
"""AlfDROID's homepage on :8000, and on the internet at droid-serve's plain address, behind
the radio's key: a card per service, each with its tailnet link and, where Funnel
publishes it, its public link. The tailnet links use the name the page was opened with;
the public address comes from droid-serve's Tailscale, so it stays out of the repo."""
import html
import http.server
import json
import secrets
import subprocess
import sys
from pathlib import Path

import status

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Scripts"))
import weblog  # noqa: E402

PORT = 8000
PAGE = Path(__file__).with_name("index.html")
TS = Path("~/.local/share/tailscale/tailscaled.sock").expanduser()
TSBIN = Path("~/.local/bin/tailscale").expanduser()
KEY = Path("~/.local/share/radio/key").expanduser()
LOG = Path("~/.local/share/home/requests.log").expanduser()
APP_ICON = Path("~/.local/share/home/app-icon.png").expanduser()

# The tab icon: the Android robot's head in pink, drawn in the radio icon's line style; a
# light browser theme gets a darker pink, which shows on its grey tabs. The robot is
# modified from work created and shared by Google, under CC BY 3.0.
ICON = b"""<svg width="40" height="40" viewBox="0 0 48 48" fill="none" stroke="currentColor"
stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
<style>svg{color:#fccde5}@media (prefers-color-scheme: light){svg{color:#e7298a}}</style>
<path d="M6 35a18 18 0 0 1 36 0Z"/>
<line x1="12.8" y1="21" x2="6.9" y2="12.5"/><line x1="35.2" y1="21" x2="41.1" y2="12.5"/>
<circle cx="16.4" cy="27" r="2.2" fill="currentColor" stroke="none"/>
<circle cx="31.6" cy="27" r="2.2" fill="currentColor" stroke="none"/>
</svg>"""


def public_name():
    """droid-serve's full name, such as droid-serve.<tailnet>.ts.net, or None while it is down."""
    try:
        out = subprocess.run([str(TSBIN), f"--socket={TS}", "status", "--json"],
                             capture_output=True, text=True, timeout=5).stdout
        return json.loads(out)["Self"]["DNSName"].rstrip(".") or None
    except Exception:
        return None


def key():
    """The radio's key, which also opens this page from the internet."""
    try:
        return KEY.read_text().strip()
    except OSError:
        return ""


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path in ("/favicon.ico", "/apple-touch-icon.png"):
            # The home-screen icon is a PNG drawn from ICON on the Mac (see the README)
            body, ctype = ICON, "image/svg+xml"
            if path == "/apple-touch-icon.png":
                try:
                    body, ctype = APP_ICON.read_bytes(), "image/png"
                except OSError:
                    self.send_error(404)
                    return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path not in ("/", "/status"):
            self.send_error(404)
            return
        # Tailnet requests pass. A request through Funnel needs the key: given once as ?k=,
        # it comes back as the rk cookie, which the radio on the same host accepts too.
        public = bool(self.headers.get("Tailscale-Funnel-Request") or self.headers.get("X-Forwarded-For"))
        if public:
            k = key()
            given = dict(q.split("=", 1) for q in query.split("&") if "=" in q).get("k", "")
            cookies = dict(c.strip().split("=", 1) for c in self.headers.get("Cookie", "").split(";") if "=" in c)
            if k and secrets.compare_digest(given.encode(), k.encode()):
                self.send_response(302)
                self.send_header("Location", "/")
                self.send_header("Set-Cookie", f"rk={k}; Path=/; Max-Age=31536000; Secure; HttpOnly; SameSite=Lax")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if not (k and secrets.compare_digest(cookies.get("rk", "").encode(), k.encode())):
                self.send_error(404)
                return
        # Through Funnel the page's own host is the public one; the tailnet links name the droid
        host = "alfdroid" if public else html.escape(self.headers.get("Host", "alfdroid").rsplit(":", 1)[0])
        name = public_name()
        if path == "/status":
            # Built on each visit, for the tailnet only: it shows the droid's inner addresses
            if public:
                self.send_error(404)
                return
            self.reply(status.page(name).encode())
            return
        k = key()

        def public_link(port, path=""):
            """A Funnel link with the key, because a home-screen shortcut keeps its own cookies;
            the page is only served on the tailnet or to the key's holders. The address may
            break only after a dot or before the port, never inside a word."""
            if not name:
                # droid-serve is down or not logged in: say so where the link would be
                return '<span class=down>public<small>down: droid-serve is not logged in</small></span>'
            where = f":{port}/" if port else f"/{path}/"
            link = f"https://{name}{where}" + (f"?k={k}" if k else "")
            shown = name.replace(".", ".<wbr>") + f"<wbr>{where.rstrip('/')}"
            return f'<a href="{html.escape(link)}">public<small>{shown}</small></a>'

        system = ("" if public else '<div class=card style="--c:#bebada"><h2>System</h2>'
                  '<p>Services, battery, and network</p><div class=links><a href="/status">'
                  'status<small>built when opened</small></a></div></div>')
        self.reply(PAGE.read_text().replace("%%HOST%%", host)
                   .replace("%%RADIO_PUBLIC%%", public_link(8443))
                   .replace("%%CUCINA_PUBLIC%%", public_link(10000))
                   .replace("%%DIZIONARIO_PUBLIC%%", public_link(None, "dizionario"))
                   .replace("%%SYSTEM%%", system).encode())

    def reply(self, body):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_request(self, code="-", size="-"):
        weblog.write(LOG, self, code, r"/favicon\.ico|/apple-touch-icon")

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("", PORT), Handler).serve_forever()
