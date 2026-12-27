#!/usr/bin/env python3
"""Dizionario, a demo: one page on :8083 that looks up an Italian word on
dict.numerosamente.it and shows its Treccani, Hoepli, and Garzanti definitions, its
etymology, and its neighbouring words, black on white. Funnel publishes it under the
homepage's address as /dizionario/, so its links are relative, and a request from the internet
needs the radio's key, given once as ?k= or carried by the homepage's rk cookie. The word must be a lemma, such as
rivaleggiare; the site's addresses drop accents, so ‘rivalità’ becomes rivalita."""
import html
import http.server
import re
import secrets
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import weblog  # noqa: E402

PORT = 8083
SITE = "https://dict.numerosamente.it"
AGENT = "Mozilla/5.0 (Linux; Android 11) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Mobile Safari/537.36"
CACHE = Path("~/.cache/dizionario").expanduser()
LOG = Path("~/.local/share/dizionario/requests.log").expanduser()
KEY = Path("~/.local/share/radio/key").expanduser()
# The source site's icons, an open book on green, fetched once and kept in the cache
ICONS = {
    "/icon/32.png": "imgs/favicon/favicon-32x32.png",
    "/icon/180.png": "imgs/favicon/apple-icon-180x180.png",
    "/icon/192.png": "imgs/favicon/android-icon-192x192.png",
}
KEEP = {"i", "em", "b", "strong", "br", "sup"}


def slug(word):
    """The site's address for a word: lowercase, accents dropped, letters only."""
    word = unicodedata.normalize("NFKD", word.strip().lower())
    return re.sub(r"[^a-z]", "", word.encode("ascii", "ignore").decode())


def fetch(name):
    """The site's page for a lemma, kept in the cache for good; None when the site has no such lemma."""
    cached = CACHE / f"{name}.html"
    if cached.exists():
        return cached.read_text()
    request = urllib.request.Request(f"{SITE}/definizione/{name}", headers={"User-Agent": AGENT})
    try:
        page = urllib.request.urlopen(request, timeout=15).read().decode()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    CACHE.mkdir(parents=True, exist_ok=True)
    cached.write_text(page)
    return page


def icon(path):
    """One of the site's icons, from the cache once fetched."""
    cached = CACHE / "icons" / Path(path).name
    if not cached.exists():
        request = urllib.request.Request(f"{SITE}/{path}", headers={"User-Agent": AGENT})
        data = urllib.request.urlopen(request, timeout=15).read()
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(data)
    return cached.read_bytes()


def clean(fragment):
    """A definition's HTML with only italics, bold, superscripts, and line breaks."""
    fragment = re.sub(r"<(script|style)\b.*?</\1>", "", fragment, flags=re.S)
    # The heading already names the lemma, and Garzanti's ‘a’ only repeats ‘aus.’
    fragment = re.sub(r'^\s*<span class="lem">.*?</span>', "", fragment, flags=re.S)
    fragment = re.sub(r'<a href="#" class="wtype"[^>]*>.*?</a>', "", fragment)

    def tag(m):
        name = m.group(2).lower()
        if name == "div":
            return "<br>" if not m.group(1) else ""
        return f"<{m.group(1)}{name}>" if name in KEEP else ""

    fragment = re.sub(r"<(/?)([a-zA-Z0-9]+)[^>]*>", tag, fragment)
    fragment = re.sub(r"\s+", " ", fragment)
    fragment = re.sub(r"<br>(\s*<br>)+", "<br>", fragment)
    fragment = re.sub(r"(\s*<br>\s*)+$", "", fragment.strip())
    return re.sub(r"^(\s*<br>\s*)+", "", fragment)


def parse(page):
    """The lemma, its definitions as (dictionary, html, source link), its etymology, and its neighbours."""
    m = re.search(r"<h1>Il lemma <em>(.*?)</em></h1>", page)
    lemma = html.unescape(m.group(1)) if m else ""
    defs = []
    for m in re.finditer(r'<h4>Definizione di <em>(.*?)</em></h4>\s*<p>(.*?)<br\s*/?>\s*<br\s*/?>\s*'
                         r'<a href="([^"]+)"', page, flags=re.S):
        defs.append((html.unescape(m.group(1)), clean(m.group(2)), m.group(3)))
    m = re.search(r"<h2>Etimologia</h2>.*?<p>(.*?)</p>", page, flags=re.S)
    etym = clean(m.group(1)) if m else ""
    near = re.findall(r'<a class="primary-btn" href="/definizione/([a-z]+)"><span>(.*?)</span></a>', page)
    return lemma, defs, etym, [(s, html.unescape(t)) for s, t in near]


