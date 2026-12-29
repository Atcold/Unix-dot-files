#!/usr/bin/env python3
"""Dizionario, a demo: one page on :8083 that looks up an Italian word on
dict.numerosamente.it and shows its Treccani, Hoepli, and Garzanti definitions, its
etymology, and its neighbouring words, black on white. Funnel publishes it under the
homepage's address as /dizionario/, so its links are relative, and a request from the internet
needs the radio's key, given once as ?k= or carried by the homepage's rk cookie. The word must be a lemma, such as
rivaleggiare; the site's addresses drop accents, so ‘rivalità’ becomes rivalita."""
import difflib
import html
import http.server
import json
import re
import os
import secrets
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Libs"))
import weblog  # noqa: E402

PORT = 8083
SITE = "https://dict.numerosamente.it"
AGENT = "Mozilla/5.0 (Linux; Android 11) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Mobile Safari/537.36"
CACHE = Path("~/.cache/dizionario").expanduser()
LOG = Path("~/.local/share/dizionario/requests.log").expanduser()
HISTORY = Path("~/.local/share/dizionario/history.json").expanduser()
LOCK = threading.Lock()
INDEX_FILE = CACHE / "index.json"
INDEX = []          # (key, slug, lemma): key is the lemma without accents, for matching
KEY = Path("~/.local/share/radio/key").expanduser()
# The source site's icons, an open book on green, fetched once and kept in the cache
ICONS = {
    "/icon/32.png": "imgs/favicon/favicon-32x32.png",
    "/icon/180.png": "imgs/favicon/apple-icon-180x180.png",
    "/icon/192.png": "imgs/favicon/android-icon-192x192.png",
}
KEEP = {"i", "em", "b", "strong", "br", "sup"}


# The copy and Treccani mark the voiced s and z with a dot, as ṡ and ż; the page shows
# Garzanti's ʃ and ʒ instead, which are the marks used here
GARZANTI_MARKS = str.maketrans({"ṡ": "ʃ", "Ṡ": "ʃ", "ż": "ʒ", "Ż": "ʒ"})


def marks(text):
    """Text with the voiced s and z in Garzanti's letters, including a dot written as a
    separate combining character."""
    text = re.sub(r"([sSzZ])\u0307", lambda m: {"s": "ṡ", "S": "Ṡ", "z": "ż", "Z": "Ż"}[m.group(1)], text)
    return text.translate(GARZANTI_MARKS)


def slug(word):
    """The site's address for a word: lowercase, accents dropped, letters only. Garzanti's ʃ
    and ʒ count as s and z, so a tapped word finds its entry."""
    word = unicodedata.normalize("NFKD", word.strip().lower().replace("ʃ", "s").replace("ʒ", "z"))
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


