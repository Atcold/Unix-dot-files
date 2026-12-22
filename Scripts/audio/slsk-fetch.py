#!/usr/bin/env python3
"""slsk-fetch: queue one good copy of each song in a list, through slskd's API.

Usage: slsk-fetch songs.csv [--limit N] [--dry-run] [--playlist NAME]

songs.csv has the columns artist and title. The script starts one Soulseek search
per song through slskd, two seconds apart, then reads the answers as each search
finishes. It keeps FLAC files and MP3 files of 320 kbps or more whose name contains
the title and whose path names the artist, and it skips tributes, covers, and karaoke.
Of those it queues the best: FLAC before MP3, then a user with a free upload slot,
then the fastest upload. Results go to ~/.local/state/slsk-fetch/results.csv, and a
song already queued there, or marked rejected by hand, is skipped on the next run. A song that came back missing
is searched again by title alone; a file whose path doesn't name the artist is then
queued as unsure, for a listen before trusting it. With --playlist NAME, the script
also writes NAME.m3u into the downloads folder, in the order of songs.csv, listing
the songs whose files have arrived; Navidrome turns it into a playlist. The API key is read from
~/.config/slsk-fetch/key.
"""
import csv, json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request

API = "http://127.0.0.1:5030/api/v0"
KEY = open(os.path.expanduser("~/.config/slsk-fetch/key")).read().strip()
DOWNLOADS = os.path.expanduser("~/Music/soulseek/downloads")
STATE = os.path.expanduser("~/.local/state/slsk-fetch/results.csv")
TTY = sys.stdout.isatty()
def paint(code, word):
    """Colour the status word on a terminal; plain text into a pipe."""
    return f"\033[{code}m{word}\033[0m" if TTY else word


GAP = 2   # seconds between starting searches, so the Soulseek server sees no burst
NOT_ORIGINAL = {"homenaje", "tribute", "tributo", "karaoke", "cover", "covers", "instrumental"}
FILLER = {"the", "los", "las", "el", "la", "y", "and", "con", "de", "del", "dj", "orquesta", "orchestra", "band", "trio"}


def call(method, path, body=None):
    req = urllib.request.Request(API + path, method=method, headers={"X-API-Key": KEY, "Content-Type": "application/json"},
                                 data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
        return json.loads(data) if data else None


def words(s):
    """Lower-case words without accents, so 'Échale' matches 'echale'."""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", s)


def clean_title(t):
    """Drop '(feat. ...)', '(Live)', and the like, which file names often leave out."""
    return re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", t).strip()


def first_artist(a):
    return re.split(r",|&| feat\.? | y ", a)[0]


def start(text):
    """Start a search; slskd accepts one new search at a time, so retry while it is busy."""
    while True:
        try:
            return call("POST", "/searches", {"searchText": text, "searchTimeout": 15000, "filterResponses": True})["id"]
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            time.sleep(0.5)


def best(responses, artist, title, strict=True):
    want = set(words(clean_title(title)))
    who = [w for w in words(first_artist(artist)) if w not in FILLER] or words(first_artist(artist))
    picks = []
    for r in responses:
        for f in r.get("files", []):
            path = set(words(f["filename"]))
            name = f["filename"].replace("\\", "/").split("/")[-1]
            ext = name.rsplit(".", 1)[-1].lower()
            if ext == "flac":
                rank = 0
            elif ext == "mp3" and (f.get("bitRate") or 0) >= 320:
                rank = 1
            else:
                continue
            if not want or len(want & set(words(name))) < max(1, len(want) * 2 // 3):
                continue   # the title is not in the file name
            unsure = len(set(who) & path) < max(1, (len(who) + 1) // 2)
            if unsure and strict:
                continue   # the artist is not in the path
            if path & NOT_ORIGINAL:
                continue
            picks.append((unsure, rank, not r["hasFreeUploadSlot"], -r["uploadSpeed"], r["queueLength"], r["username"], f))
    return min(picks, key=lambda p: p[:5]) if picks else None


def playlist(songs, name):
    """Write NAME.m3u in the downloads folder, with the songs whose files have arrived."""
    here = {}
    for root, _, files in os.walk(DOWNLOADS):
        for f in files:
            here.setdefault(f, os.path.relpath(os.path.join(root, f), DOWNLOADS))
    rows = {(r["artist"], r["title"]): r for r in csv.DictReader(open(STATE, newline="")) if r["status"] in ("queued", "unsure")}
    lines, seen = ["#EXTM3U"], set()
    for s in songs:
        r = rows.get((s["artist"], s["title"]))
        rel = r and here.get(r["file"].replace("\\", "/").split("/")[-1])
        if rel and rel not in seen:
            seen.add(rel)
            lines += [f"#EXTINF:-1,{s['artist']} - {s['title']}", rel]
    open(os.path.join(DOWNLOADS, name + ".m3u"), "w").write("\n".join(lines) + "\n")
    print(f"{paint('35', 'playlist')} {name}.m3u, {len(seen)} of {len(songs)} songs", flush=True)


def main():
    args = sys.argv[1:]
    dry = "--dry-run" in args
    limit = int(args[args.index("--limit") + 1]) if "--limit" in args else None
    songs = list(csv.DictReader(open(args[0], newline="")))
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    done, missed = set(), set()
    if os.path.exists(STATE):
        for r in csv.DictReader(open(STATE, newline="")):
            (done if r["status"] in ("queued", "unsure", "rejected") else missed).add((r["artist"], r["title"]))
    todo = []
    for s in songs:
        key = (s["artist"], s["title"])
        if key not in done and key not in [k for k, _ in todo]:
            todo.append((key, s))
    todo = todo[:limit] if limit is not None else todo

    # Start every search, two seconds apart.
    started = []
    for key, s in todo:
        retry = key in missed   # artist plus title found nothing before: try the title alone
        text = " ".join(([] if retry else words(first_artist(s["artist"]))) + words(clean_title(s["title"])))
        started.append((key, text, retry, start(text)))
        print(f"{paint('2', 'search ')} {text}", flush=True)
        time.sleep(GAP)

    # Read the answers as each search finishes, and queue the best file.
    new = not os.path.exists(STATE)
    fh = open(STATE, "a", newline="")
    out = csv.writer(fh)
    if new:
        out.writerow(["time", "artist", "title", "status", "user", "file"])
    for key, text, retry, sid in started:
        while not call("GET", f"/searches/{sid}").get("isComplete"):
            time.sleep(1)
        pick = best(call("GET", f"/searches/{sid}/responses") or [], *key, strict=not retry)
        if not pick:
            print(f"{paint('31', 'missing')} {text}", flush=True)
            out.writerow([time.strftime("%F %T"), *key, "missing", "", ""])
        else:
            unsure, user, f = pick[0], pick[5], pick[6]
            status = "unsure" if unsure else "queued"
            word = paint('33', 'found  ') if dry else paint('33', 'unsure ') if unsure else paint('32', 'queued ')
            shown = f["filename"].replace("\\", "/").split("/")[-2:] if unsure else [user]
            print(f"{word} {text}  <-  {paint('36', ' / '.join(shown))}", flush=True)
            if not dry:
                call("POST", f"/transfers/downloads/{urllib.parse.quote(user, safe='')}", [{"filename": f["filename"], "size": f["size"]}])
                out.writerow([time.strftime("%F %T"), *key, status, user, f["filename"]])
        fh.flush()
    fh.close()
    if "--playlist" in args:
        playlist(songs, args[args.index("--playlist") + 1])


if __name__ == "__main__":
    main()