STYLE = """
:root{color-scheme:light;--bg:#fff;--fg:#000}
:root.dark{color-scheme:dark;--bg:#111;--fg:#ddd}
*{box-sizing:border-box}
body{margin:0 auto;max-width:720px;background:var(--bg);color:var(--fg);font:18px/1.45 "Iowan Old Style",Charter,"Noto Serif",Palatino,serif;font-variant-ligatures:common-ligatures;padding:20px 16px}
form{display:flex;gap:8px;margin:0 0 20px}
input{flex:1;min-width:0;font:inherit;padding:8px 10px;border:2px solid var(--fg);border-radius:8px;color:var(--fg);background:var(--bg)}
button{font:inherit;padding:8px 14px;border:2px solid var(--fg);border-radius:8px;background:var(--fg);color:var(--bg)}
button.theme{display:block;margin:32px auto 0;background:none;border:0;padding:4px;font:16px/20px system-ui;color:#888}
h1{font-size:30px;margin:0 0 16px}
h2{font:600 14px -apple-system,system-ui,sans-serif;text-transform:uppercase;letter-spacing:.06em;margin:22px 0 6px}
h2 a{color:var(--fg);font-weight:400;text-transform:none;letter-spacing:0;margin-left:8px}
p{margin:0}
.near{font-family:-apple-system,system-ui,sans-serif;font-size:15px;line-height:2}
.near a{color:var(--fg);text-decoration:none;border:1px solid var(--fg);border-radius:6px;padding:2px 8px;margin:0 4px 0 0;white-space:nowrap}
.miss{font-style:italic}
body.empty{min-height:100vh;min-height:100dvh;display:flex;flex-direction:column}
body.empty .search{margin:auto 0;width:100%}
body.empty button.theme{margin-top:0}
"""

# The theme switch: light by default, the choice kept in the browser. The first script runs
# before the page draws, so a dark page never flashes white.
THEME = "<script>if(localStorage.theme=='dark')document.documentElement.classList.add('dark')</script>"
SWITCH = ("<button type=button class=theme aria-label=Tema onclick=\"localStorage.theme="
          "document.documentElement.classList.toggle('dark')?'dark':'light'\">◐</button>")


def render(query):
    """The page: a search box and, for a query, the word's entry or a line saying it is missing."""
    q = html.escape(query)
    body = ""
    if query:
        name = slug(query)
        page = fetch(name) if name else None
        if page is None:
            body = f'<p class=miss>‘{q}’ non è un lemma del dizionario. Prova la forma base, come ‘rivaleggiare’ per ‘rivaleggiava’.</p>'
        else:
            lemma, defs, etym, near = parse(page)
            parts = [f"<h1>{html.escape(lemma)}</h1>"]
            for source, text, link in defs:
                parts.append(f'<h2>{html.escape(source)}<a href="{html.escape(link)}">↗</a></h2><p>{text}</p>')
            if etym:
                parts.append(f"<h2>Etimologia</h2><p>{etym}</p>")
            if near:
                links = "".join(f'<a href="?q={s}">{html.escape(t)}</a> ' for s, t in near)
                parts.append(f"<h2>Termini vicini</h2><p class=near>{links}</p>")
            body = "".join(parts)
    title = f"{q} · Dizionario" if query else "Dizionario"
    return (f"<!doctype html><html lang=it><head><meta charset=utf-8>"
            f'<meta name=viewport content="width=device-width, initial-scale=1">'
            f"<title>{title}</title>"
            f'<link rel=icon href="icon/32.png" type="image/png" sizes=32x32>'
            f'<link rel=icon href="icon/192.png" type="image/png" sizes=192x192>'
            f'<link rel=apple-touch-icon href="icon/180.png">'
            f"{THEME}<style>{STYLE}</style></head><body{'' if query else ' class=empty'}>"
            f"<div class=search>{'' if query else '<h1>Dizionario</h1>'}"
            f'<form action="./"><input name=q value="{q}" aria-label="parola" autocapitalize=off '
            f'autocorrect=off autofocus><button>Cerca</button></form></div>{body}{SWITCH}</body></html>')


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path in ICONS:
            # Open without the key, as Cucina's icons are, so a browser can show them anywhere
            try:
                data = icon(ICONS[url.path])
            except Exception:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=604800")
            self.end_headers()
            self.wfile.write(data)
            return
        if url.path != "/":
            self.send_error(404)
            return
        params = urllib.parse.parse_qs(url.query)
        if self.locked(params.get("k", [""])[0]):
            return
        query = params.get("q", [""])[0]
        try:
            body = render(query).encode()
        except Exception as e:
            self.send_error(502, f"dict.numerosamente.it: {e}")
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def locked(self, given):
        """Tailnet requests pass. A request through Funnel needs the radio's key, as ?k= once,
        which comes back as the rk cookie that the homepage on the same host also sets."""
        if not (self.headers.get("Tailscale-Funnel-Request") or self.headers.get("X-Forwarded-For")):
            return False
        try:
            k = KEY.read_text().strip()
        except OSError:
            k = ""
        if k and secrets.compare_digest(given.encode(), k.encode()):
            # Relative, because Funnel strips the /dizionario/ mount before the request arrives
            self.send_response(302)
            self.send_header("Location", "./")
            self.send_header("Set-Cookie", f"rk={k}; Path=/; Max-Age=31536000; Secure; HttpOnly; SameSite=Lax")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        cookies = dict(c.strip().split("=", 1) for c in self.headers.get("Cookie", "").split(";") if "=" in c)
        if k and secrets.compare_digest(cookies.get("rk", "").encode(), k.encode()):
            return False
        self.send_error(404)
        return True

    def log_request(self, code="-", size="-"):
        weblog.write(LOG, self, code, r"/icon/|/favicon\.ico")

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("", PORT), Handler).serve_forever()