def crawl(progress=lambda letter, page, pages: None):
    """Every lemma on the site, from its letter pages: 200 to a page, one page a second.
    progress is told each page read, as the letter, the page, and the letter's pages."""
    words, seen = [], set()
    for letter in "abcdefghijklmnopqrstuvwxyz":
        page, pages = 1, 1
        while page <= pages:
            address = f"{SITE}/lettera/{letter}" + (f"/{page}" if page > 1 else "")
            request = urllib.request.Request(address, headers={"User-Agent": AGENT})
            try:
                text = urllib.request.urlopen(request, timeout=30).read().decode()
            except urllib.error.HTTPError:
                break
            m = re.search(r"di <b>([\d.]+)</b> elementi", text)
            pages = -(-int(m.group(1).replace(".", "")) // 200) if m else 1
            for lemma, name in re.findall(r'<tr data-key="\d+"><td>(.*?)</td>.*?href="/definizione/([a-z0-9-]+)"', text):
                if name not in seen:
                    seen.add(name)
                    words.append((name, html.unescape(re.sub(r"<[^>]+>", "", lemma)).strip()))
            progress(letter, page, pages)
            page += 1
            time.sleep(1)
    return words


def build_index():
    """Crawl the site and write the lemma list: `dizionario.py index`, a process of its own, so
    restarting the server leaves a crawl running. A file marks a crawl under way, holding its
    process id and the page it has reached, such as `7072 m 5/21`."""
    marker = CACHE / "index.crawling"
    CACHE.mkdir(parents=True, exist_ok=True)
    marker.write_text(str(os.getpid()))
    try:
        words = crawl(lambda letter, page, pages: marker.write_text(f"{os.getpid()} {letter} {page}/{pages}"))
        if words:
            INDEX_FILE.write_text(json.dumps(words, ensure_ascii=False))
    finally:
        marker.unlink(missing_ok=True)


def crawling():
    """Whether a crawl is under way, from its marker and its process."""
    try:
        os.kill(int((CACHE / "index.crawling").read_text().split()[0]), 0)
        return True
    except (OSError, ValueError):
        return False


def start_crawl():
    """Start a crawl when the lemma list is missing, unless one is running. The site's entries
    do not change, so a list once built stays; deleting index.json builds it again."""
    if not INDEX_FILE.exists() and not crawling():
        subprocess.Popen([sys.executable, __file__, "index"], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


LOADED = [0.0]


def index():
    """The lemma list, read again whenever the crawl has written a new one."""
    global INDEX
    try:
        mtime = INDEX_FILE.stat().st_mtime
    except OSError:
        return INDEX
    if mtime != LOADED[0]:
        with LOCK:
            words = json.loads(INDEX_FILE.read_text())
            # A homograph carries its number on the site (glicine2); the list shows the word alone
            words = [(name, re.sub(r"\d+$", "", lemma)) for name, lemma in words]
            INDEX = [(slug(lemma), name, lemma) for name, lemma in words]
            LOADED[0] = mtime
    return INDEX


def words():
    """The lemma list, with the words found only on Hoepli's own site after it."""
    known = index()
    extra = sorted(f.stem for f in (CACHE / "hoepli").glob("*.html"))
    have = {w[1] for w in known}
    return known + [(name, name, name) for name in extra if name not in have]


def suggest(query, n=8):
    """Lemmas starting with what is typed, shortest first, then lemmas containing it."""
    key = slug(query)
    if not key:
        return []
    words_ = words()
    starts = sorted((w for w in words_ if w[0].startswith(key)), key=lambda w: (len(w[0]), w[0]))
    found = starts[:n]
    if len(found) < n:
        found += [w for w in words_ if key in w[0] and not w[0].startswith(key)][:n - len(found)]
    return [(name, lemma) for _, name, lemma in found]


def closest(query, n=8):
    """For a word the site lacks, the lemmas nearest in spelling among those with its first letter
    and about its length, so a plural or a conjugated verb finds its lemma (salamelecchi,
    salamelecco) and so does a swap near the start (pumbleo, plumbeo)."""
    key = slug(query)
    words_ = words()
    pool = [w for w in words_ if w[0][:1] == key[:1] and abs(len(w[0]) - len(key)) <= 2] or words_
    scored = sorted(((difflib.SequenceMatcher(None, key, w[0]).ratio(), w) for w in pool), key=lambda x: -x[0])
    return [(name, lemma) for score, (_, name, lemma) in scored[:n] if score >= 0.6]


HOEPLI = "https://dizionari.repubblica.it/Italiano"


def fetch_hoepli(name):
    """Hoepli's own page for a word, kept in the cache for good; None when Hoepli lacks it.
    Hoepli's site holds words the copy at dict.numerosamente.it lacks, such as glucosio."""
    cached = CACHE / "hoepli" / f"{name}.html"
    if cached.exists():
        return cached.read_text()
    request = urllib.request.Request(f"{HOEPLI}/{name[0].upper()}/{name}.html", headers={"User-Agent": AGENT})
    try:
        page = urllib.request.urlopen(request, timeout=15).read().decode()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(page)
    return page


def parse_hoepli(page, name):
    """From Hoepli's own page, the same parts parse gives: the lemma, the definition as the one
    dictionary, no etymology, and Hoepli's list of the words around it."""
    m = re.search(r'<span class="lemma">(.*?)</span>', page)
    lemma = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))) if m else name
    m = re.search(r'<div class="descrizione" id="voce">(.*?)<div class="copy">', page, flags=re.S)
    text = clean(re.sub(r'^\s*<span class="lemma">.*?</span>', "", m.group(1), flags=re.S)) if m else ""
    m = re.search(r'<ul id="lettera">(.*?)</ul>', page, flags=re.S)
    near = re.findall(r'<li><a href="([a-z0-9-]+)\.html">(?:<[a-z]+>)?(.*?)(?:</[a-z]+>)?</a></li>', m.group(1)) if m else []
    link = f"{HOEPLI}/{name[0].upper()}/{name}.html"
    defs = [("Hoepli", text, link)] if text else []
    return lemma, defs, "", [(s, html.unescape(t)) for s, t in near]


TRECCANI = "https://www.treccani.it"


def treccani_data(address):
    """The data a Treccani page carries for its browser script, as a dict."""
    request = urllib.request.Request(address, headers={"User-Agent": AGENT})
    page = urllib.request.urlopen(request, timeout=15).read().decode()
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, flags=re.S)
    return json.loads(m.group(1))["props"]["pageProps"]["data"] if m else {}


def fetch_treccani(name):
    """Treccani's vocabolario search for a word, as on its site: a list of results, each with
    its title, its work when that is not the Vocabolario, and the opening of its entry. Kept in
    the cache for good, an empty list included."""
    cached = CACHE / "treccani" / f"{name}.json"
    if cached.exists():
        return json.loads(cached.read_text())
    results = []
    for m in treccani_data(f"{TRECCANI}/vocabolario/ricerca/{name}/").get("matches", []):
        if m.get("section") != "vocabolario" or not m.get("url", "").startswith("/vocabolario/"):
            continue
        results.append({"title": m.get("title", ""), "abstract": m.get("abstract", ""),
                        "work": m.get("description", "") if m.get("opera") else "",
                        "word": m["url"].rsplit("/", 1)[-1].split("_(")[0].split("-")[-1]})
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps(results, ensure_ascii=False))
    return results


def treccani_results(results):
    """The search results as the Treccani tab shows them: each title opens that word here,
    followed by the opening of its entry, without the plain title the abstract starts with."""
    parts = []
    for r in results:
        title = html.unescape(re.sub(r"<[^>]+>", "", r["title"]))
        # Treccani's abstract repeats the title without accents before the entry itself,
        # as ‘glicosio ġlicòṡio …’: drop that repeat, matching it word by word
        abstract, words = r["abstract"], [slug(w) for w in re.findall(r"[^\s,]+", title)]
        for w in words:
            m = re.match(r"\s*,?\s*(?:<b>)?([^<\s,]+)(?:</b>)?", abstract)
            if not m or slug(m.group(1)) != w:
                break
            abstract = abstract[m.end():]
        work = f' <span class=work>{html.escape(r["work"])}</span>' if r["work"] else ""
        parts.append(f'<p class=res><a href="./?q={r["word"]}">{html.escape(title)}</a>{work}<br>{clean(abstract)}</p>')
    return "".join(parts)


GARZANTI = "https://www.garzantilinguistica.it"
GARZANTI_API = "https://be.garzantilinguistica.it/api/v1/dictionaries/search"


def garzanti_api(path):
    """One answer of the API Garzanti's own pages call from the browser, as its data."""
    request = urllib.request.Request(f"{GARZANTI_API}/{path}",
                                     headers={"User-Agent": AGENT, "Origin": GARZANTI})
    return json.loads(urllib.request.urlopen(request, timeout=15).read().decode()).get("data") or []


def fetch_garzanti(name):
    """Garzanti's Italian entries for a word, each with its own HTML and its page on Garzanti's
    site. Its search also lists the bilingual dictionaries, which stay out. Kept in the cache for
    good, an empty list included."""
    cached = CACHE / "garzanti" / f"{name}.json"
    if cached.exists():
        return json.loads(cached.read_text())
    entries = []
    for m in garzanti_api(f"rewrite/{urllib.parse.quote(name)}"):
        if m.get("Path") != "it" or slug(m.get("Text", "")) != name:
            continue
        lemma = garzanti_api(f'{m["Dictionary"]}/lemma/{m["LemmaId"]}')
        if lemma and lemma.get("html"):
            entries.append({"html": lemma["html"],
                            "link": f'{GARZANTI}/it/{urllib.parse.quote(m["Text"])}/{m["LemmaId"]}'})
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps(entries, ensure_ascii=False))
    return entries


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
    fragment = re.sub(r"<(script|style)\b.*?</\1>|<!--.*?-->", "", fragment, flags=re.S)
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
    # Hoepli separates senses with two pipes; ‖ is the one tight double bar it means
    fragment = fragment.replace("||", "‖")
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
:root{color-scheme:light;--bg:#fff;--fg:#000;--line:#bbb;--x:#bfbfbf;--red:#e31a1c}
:root.dark{color-scheme:dark;--bg:#111;--fg:#ddd;--line:#555;--x:#404040;--red:#fb8072}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0 auto;max-width:720px;background:var(--bg);color:var(--fg);font:18px/1.45 "Iowan Old Style",Charter,"Noto Serif",Palatino,serif;font-variant-ligatures:common-ligatures;padding:32px 16px 20px}
form{display:flex;gap:8px;margin:0 0 20px}
input{flex:1;min-width:0;font:inherit;padding:8px 10px;border:2px solid var(--fg);border-radius:8px;color:var(--fg);background:var(--bg)}
button{font:inherit;padding:8px 14px;border:2px solid var(--fg);border-radius:8px;background:var(--fg);color:var(--bg)}
.foot{display:flex;justify-content:center;align-items:center;gap:20px;margin:32px 0 0;font:15px/20px -apple-system,system-ui,sans-serif}
.foot a{color:#888;text-decoration:none;font:16px/20px system-ui;padding:4px}
button.theme{background:none;border:0;padding:4px;font:16px/20px system-ui;color:#888}
h1{font-size:30px;margin:0 0 16px}
h2{font:600 14px -apple-system,system-ui,sans-serif;text-transform:uppercase;letter-spacing:.06em;margin:22px 0 6px}
h2 a{color:var(--fg);font-weight:400;text-transform:none;letter-spacing:0;margin-left:8px}
.tabs{display:flex;margin:8px 0 12px;border-bottom:1px solid #888}
.tabs button{font:600 14px -apple-system,system-ui,sans-serif;text-transform:uppercase;letter-spacing:.06em;background:none;color:#888;border:0;border-bottom:3px solid transparent;border-radius:0;padding:8px 12px 6px;margin:0 0 -1px}
.tabs button.on{color:var(--fg);border-bottom-color:var(--fg)}
.panel{display:none}
.panel.on{display:block}
.src{font:14px -apple-system,system-ui,sans-serif;color:#888;text-decoration:none;margin-left:6px}
summary{list-style:none;cursor:pointer}
summary::-webkit-details-marker{display:none}
summary h2::before{content:"▾";display:inline-block;width:1.1em}
details:not([open]) summary h2::before{content:"▸"}
details:not([open]) summary h2{color:#888}
p{margin:0}
.near{font-family:-apple-system,system-ui,sans-serif;font-size:15px;line-height:2}
.near a{color:var(--fg);text-decoration:none;padding:2px 0;margin:0 14px 0 0;white-space:nowrap}
.miss{font-style:italic}
.res{margin:0 0 14px}
.res a{color:var(--fg);font-weight:600;text-decoration:none}
.work{font:13px -apple-system,system-ui,sans-serif;color:#888;margin-left:6px}
h1 a.home{color:var(--fg);text-decoration:none}
.stato{border-collapse:collapse;font:15px/1.5 -apple-system,system-ui,sans-serif}
.stato th{text-align:left;padding:4px 16px 4px 0;color:#888;font-weight:400;vertical-align:top}
.stato td{padding:4px 0}
.sugg{margin:10px 0 0}
.sugg:empty{display:none}
.near .h{display:inline-block;white-space:nowrap;margin:0 10px 0 0}
.near .h a{margin:0}
.x{background:none;border:0;border-radius:0;color:var(--x);padding:0 4px 0 4px;font:15px -apple-system,system-ui,sans-serif}
.x.sure{color:var(--red)}
body.empty{min-height:100vh;min-height:100dvh;display:flex;flex-direction:column}
body.empty .search{margin:auto 0;width:100%}
body.empty .foot{margin-top:0}
"""

# The theme switch: light by default, the choice kept in the browser. The first script runs
# before the page draws, so a dark page never flashes white.
THEME = "<script>if(localStorage.theme=='dark')document.documentElement.classList.add('dark')</script>"
# One tab per dictionary; the browser keeps the last one chosen, so every word opens on it
TABS = ("<script>function tab(n){document.querySelectorAll('[data-t]').forEach(function(e){"
        "e.classList.toggle('on',e.dataset.t==n)})}"
        "document.querySelectorAll('.tabs button').forEach(function(b){b.onclick=function(){"
        "localStorage.tab=b.dataset.t;tab(b.dataset.t)}});"
        "if(localStorage.tab&&document.querySelector('.tabs [data-t=\"'+localStorage.tab+'\"]'))tab(localStorage.tab)</script>")
# A tap on a word in a definition or the etymology looks that word up: the browser finds the
# text under the finger, and the letters on either side of it make the word. Selecting text
# still works, since a tap with a selection does nothing.
TAP = ("<script>document.addEventListener('click',function(e){"
       "if(!e.target.closest('.def')||String(getSelection()))return;var n,o;"
       "if(document.caretRangeFromPoint){var r=document.caretRangeFromPoint(e.clientX,e.clientY);"
       "if(!r)return;n=r.startContainer;o=r.startOffset}"
       "else{var c=document.caretPositionFromPoint(e.clientX,e.clientY);if(!c)return;n=c.offsetNode;o=c.offset}"
       "if(n.nodeType!=3)return;var t=n.data,a=o,b=o,L=/\\p{L}/u;"
       "while(a>0&&L.test(t[a-1]))a--;while(b<t.length&&L.test(t[b]))b++;"
       "var w=t.slice(a,b);if(w.length>1)location.href='?q='+encodeURIComponent(w.toLowerCase())})</script>")
# The × beside a word in the history asks first: a tap turns it red, and a tap on the red ×
# within three seconds removes the word there and on the page. A day left without words
# loses its heading too.
FORGET = ("<script>document.querySelectorAll('.x').forEach(function(b){b.onclick=function(){"
          "if(!b.classList.contains('sure')){b.classList.add('sure');"
          "clearTimeout(b.t);b.t=setTimeout(function(){b.classList.remove('sure')},3000);return}"
          "fetch('cronologia?rm='+b.dataset.s,{method:'POST'}).then(function(r){if(!r.ok)return;"
          "var h=b.parentNode,p=h.parentNode;h.remove();"
          "if(!p.querySelector('.h')){p.previousElementSibling.remove();p.remove()}})}})</script>")
# Suggestions under the search box while typing, from the lemma list on the droid; opening one
# counts as a search, so it goes into the history
SUGGEST = ("<script>var Q=document.querySelector('input[name=q]'),S=document.querySelector('.sugg'),T;"
           "Q.addEventListener('input',function(){clearTimeout(T);T=setTimeout(function(){var v=Q.value.trim();"
           "if(!v){S.innerHTML='';return}fetch('api/suggest?q='+encodeURIComponent(v)).then(function(r){return r.json()})"
           ".then(function(l){if(Q.value.trim()!=v)return;S.innerHTML='';l.forEach(function(w){"
           "var a=document.createElement('a');a.href='./?q='+w.slug+'&c=1';a.textContent=w.lemma;"
           "S.appendChild(a);S.appendChild(document.createTextNode(' '))})}).catch(function(){})},150)})</script>")
SWITCH = ("<button type=button class=theme aria-label=Tema onclick=\"localStorage.theme="
          "document.documentElement.classList.toggle('dark')?'dark':'light'\">◐</button>")


def remember(name, lemma):
    """Put a word found at the top of the history, removing its earlier place."""
    with LOCK:
        try:
            words = json.loads(HISTORY.read_text())
        except (OSError, ValueError):
            words = []
        words = [w for w in words if w["slug"] != name]
        words.append({"slug": name, "lemma": lemma, "time": time.strftime("%Y-%m-%d %H:%M")})
        HISTORY.parent.mkdir(parents=True, exist_ok=True)
        HISTORY.write_text(json.dumps(words, ensure_ascii=False, indent=0))


DAYS = "lun mar mer gio ven sab dom".split()
MONTHS = "gen feb mar apr mag giu lug ago set ott nov dic".split()


def history():
    """The history page's body: the words found, newest first, under the day they were looked up."""
    try:
        words = json.loads(HISTORY.read_text())
    except (OSError, ValueError):
        words = []
    if not words:
        return "<h1>Cronologia</h1><p class=miss>Nessuna parola cercata finora.</p>"
    parts, day = ["<h1>Cronologia</h1>"], None
    for w in reversed(words):
        when = time.strptime(w["time"], "%Y-%m-%d %H:%M")
        if w["time"][:10] != day:
            if day:
                parts.append("</p>")
            day = w["time"][:10]
            parts.append(f"<h2>{DAYS[when.tm_wday]} {when.tm_mday} {MONTHS[when.tm_mon - 1]}</h2><p class=near>")
        parts.append(f'<span class=h><a href="./?q={w["slug"]}">{html.escape(w["lemma"])}</a>'
                     f'<button type=button class=x data-s="{w["slug"]}" aria-label=Rimuovi>×</button></span> ')
    return "".join(parts) + "</p>" + FORGET


def forget(name):
    """Take a word out of the history."""
    with LOCK:
        try:
            words = json.loads(HISTORY.read_text())
        except (OSError, ValueError):
            return
        HISTORY.write_text(json.dumps([w for w in words if w["slug"] != name], ensure_ascii=False, indent=0))


def entry(query, typed=False):
    """A word's entry, or a line saying it is missing, and whether it was found. Only a word
    typed into the search box goes into the history; taps and links do not."""
    q = html.escape(query)
    name = slug(query)
    page = fetch(name) if name else None
    if page is not None:
        lemma, defs, etym, near = parse(page)
    else:
        hoepli = fetch_hoepli(name) if name else None
        lemma, defs, etym, near = parse_hoepli(hoepli, name) if hoepli else ("", [], "", [])
        try:
            treccani = fetch_treccani(name) if name else None
        except (OSError, ValueError, KeyError):
            treccani = None
        if treccani:
            # Treccani's search first, as Treccani comes first on the copy; Hoepli's own site
            # gives the lemma and the neighbours
            defs = [("Treccani", treccani_results(treccani), f"{TRECCANI}/vocabolario/ricerca/{name}/")] + defs
            lemma = lemma or name
        try:
            garzanti = fetch_garzanti(name) if name else None
        except (OSError, ValueError, KeyError):
            garzanti = None
        if garzanti:
            # Garzanti last, as on the copy; its homographs follow one another in the one tab
            text = "<br><br>".join(clean(e["html"]) for e in garzanti)
            defs = defs + [("Garzanti", text, garzanti[0]["link"])]
            lemma = lemma or name
    if not defs:
        near = closest(query)
        if not near:
            return f"<p class=miss>‘{q}’ non è un lemma del dizionario.</p>", False
        # Opening a suggestion counts as a search, so it goes into the history
        links = "".join(f'<a href="./?q={s}&c=1">{html.escape(t)}</a> ' for s, t in near)
        return (f"<p class=miss>‘{q}’ non è un lemma del dizionario. Forse cercavi:</p>"
                f"<p class=near>{links}</p>"), False
    if typed:
        remember(name, lemma)
    parts = [f"<h1>{html.escape(lemma)}</h1>"]
    if defs:
        # The first tab shows until the page's script picks the browser's last choice
        names = [html.escape(source.split()[0]) for source, _, _ in defs]
        parts.append("<div class=tabs>" + "".join(
            f'<button type=button data-t="{n}"{" class=on" if i == 0 else ""}>{n}</button>'
            for i, n in enumerate(names)) + "</div>")
        for i, (n, (source, text, link)) in enumerate(zip(names, defs)):
            parts.append(f'<div class="panel{" on" if i == 0 else ""}" data-t="{n}"><p class=def>{text}'
                         f'<a class=src href="{html.escape(link)}">↗</a></p></div>')
    if etym:
        parts.append(f"<h2>Etimologia</h2><p class=def>{etym}</p>")
    if near:
        links = "".join(f'<a href="./?q={s}">{html.escape(t)}</a> ' for s, t in near)
        parts.append(f"<details><summary><h2>Termini vicini</h2></summary><p class=near>{links}</p></details>")
    return "".join(parts), True


STARTED = time.time()


def size(path):
    """A file's or a folder's size, in k or MB."""
    path = Path(path)
    n = sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.is_dir() else (
        path.stat().st_size if path.exists() else 0)
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{n / 1e3:.0f}k"


def status():
    """The status page's body: the crawl, the index, the cache, the history, and the server."""
    rows = []
    if crawling():
        _, letter, pages = (CACHE / "index.crawling").read_text().split()
        rows.append(("Crawl", f"lettera {letter}, pagina {pages}"))
    else:
        rows.append(("Crawl", "fermo"))
    if INDEX_FILE.exists():
        built = time.strftime("%Y-%m-%d %H:%M", time.localtime(INDEX_FILE.stat().st_mtime))
        rows.append(("Indice", f"{len(index())} lemmi, costruito {built}, {size(INDEX_FILE)}"))
    else:
        rows.append(("Indice", "non ancora costruito"))
    entries = len(list(CACHE.glob("*.html")))
    rows.append(("Cache", f"{entries} voci, {size(CACHE)}"))
    try:
        searched = len(json.loads(HISTORY.read_text()))
    except (OSError, ValueError):
        searched = 0
    rows.append(("Cronologia", f"{searched} parole"))
    rows.append(("Registro", f"{size(LOG)} in {LOG.name}"))
    up = int(time.time() - STARTED)
    rows.append(("Server", f"attivo da {up // 86400} g {up % 86400 // 3600} h {up % 3600 // 60} min, pid {os.getpid()}"))
    table = "".join(f"<tr><th>{k}</th><td>{html.escape(v)}</td></tr>" for k, v in rows)
    return f"<h1>Stato</h1><table class=stato>{table}</table>"


def render(query, show_history=False, typed=False, show_status=False):
    """The page: a search box and, below it, a word's entry, the history, or nothing. After a
    word that is missing the box keeps it, so a typo can be corrected; after a word found it
    is empty for the next one."""
    keep, title = "", "Dizionario"
    if show_status:
        body, title = status(), "Stato · Dizionario"
    elif show_history:
        body, title = history(), "Cronologia · Dizionario"
    elif query:
        body, found = entry(query, typed)
        title = f"{html.escape(query)} · Dizionario"
        keep = "" if found else html.escape(query)
    else:
        body = ""
    empty = not (query or show_history or show_status)
    # While a crawl runs, the status page reloads itself to follow it
    reload = '<meta http-equiv=refresh content=5>' if show_status and crawling() else ""
    foot = f'<div class=foot>{SWITCH}<a href="cronologia" aria-label=cronologia title=cronologia>↺</a></div>'
    return (f"<!doctype html><html lang=it><head><meta charset=utf-8>"
            f'<meta name=viewport content="width=device-width, initial-scale=1">'
            f"<title>{title}</title>{reload}"
            f'<link rel=icon href="icon/32.png" type="image/png" sizes=32x32>'
            f'<link rel=icon href="icon/192.png" type="image/png" sizes=192x192>'
            f'<link rel=apple-touch-icon href="icon/180.png">'
            f"{THEME}<style>{STYLE}</style></head><body{' class=empty' if empty else ''}>"
            f"<div class=search>{'<h1><a class=home href=stato>Dizionario</a></h1>' if empty else ''}"
            f'<form action="./"><input name=q value="{keep}" aria-label="parola" autocapitalize=off '
            f'autocorrect=off autofocus><input type=hidden name=c value=1><button>Cerca</button></form><p class="near sugg"></p></div>{body}{foot}{TABS}{TAP}{SUGGEST}</body></html>')


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/api/suggest":
            if self.locked(""):
                return
            words = suggest(urllib.parse.parse_qs(url.query).get("q", [""])[0])
            data = json.dumps([{"slug": s, "lemma": marks(t)} for s, t in words], ensure_ascii=False).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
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
        if url.path not in ("/", "/cronologia", "/stato"):
            self.send_error(404)
            return
        params = urllib.parse.parse_qs(url.query)
        if self.locked(params.get("k", [""])[0]):
            return
        query = params.get("q", [""])[0]
        try:
            body = render(query, url.path == "/cronologia", params.get("c") == ["1"], url.path == "/stato")
            body = marks(body).encode()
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

    def do_POST(self):
        url = urllib.parse.urlsplit(self.path)
        params = urllib.parse.parse_qs(url.query)
        if url.path != "/cronologia" or "rm" not in params:
            self.send_error(404)
            return
        if self.locked(""):
            return
        forget(slug(params["rm"][0]))
        self.send_response(204)
        self.end_headers()

    def log_request(self, code="-", size="-"):
        weblog.write(LOG, self, code, r"/icon/|/favicon\.ico")

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    if sys.argv[1:] == ["index"]:
        build_index()
        sys.exit()
    start_crawl()
    http.server.ThreadingHTTPServer(("", PORT), Handler).serve_forever()
