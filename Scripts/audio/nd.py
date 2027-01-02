#!/usr/bin/env python3
"""nd: my Navidrome library, in the terminal, like radio.

  nd                  show this help
  nd play [n|word]    shuffle the library (200 songs), or playlist <n|word>
  nd <word>           shorthand for nd play <word>, e.g. nd swing
  nd list             list playlists with numbers and track counts
  nd artists          list artists with numbers and album counts
  nd artist <n|word>  play all tracks by an artist (shuffled unless --no-shuffle)
  nd albums [artist]  list albums sorted by year (all, or for one artist)
  nd album <n|word>   play an album in track order (--shuffle to shuffle)
  nd setup            save login to ~/.config/nd/credentials (mode 600)
  nd help             this help (-h, --help)

Options: --host <name> (default: try alfdroid, fall back to alfspark via spark on)
         --no-shuffle / --shuffle
"""
import array, bisect, concurrent.futures, getpass, json, os, posixpath, re, shlex, shutil, socket, subprocess, sys, threading, time, tomllib, urllib.parse, urllib.request

CREDS = os.path.expanduser("~/.config/nd/credentials")


def saved_host():
    if os.path.exists(CREDS):
        lines = open(CREDS).read().splitlines()
        if len(lines) >= 3 and lines[2].strip():
            return lines[2].strip()
    return "alfdroid"


EXPLICIT_HOST = bool(os.environ.get("ND_HOST"))
HOST = os.environ.get("ND_HOST") or saved_host()
API = f"http://{HOST}:4533/rest"


def port_open(host, port=4533, timeout=2.0):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def switch_to_spark(reason):
    """Switch from the default host to alfspark, powering it on if needed."""
    global HOST, API
    fallback = "alfspark"
    if EXPLICIT_HOST or HOST == fallback:
        return False
    print(dim(f"{reason}; switching to {fallback}…"))
    if not port_open(fallback):
        print(dim(f"{fallback} is not answering; running spark on --wait…"))
        r = subprocess.run(["spark", "on", "--wait"])
        if r.returncode != 0:
            err(f"Could not power on {bold(fallback)}.")
    HOST = fallback
    API = f"http://{HOST}:4533/rest"
    return True


def ensure_host():
    """Try alfdroid first; if unreachable, switch to alfspark."""
    if EXPLICIT_HOST:
        return
    if port_open(HOST):
        return
    switch_to_spark(f"{HOST}:4533 did not answer")

USE_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def c(s, *codes):
    return f"\033[{';'.join(codes)}m{s}\033[0m" if USE_COLOR else s


def bold(s): return c(s, "1")
def dim(s): return c(s, "2")
def red(s): return c(s, "1", "31")
def green(s): return c(s, "1", "32")
def cyan(s): return c(s, "1", "36")
def accent(s): return c(s, "1", "35")
def ok(msg): print(green("✓ ") + msg)
def err(msg): sys.exit(red("✗ ") + msg)


COMMANDS = [
    ("play", "[n|word]", "Shuffle library (200) or playlist (--no-shuffle)."),
    ("list", "", "List playlists with track counts."),
    ("artists", "", "List artists with album counts."),
    ("artist", "<n|word>", "Play artist tracks (shuffled; --no-shuffle)."),
    ("albums", "[artist]", "List albums sorted by publication year."),
    ("album", "<word> [#]", "Play an album in order from track # (--shuffle)."),
    ("cp", "album|artist <x>", "Copy album or artist to --to <host> (default alfdroid)."),
    ("update", "", "Refresh the local albums cache from all servers."),
    ("setup", "", "Save login to ~/.config/nd/credentials."),
    ("help", "", "Show this help (-h, --help)."),
]


def usage():
    print("\n" + accent("nd") + dim(f" — Navidrome on {HOST}:4533, via mpv"))
    print("\n" + bold("Usage"))
    print("  " + cyan("nd") + dim(" [--host <server>] [command | word]"))
    print("\n" + bold("Commands"))
    width = max(len(n) for n, _, _ in COMMANDS) + 2
    slots = max(len(x) for _, x, _ in COMMANDS) + 2
    for name, slot, what in COMMANDS:
        print(f"  {cyan(name.ljust(width))}{dim(slot.ljust(slots))}{what}")
    print("\n" + bold("Options"))
    opt_w = width + slots
    print(f"  {cyan('--host <name>'.ljust(opt_w))}Target server (alfdroid or alfspark).")
    print(f"  {cyan('--show-host'.ljust(opt_w))}Show the [host] tag on artist and album rows.")
    print(f"  {cyan('--show-numbers'.ljust(opt_w))}Show album numbers alongside aliases in nd albums.")
    print(f"  {cyan('--show-offline'.ljust(opt_w))}Include dimmed rows for offline hosts.")
    print(f"  {cyan('--to <name>'.ljust(opt_w))}Destination host for nd cp (default: alfdroid).")
    print(f"  {cyan('--refresh'.ljust(opt_w))}Refresh the local albums cache.")
    print(f"  {cyan('--no-shuffle'.ljust(opt_w))}Keep playlist order (--shuffle reverses).")
    print("\n" + dim(f"host: {HOST}  ~/.config/nd/credentials  aliases.toml") + "\n")


def creds_path(host=None):
    h = host or HOST
    per_host = os.path.expanduser(f"~/.config/nd/{h}")
    if os.path.exists(per_host):
        return per_host
    return CREDS


def setup():
    host = HOST if EXPLICIT_HOST else (input(f"Navidrome host [{HOST}]: ").strip() or HOST)
    user = input("Navidrome user: ").strip()
    password = getpass.getpass("Navidrome password: ")
    if not user or not password:
        err("User and password are both required.")
    target = os.path.expanduser(f"~/.config/nd/{host}")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(f"{user}\n{password}\n{host}\n")
    ok(f"Saved credentials for {host} to {target} (mode 600).")


def creds():
    path = creds_path(HOST)
    if not os.path.exists(path):
        err(f"No credentials for {HOST}. Run {cyan(f'nd --host {HOST} setup')}.")
    lines = open(path).read().splitlines()
    if len(lines) < 2 or not lines[0].strip() or not lines[1]:
        err(f"Expected user on line 1 and password on line 2 of {path}.")
    return lines[0].strip(), lines[1]


def call(path, **params):
    user, password = creds()
    q = {"u": user, "p": password, "v": "1.16.1", "c": "nd", "f": "json"}
    q.update(params)
    url = f"{API}/{path}?" + urllib.parse.urlencode(q)
    with urllib.request.urlopen(url, timeout=20) as r:
        body = json.load(r)["subsonic-response"]
    if body.get("status") != "ok":
        err(f"Navidrome said {body.get('error', {}).get('message', 'an error')}")
    return body


def playlist_urls(songs):
    user, password = creds()
    lines = ["#EXTM3U"]
    for s in songs:
        q = {"u": user, "p": password, "v": "1.16.1", "c": "nd", "id": s["id"]}
        dur = int(s.get("duration") or -1)
        artist = s.get("artist", "")
        title = s.get("title", "")
        label = f"{artist} - {title}" if artist and title else (title or s["id"])
        lines.append(f"#EXTINF:{dur},{label}")
        lines.append(f"{API}/stream?" + urllib.parse.urlencode(q))
    return "\n".join(lines) + "\n"


HOSTS = ["alfdroid", "alfspark"]


def call_host(host, path, timeout=10, **params):
    user, password = creds_for(host)
    api = f"http://{host}:4533/rest"
    q = {"u": user, "p": password, "v": "1.16.1", "c": "nd", "f": "json"}
    q.update(params)
    url = f"{api}/{path}?" + urllib.parse.urlencode(q)
    with urllib.request.urlopen(url, timeout=timeout) as r:
        body = json.load(r)["subsonic-response"]
    if body.get("status") != "ok":
        raise RuntimeError(body.get("error", {}).get("message", "an error"))
    return body


def creds_for(host):
    path = creds_path(host)
    if not os.path.exists(path):
        raise FileNotFoundError(f"No credentials for {host}")
    lines = open(path).read().splitlines()
    if len(lines) < 2 or not lines[0].strip() or not lines[1]:
        raise ValueError(f"Invalid credentials in {path}")
    return lines[0].strip(), lines[1]


def active_hosts():
    return [HOST] if EXPLICIT_HOST else list(HOSTS)


def is_complete_album(songs):
    """True when every disc has contiguous track numbers starting at 1."""
    if len(songs) < 2:
        return False
    discs = {}
    for s in songs:
        t = s.get("track")
        if not isinstance(t, int) or t < 1:
            return False
        d = s.get("discNumber") or 1
        discs.setdefault(d, set()).add(t)
    if all(ts == set(range(1, len(ts) + 1)) for ts in discs.values()):
        return True
    all_tracks = set().union(*discs.values())
    return len(all_tracks) == len(songs) and all_tracks == set(range(1, len(songs) + 1))


CACHE_PATH = os.path.expanduser("~/.cache/nd-completeness.json")
ALBUMS_CACHE = os.path.expanduser("~/.cache/nd-albums.json")
ALIASES_PATH = os.path.expanduser("~/.config/nd/aliases.toml")
CACHE_TTL = 60


def load_aliases():
    try:
        with open(ALIASES_PATH, "rb") as f:
            data = tomllib.load(f)
        return {k.lower(): str(v) for k, v in data.items()}
    except (OSError, tomllib.TOMLDecodeError):
        return {}


def alias_for_album(album_name, aliases):
    low = (album_name or "").lower()
    for alias, target in aliases.items():
        if target.lower() == low:
            return alias
    return ""


def _fetch_merged_playlists():
    found = []
    for h in active_hosts():
        try:
            pls = call_host(h, "getPlaylists", timeout=3).get("playlists", {}).get("playlist", [])
            found.extend(pls)
        except (OSError, RuntimeError, FileNotFoundError, ValueError):
            pass
    return found


def prompt_missing_aliases(albums, playlists=()):
    if not sys.stdin.isatty():
        return
    aliases = load_aliases()
    seen = set()
    missing = []
    for kind, items in (("playlist", playlists), ("album", albums)):
        for a in items:
            name = (a.get("name") or "").strip()
            if not name or name.lower() in seen:
                continue
            seen.add(name.lower())
            if not alias_for_album(name, aliases):
                missing.append((kind, a))
    if not missing:
        return
    print(dim(f"{len(missing)} item{'s' if len(missing) != 1 else ''} without an alias in {ALIASES_PATH}:"))
    for kind, a in missing:
        name = a["name"].strip()
        if kind == "playlist":
            label = f"playlist {bold(name)}"
        else:
            artist = a.get("artist") or ""
            yr = a.get("year") or ""
            meta = ", ".join(str(x) for x in (artist, yr) if x)
            label = f"{bold(name)} ({meta})" if meta else bold(name)
        while True:
            try:
                raw = input(f"  alias for {label} [enter to skip]: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return
            if not raw:
                break
            low = raw.lower()
            if low in aliases:
                print(red("  ✗ ") + f"alias {bold(raw)} is already used for {aliases[low]}.")
                continue
            toml_key = raw if re.fullmatch(r"[A-Za-z0-9_-]+", raw) else json.dumps(raw)
            os.makedirs(os.path.dirname(ALIASES_PATH), exist_ok=True)
            prefix = ""
            if os.path.exists(ALIASES_PATH):
                with open(ALIASES_PATH, "rb") as f:
                    content = f.read()
                if content and not content.endswith(b"\n"):
                    prefix = "\n"
            with open(ALIASES_PATH, "a", encoding="utf-8") as f:
                f.write(f"{prefix}{toml_key} = {json.dumps(name, ensure_ascii=False)}\n")
            aliases[low] = name
            ok(f"Added alias {accent(raw)} for {name}.")
            break


def load_json_file(path, default):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return default


def save_json_file(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        json.dump(data, open(tmp, "w"))
        os.replace(tmp, path)
    except OSError:
        pass


def load_completeness_cache():
    return load_json_file(CACHE_PATH, {})


def save_completeness_cache(cache):
    save_json_file(CACHE_PATH, cache)


def refresh_albums_cache():
    found, answered = _fetch_merged_albums("", return_answered=True)
    if not EXPLICIT_HOST:
        old = load_json_file(ALBUMS_CACHE, [])
        kept = [a for a in old if a.get("_host") not in answered]
        found = sorted(kept + found, key=lambda a: (a.get("year") or 9999, a.get("name", "").lower()))
        save_json_file(ALBUMS_CACHE, found)
    return found


def maybe_bg_refresh():
    try:
        age = time.time() - os.path.getmtime(ALBUMS_CACHE)
    except OSError:
        return
    if age > CACHE_TTL:
        subprocess.Popen(
            [sys.executable, os.path.abspath(__file__), "--refresh-cache"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )


def _fetch_merged_albums(artist_word="", return_answered=False):
    cache = load_completeness_cache()
    cache_dirty = False
    found = []
    to_check = []

    def fetch_host(h):
        try:
            if artist_word:
                idx_list = call_host(h, "getArtists", timeout=3).get("artists", {}).get("index", [])
                arts = [a for idx in idx_list for a in idx.get("artist", []) if artist_word.lower() in a.get("name", "").lower()]
                raw = []
                for a in arts:
                    raw.extend(call_host(h, "getArtist", timeout=3, id=a["id"]).get("artist", {}).get("album", []))
            else:
                raw = call_host(h, "getAlbumList2", timeout=3, type="alphabeticalByName", size=500).get("albumList2", {}).get("album", [])
            return h, raw, True
        except (OSError, RuntimeError, FileNotFoundError, ValueError):
            return h, [], False

    hosts = active_hosts()
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(hosts)) as pool:
        results = list(pool.map(fetch_host, hosts))

    answered = {h for h, _, ok_flag in results if ok_flag}

    for h, raw, _ in results:
        for a in raw:
            cnt = a.get("songCount") or 0
            if cnt <= 1:
                continue
            key = f"{h}:{a['id']}:{cnt}"
            if key in cache:
                if cache[key]:
                    a["_host"] = h
                    found.append(a)
            else:
                to_check.append((h, a, key))

    def check(item):
        h, a, key = item
        try:
            songs = call_host(h, "getAlbum", id=a["id"]).get("album", {}).get("song", [])
        except (OSError, RuntimeError, FileNotFoundError, ValueError):
            return key, None, None
        ok_album = is_complete_album(songs)
        if ok_album:
            a["_host"] = h
            return key, True, a
        return key, False, None

    if to_check:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(16, len(to_check))) as pool:
            for key, ok_album, album in pool.map(check, to_check):
                if ok_album is not None:
                    cache[key] = ok_album
                    cache_dirty = True
                if album is not None:
                    found.append(album)
    if cache_dirty:
        save_completeness_cache(cache)
    out = sorted(found, key=lambda a: (a.get("year") or 9999, a.get("name", "").lower()))
    return (out, answered) if return_answered else out


def album_key(a):
    return ((a.get("artist") or "").strip().lower(), (a.get("name") or "").strip().lower())


def dedup_albums(albums):
    """Merge identical albums across hosts into one entry with _hosts and _sources."""
    grouped = {}
    order = []
    for a in albums:
        key = album_key(a)
        host = a["_host"]
        if key not in grouped:
            entry = dict(a)
            entry["_sources"] = dict(a.get("_sources") or {host: a["id"]})
            entry["_hosts"] = sorted(entry["_sources"])
            grouped[key] = entry
            order.append(key)
        else:
            entry = grouped[key]
            for h, aid in (a.get("_sources") or {host: a["id"]}).items():
                entry["_sources"].setdefault(h, aid)
            entry["_hosts"] = sorted(entry["_sources"])
            if not entry.get("year") and a.get("year"):
                entry["year"] = a["year"]
    out = []
    for key in order:
        entry = grouped[key]
        entry["_host"] = "alfdroid" if "alfdroid" in entry["_sources"] else entry["_hosts"][0]
        entry["id"] = entry["_sources"][entry["_host"]]
        out.append(entry)
    return sorted(out, key=lambda a: (a.get("year") or 9999, a.get("name", "").lower()))


def pick_album_source(al, online=None):
    """Choose (host, id) for an album, preferring alfdroid when online."""
    sources = al.get("_sources") or {al["_host"]: al["id"]}
    order = [h for h in ("alfdroid", "alfspark") if h in sources]
    order += [h for h in sources if h not in order]
    if online is not None:
        for h in order:
            if h in online:
                return h, sources[h]
    return order[0], sources[order[0]]


def merged_albums(artist_word="", force_refresh=False):
    if not EXPLICIT_HOST and not force_refresh and os.path.exists(ALBUMS_CACHE):
        albums = load_json_file(ALBUMS_CACHE, [])
        maybe_bg_refresh()
    else:
        albums, answered = _fetch_merged_albums(artist_word, return_answered=True)
        if not EXPLICIT_HOST and not artist_word:
            old = load_json_file(ALBUMS_CACHE, [])
            kept = [a for a in old if a.get("_host") not in answered]
            albums = sorted(kept + albums, key=lambda a: (a.get("year") or 9999, a.get("name", "").lower()))
            save_json_file(ALBUMS_CACHE, albums)
    albums = dedup_albums(albums)
    if artist_word:
        if artist_word.isdigit():
            artists = merged_artists(force_refresh=force_refresh)
            idx = int(artist_word) - 1
            if not 0 <= idx < len(artists):
                err(f"No artist #{artist_word}. See {cyan('nd artists')}.")
            q = artists[idx]["name"].lower()
        else:
            q = artist_word.lower()
        albums = [a for a in albums if q in (a.get("artist") or "").lower()]
    return albums


def merged_artists(force_refresh=False):
    counts = {}
    hosts_of = {}
    for al in merged_albums(force_refresh=force_refresh):
        name = al.get("artist") or ""
        if name:
            counts[name] = counts.get(name, 0) + 1
            for h in al.get("_hosts", [al["_host"]]):
                hosts_of.setdefault(name, set()).add(h)
    return [{"name": n, "albumCount": counts[n], "_hosts": sorted(hosts_of[n])}
            for n in sorted(counts, key=str.lower)]


def all_artists():
    real_albums = sorted_albums()
    counts = {}
    for al in real_albums:
        name = al.get("artist") or ""
        if name:
            counts[name] = counts.get(name, 0) + 1
    indexes = call("getArtists").get("artists", {}).get("index", [])
    artists = [a for idx in indexes for a in idx.get("artist", []) if a.get("name") in counts]
    for a in artists:
        a["albumCount"] = counts[a["name"]]
    return sorted(artists, key=lambda a: a.get("name", "").lower())


def match_one(items, word, label, name_key="name"):
    if word.isdigit():
        idx = int(word) - 1
        if not 0 <= idx < len(items):
            err(f"No {label} #{word}.")
        return items[idx]
    wanted = [x for x in items if word.lower() in x.get(name_key, "").lower()]
    if not wanted:
        err(f"No {label} matches {bold(word)}.")
    if len(wanted) > 1:
        err("More than one matches: " + ", ".join(x.get(name_key, "") for x in wanted))
    return wanted[0]


def sorted_albums(artist_word=""):
    if artist_word:
        artist = match_one(all_artists(), artist_word, "artist")
        albums = call("getArtist", id=artist["id"]).get("artist", {}).get("album", [])
    else:
        albums = call("getAlbumList2", type="alphabeticalByName", size=500).get("albumList2", {}).get("album", [])
    albums = [a for a in albums if (a.get("songCount") or 0) > 1]
    return sorted(albums, key=lambda a: (a.get("year") or 9999, a.get("name", "").lower()))


ART_CACHE_DIR = os.path.expanduser("~/.cache/nd-art")
LYRICS_CACHE_DIR = os.path.expanduser("~/.cache/nd-lyrics")
BPM_CACHE_DIR = os.path.expanduser("~/.cache/nd-bpm")
WIDGET_APP = os.path.expanduser("~/Applications/NdWidget.app/Contents/MacOS/NdWidget")
WIDGET_DATA_DIR = os.path.expanduser(
    "~/Library/Containers/com.atcold.NdWidget.Extension/Data/Library/Application Support"
)
LIDARR_URL = os.environ.get("LIDARR_URL", "http://alfspark:8686/api/v1")
LIDARR_KEY_PATH = os.path.expanduser("~/.config/nd/lidarr-key")


def grab_album_in_lidarr(song, notify):
    """Add the song's artist (monitor=none) if missing and monitor this album in Lidarr."""
    artist_name = (song.get("artist") or "").strip()
    album_name = (song.get("album") or "").strip()
    if not artist_name or not album_name:
        notify("no artist/album metadata to grab")
        return
    if not os.path.exists(LIDARR_KEY_PATH):
        notify("missing ~/.config/nd/lidarr-key")
        return
    key = open(LIDARR_KEY_PATH).read().strip()

    def lcall(method, path, body=None):
        req = urllib.request.Request(
            LIDARR_URL + path,
            method=method,
            headers={"X-Api-Key": key, "Content-Type": "application/json"},
            data=json.dumps(body).encode() if body is not None else None,
        )
        with urllib.request.urlopen(req, timeout=20) as r:
            d = r.read()
            return json.loads(d) if d else None

    try:
        notify(f"looking up {album_name}…")
        artists = lcall("GET", "/artist") or []
        alow = artist_name.lower()
        target_artist = next((a for a in artists if (a.get("artistName") or "").lower() == alow), None)
        if target_artist is None:
            hits = lcall("GET", "/artist/lookup?term=" + urllib.parse.quote(artist_name)) or []
            if not hits:
                notify(f"artist not found: {artist_name}")
                return
            cand = hits[0]
            cand.update({
                "qualityProfileId": 1,
                "metadataProfileId": 1,
                "rootFolderPath": "/music",
                "monitored": True,
                "addOptions": {"monitor": "none", "searchForMissingAlbums": False},
            })
            target_artist = lcall("POST", "/artist", cand)
            # Give Lidarr a few seconds to populate the artist's albums from MusicBrainz
            albums = []
            for _ in range(15):
                time.sleep(1.5)
                albums = lcall("GET", f"/album?artistId={target_artist['id']}") or []
                if albums:
                    break
        else:
            albums = lcall("GET", f"/album?artistId={target_artist['id']}") or []
        glow = album_name.lower()
        match = next((al for al in albums if (al.get("title") or "").lower() == glow), None)
        if match is None:
            match = next((al for al in albums if glow in (al.get("title") or "").lower() or (al.get("title") or "").lower() in glow), None)
        if match is None:
            notify(f"album not found in Lidarr: {album_name}")
            return
        if not target_artist.get("monitored"):
            target_artist["monitored"] = True
            target_artist = lcall("PUT", f"/artist/{target_artist['id']}", target_artist)
        if match.get("monitored"):
            notify(f"already monitored: {match['title']}")
            return
        match["monitored"] = True
        lcall("PUT", f"/album/{match['id']}", match)
        notify(f"requested: {match['title']}")
    except (OSError, ValueError, KeyError) as e:
        notify(f"lidarr error: {e}")


def update_widget(song, art_path="", playing=True, position=0.0):
    """Update the macOS Notification Center widget container and reload its timeline."""
    if sys.platform != "darwin" or not os.path.exists(WIDGET_APP):
        return
    try:
        os.makedirs(WIDGET_DATA_DIR, exist_ok=True)
        dest_cover = os.path.join(WIDGET_DATA_DIR, "cover.jpg")
        if art_path and os.path.exists(art_path) and os.path.abspath(art_path) != os.path.abspath(dest_cover):
            shutil.copyfile(art_path, dest_cover)
        elif os.path.exists(dest_cover) and not art_path:
            os.unlink(dest_cover)
        info = {
            "title": song.get("title") or "",
            "artist": song.get("artist") or "",
            "album": song.get("album") or "",
            "coverPath": dest_cover if os.path.exists(dest_cover) else "",
            "playing": bool(playing),
            "duration": float(song.get("duration") or 0),
            "position": float(position or 0),
            "updatedAt": time.time(),
        }
        tmp = os.path.join(WIDGET_DATA_DIR, "nd-nowplaying.json.tmp")
        final = os.path.join(WIDGET_DATA_DIR, "nd-nowplaying.json")
        with open(tmp, "w") as f:
            json.dump(info, f)
        os.replace(tmp, final)
        subprocess.Popen(
            [WIDGET_APP, "--reload"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        pass
LYRIC_LEAD = 0.0  # default lead in seconds; override live via ~/.config/nd/lyric-lead
LYRIC_LEAD_FILE = os.path.expanduser("~/.config/nd/lyric-lead")


def estimate_bpm_ffmpeg(host, song):
    """Estimate track BPM using ffmpeg PCM + pure-Python energy autocorrelation."""
    sid = song.get("id") or ""
    if not sid:
        return 0.0
    if song.get("bpm") and song["bpm"] > 0:
        return float(song["bpm"])
    os.makedirs(BPM_CACHE_DIR, exist_ok=True)
    path = os.path.join(BPM_CACHE_DIR, re.sub(r"[^\w.-]+", "_", sid) + ".txt")
    if os.path.exists(path):
        try:
            return float(open(path).read().strip())
        except (OSError, ValueError):
            pass
    try:
        user, password = creds_for(host)
        q = urllib.parse.urlencode({"u": user, "p": password, "v": "1.16.1", "c": "nd", "id": sid})
        url = f"http://{host}:4533/rest/stream?{q}"
        sr = 2000
        hop = 20  # 10 ms frames
        r = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", "20", "-t", "28",
             "-i", url, "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
            capture_output=True, timeout=15,
        )
        if r.returncode != 0 or len(r.stdout) < sr * 8 * 2:
            return 0.0
        pcm = array.array("h")
        pcm.frombytes(r.stdout[:len(r.stdout) - (len(r.stdout) % 2)])
        env = []
        for i in range(0, len(pcm) - hop, hop):
            s = sum(abs(x) for x in pcm[i:i + hop])
            env.append(s)
        # Onset flux (positive first difference)
        flux = [max(0.0, env[i] - env[i - 1]) for i in range(1, len(env))]
        fps = sr / hop  # 100 Hz
        best_bpm, best_score = 0.0, -1.0
        n = len(flux)
        for bpm in range(70, 171):
            lag = int(round(60.0 * fps / bpm))
            if lag <= 0 or lag >= n:
                continue
            score = sum(flux[i] * flux[i - lag] for i in range(lag, n))
            if score > best_score:
                best_score = score
                best_bpm = float(bpm)
        if best_bpm > 0:
            open(path, "w").write(f"{best_bpm:.1f}\n")
        return best_bpm
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0.0


def current_lyric_lead():
    try:
        return float(open(LYRIC_LEAD_FILE).read().strip())
    except (OSError, ValueError):
        return LYRIC_LEAD


def fetch_cover_art(host, art_id):
    if not art_id:
        return ""
    os.makedirs(ART_CACHE_DIR, exist_ok=True)
    safe = re.sub(r"[^\w.-]+", "_", f"{host}-{art_id}")
    path = os.path.join(ART_CACHE_DIR, f"{safe}.jpg")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    try:
        user, password = creds_for(host)
        q = urllib.parse.urlencode({"u": user, "p": password, "v": "1.16.1", "c": "nd", "id": art_id, "size": 600})
        url = f"http://{host}:4533/rest/getCoverArt?{q}"
        with urllib.request.urlopen(url, timeout=8) as r:
            data = r.read()
        if data:
            open(path, "wb").write(data)
            return path
    except (OSError, ValueError):
        pass
    return ""


def parse_lrc(text):
    out = []
    for line in text.splitlines():
        tags = re.findall(r"\[(\d+):(\d+(?:\.\d+)?)\]", line)
        lyric = re.sub(r"\[\d+:\d+(?:\.\d+)?\]", "", line).strip()
        if not lyric:
            continue
        for m, s in tags:
            out.append((int(m) * 60 + float(s), lyric))
    out.sort(key=lambda x: x[0])
    return out


def fetch_synced_lyrics(song):
    sid = song.get("id") or ""
    if not sid:
        return []
    os.makedirs(LYRICS_CACHE_DIR, exist_ok=True)
    path = os.path.join(LYRICS_CACHE_DIR, re.sub(r"[^\w.-]+", "_", sid) + ".lrc")
    if os.path.exists(path):
        try:
            return parse_lrc(open(path).read())
        except OSError:
            return []
    artist = song.get("artist") or ""
    title = song.get("title") or ""
    album = song.get("album") or ""
    if not title or not artist:
        return []
    params = {"artist_name": artist, "track_name": title}
    if album:
        params["album_name"] = album
    if song.get("duration"):
        params["duration"] = int(song["duration"])
    try:
        url = "https://lrclib.net/api/get?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"User-Agent": "nd/1.0"})
        with urllib.request.urlopen(req, timeout=6) as r:
            data = json.load(r)
        synced = data.get("syncedLyrics") or ""
        if synced:
            open(path, "w").write(synced)
            return parse_lrc(synced)
        open(path, "w").write("")
    except (OSError, ValueError):
        pass
    return []


def launch_mpv(songs, title, shuffle=True, album_artist="", start_track=1):
    if not songs:
        err(f"No songs in {bold(title)}.")
    slug = re.sub(r"\W+", "_", title)
    m3u = os.path.expanduser(f"~/.cache/nd-{slug}.m3u")
    os.makedirs(os.path.dirname(m3u), exist_ok=True)
    open(m3u, "w").write(playlist_urls(songs))
    sock_path = f"/tmp/nd-mpv-{os.getpid()}.sock"
    if os.path.exists(sock_path):
        os.unlink(sock_path)
    cmd = ["mpv", "--no-video", "--msg-level=all=no,statusline=status",
           "--prefetch-playlist=yes", "--gapless-audio=yes", "--idle=yes",
           f"--input-ipc-server={sock_path}"]
    if sys.platform == "darwin" and shutil.which("nd-nowplaying"):
        cmd += ["--no-media-controls", "--no-input-media-keys"]
    if start_track > 1 and not shuffle:
        cmd.append(f"--playlist-start={min(start_track, len(songs)) - 1}")
    if shuffle:
        cmd.append("--shuffle")
    lua = os.path.expanduser("~/.config/mpv/nd.lua")
    if os.path.exists(lua):
        safe_title = title.replace(",", " ")
        shuf = "yes" if shuffle else "no"
        artists_in_q = {s.get("artist") or "" for s in songs if s.get("artist")}
        album_artists = {s.get("albumArtist") or "" for s in songs if s.get("albumArtist")}
        only_performer = ""
        if album_artist:
            only_artist = album_artist.replace(",", " ")
            if len(artists_in_q) == 1:
                perf = next(iter(artists_in_q)).replace(",", " ")
                if perf and perf.lower() != only_artist.lower():
                    only_performer = perf
        elif len(artists_in_q) == 1:
            only_artist = next(iter(artists_in_q)).replace(",", " ")
        elif len(album_artists) == 1:
            only_artist = next(iter(album_artists)).replace(",", " ")
            if len(artists_in_q) == 1:
                perf = next(iter(artists_in_q)).replace(",", " ")
                if perf and perf.lower() != only_artist.lower():
                    only_performer = perf
        else:
            bases = {re.split(r"\s+(?:feat\.?|ft\.?|&|,)\s+", a, flags=re.I)[0].strip() for a in artists_in_q}
            only_artist = next(iter(bases)).replace(",", " ") if len(bases) == 1 else ""
        cmd += [f"--script={lua}",
                f"--script-opts=nd-playlist={safe_title},nd-artist={only_artist},nd-performer={only_performer},nd-host={HOST},nd-shuffle={shuf}"]
    else:
        print(f"{cyan('playing')} {len(songs)} songs from {bold(title)} ({dim(HOST)})")
    cmd.append(m3u)

    song_by_id = {s["id"]: s for s in songs if s.get("id")}
    np_bin = shutil.which("nd-nowplaying") if sys.platform == "darwin" else None
    np_proc = None
    if np_bin:
        try:
            np_proc = subprocess.Popen([np_bin], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        except OSError:
            np_proc = None

    proc = subprocess.Popen(cmd)
    ipc_lock = threading.Lock()
    ipc_sock = [None]
    state = {"song_id": None, "playing": True, "pos": 0.0, "lyrics": [], "lyric_times": [], "last_lyric": None, "beat": 1.0}

    def send_mpv(command):
        s = ipc_sock[0]
        if not s:
            return
        try:
            with ipc_lock:
                s.sendall((json.dumps({"command": command}) + "\n").encode())
        except OSError:
            pass

    def send_np(obj):
        if not np_proc or not np_proc.stdin:
            return
        try:
            np_proc.stdin.write(json.dumps(obj) + "\n")
            np_proc.stdin.flush()
        except OSError:
            pass

    def remote_reader():
        if not np_proc or not np_proc.stdout:
            return
        for raw in np_proc.stdout:
            word = raw.strip()
            if word == "toggle":
                send_mpv(["cycle", "pause"])
            elif word == "play":
                send_mpv(["set_property", "pause", False])
            elif word == "pause":
                send_mpv(["set_property", "pause", True])
            elif word == "next":
                send_mpv(["playlist-next"])
            elif word == "prev":
                send_mpv(["playlist-prev"])

    def on_track(song):
        sid = song.get("id")
        state["song_id"] = sid
        state["lyrics"] = []
        state["lyric_times"] = []
        state["last_lyric"] = None
        al_name = (song.get("album") or "").strip().lower()
        cached_al = load_json_file(ALBUMS_CACHE, [])
        avail = any((a.get("name") or "").strip().lower() == al_name for a in cached_al) if al_name else False
        send_mpv(["script-message", "nd-album-state", "available" if avail else "missing"])
        send_mpv(["script-message", "nd-lyric", "", "", "0", "-1"])
        send_np({
            "cmd": "set",
            "title": song.get("title") or "",
            "artist": song.get("artist") or "",
            "album": song.get("album") or "",
            "duration": float(song.get("duration") or 0),
            "position": float(state["pos"] or 0),
            "playing": bool(state["playing"]),
            "art": "",
        })

        def load_extras():
            art = fetch_cover_art(HOST, song.get("coverArt") or "")
            if state["song_id"] == sid:
                update_widget(song, art, playing=state["playing"], position=state["pos"])
            if art and state["song_id"] == sid:
                send_np({
                    "cmd": "set",
                    "title": song.get("title") or "",
                    "artist": song.get("artist") or "",
                    "album": song.get("album") or "",
                    "duration": float(song.get("duration") or 0),
                    "position": float(state["pos"] or 0),
                    "playing": bool(state["playing"]),
                    "art": art,
                })
            lrc = fetch_synced_lyrics(song)
            if lrc and state["song_id"] == sid:
                state["lyrics"] = lrc
                state["lyric_times"] = [t for t, _ in lrc]
                if state["pos"] < lrc[0][0]:
                    cur = lrc[0][1]
                    nxt = lrc[1][1] if len(lrc) > 1 else ""
                    dots = 0 if lrc[0][0] >= 3.0 else -1
                    state["last_lyric"] = (-1, dots)
                    send_mpv(["script-message", "nd-lyric", cur, nxt, "-1", str(dots)])
            bpm = estimate_bpm_ffmpeg(HOST, song)
            if bpm > 0 and state["song_id"] == sid:
                state["beat"] = 60.0 / bpm

        threading.Thread(target=load_extras, daemon=True).start()

    def ipc_loop():
        for _ in range(50):
            if os.path.exists(sock_path):
                break
            if proc.poll() is not None:
                return
            time.sleep(0.05)
        if not os.path.exists(sock_path):
            return
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.connect(sock_path)
            ipc_sock[0] = s
        except OSError:
            return
        for oid, prop in ((1, "path"), (2, "pause"), (3, "time-pos"), (4, "user-data/nd-grab")):
            send_mpv(["observe_property", oid, prop])
        buf = b""
        try:
            while proc.poll() is None:
                chunk = s.recv(4096)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    try:
                        msg = json.loads(line.decode("utf-8", "ignore"))
                    except ValueError:
                        continue
                    if msg.get("event") != "property-change":
                        continue
                    name = msg.get("name")
                    val = msg.get("data")
                    if name == "path" and isinstance(val, str):
                        qs = urllib.parse.parse_qs(urllib.parse.urlparse(val).query)
                        sid = (qs.get("id") or [""])[0]
                        if sid in song_by_id and sid != state["song_id"]:
                            on_track(song_by_id[sid])
                    elif name == "pause" and isinstance(val, bool):
                        state["playing"] = not val
                        send_np({"cmd": "state", "playing": state["playing"], "position": state["pos"]})
                        if state["song_id"] in song_by_id:
                            s_cur = song_by_id[state["song_id"]]
                            update_widget(s_cur, os.path.join(WIDGET_DATA_DIR, "cover.jpg"), playing=state["playing"], position=state["pos"])
                    elif name == "user-data/nd-grab" and val:
                        sid_cur = state["song_id"]
                        if sid_cur in song_by_id:
                            s_cur = song_by_id[sid_cur]
                            def _notify(msg):
                                send_mpv(["script-message", "nd-notice", msg])
                            threading.Thread(target=grab_album_in_lidarr, args=(s_cur, _notify), daemon=True).start()
                    elif name == "time-pos" and isinstance(val, (int, float)):
                        state["pos"] = float(val)
                        times = state["lyric_times"]
                        if times:
                            lead = current_lyric_lead()
                            eff_pos = state["pos"] - lead
                            idx = bisect.bisect_right(times, eff_pos) - 1
                            nxt_idx = idx + 1
                            dots = -1
                            if nxt_idx < len(times):
                                prev_t = times[idx] if idx >= 0 else 0.0
                                nxt_t = times[nxt_idx]
                                gap = nxt_t - prev_t
                                rem = nxt_t - eff_pos
                                beat = state["beat"]
                                step = 2.0 * beat  # matches the flashing dot's full on/off cycle
                                window = 4.0 * step
                                if (idx < 0 and gap >= 3.0 or gap >= 7.0) and rem > 0.0:
                                    elapsed = eff_pos - prev_t
                                    if rem <= window:
                                        dots = min(4, max(1, int(5.0 - rem / step)))
                                    elif idx < 0 or elapsed >= 4.0:
                                        dots = 1 if (int(rem / beat) % 2) == 1 else 0
                                    else:
                                        dots = 0
                            key = (idx, dots)
                            if key != state["last_lyric"]:
                                state["last_lyric"] = key
                                if idx < 0:
                                    cur = state["lyrics"][0][1] if state["lyrics"] else ""
                                    nxt = state["lyrics"][1][1] if len(state["lyrics"]) > 1 else ""
                                    send_mpv(["script-message", "nd-lyric", cur, nxt, "-1", str(dots)])
                                else:
                                    cur = state["lyrics"][idx][1]
                                    nxt = state["lyrics"][nxt_idx][1] if nxt_idx < len(state["lyrics"]) else ""
                                    send_mpv(["script-message", "nd-lyric", cur, nxt, str(idx), str(dots)])
        except OSError:
            pass
        finally:
            try:
                s.close()
            except OSError:
                pass

    def widget_cmd_reader():
        cmd_path = os.path.join(WIDGET_DATA_DIR, "nd-cmd")
        while proc.poll() is None:
            if os.path.exists(cmd_path):
                try:
                    word = open(cmd_path).read().strip()
                    os.unlink(cmd_path)
                except OSError:
                    word = ""
                if word == "toggle":
                    send_mpv(["cycle", "pause"])
                elif word == "next":
                    send_mpv(["playlist-next"])
                elif word == "prev":
                    send_mpv(["playlist-prev"])
            time.sleep(0.15)

    if np_proc:
        threading.Thread(target=remote_reader, daemon=True).start()
    if sys.platform == "darwin" and os.path.exists(WIDGET_APP):
        threading.Thread(target=widget_cmd_reader, daemon=True).start()
    ipc_t = threading.Thread(target=ipc_loop, daemon=True)
    ipc_t.start()
    try:
        rc = proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        rc = proc.wait()
    finally:
        send_np({"cmd": "clear"})
        if np_proc:
            try:
                np_proc.terminate()
            except OSError:
                pass
        if os.path.exists(sock_path):
            try:
                os.unlink(sock_path)
            except OSError:
                pass
        if sys.stdout.isatty():
            sys.stdout.write("\033[r\033[2J\033[H")
            sys.stdout.flush()
    sys.exit(rc)


def list_playlists():
    playlists = call("getPlaylists").get("playlists", {}).get("playlist", [])
    if not playlists:
        print(dim("no playlists on " + HOST))
        return
    aliases = load_aliases()
    labels = [alias_for_album(p.get("name"), aliases) or str(i) for i, p in enumerate(playlists, 1)]
    label_w = max((len(x) for x in labels), default=0)
    for p, lbl in zip(playlists, labels):
        count = str(p.get("songCount", 0)).rjust(4)
        print(f"  {accent(lbl.ljust(label_w))}  {p['name']}  {dim(count)}")


def fit_row(prefix, body, suffix, width=80):
    """Keep a printed row within width columns, truncating body if needed."""
    avail = width - len(prefix) - len(suffix)
    if avail < 4:
        return body[:max(0, avail)]
    return body if len(body) <= avail else body[:avail - 1] + "…"


SET3_RGB = [
    (0x8d, 0xd3, 0xc7),  # #8dd3c7
    (0xff, 0xff, 0xb3),  # #ffffb3
    (0xbe, 0xba, 0xda),  # #bebada
    (0xfb, 0x80, 0x72),  # #fb8072
    (0x80, 0xb1, 0xd3),  # #80b1d3
    (0xfd, 0xb4, 0x62),  # #fdb462
    (0xb3, 0xde, 0x69),  # #b3de69
    (0xfc, 0xcd, 0xe5),  # #fccde5
    (0xd9, 0xd9, 0xd9),  # #d9d9d9
    (0xbc, 0x80, 0xbd),  # #bc80bd
]


def artist_color_map(names):
    unique = sorted({(n or "").strip() for n in names if (n or "").strip()}, key=str.lower)
    return {name.lower(): SET3_RGB[i % len(SET3_RGB)] for i, name in enumerate(unique)}


def fg_rgb(s, rgb):
    if not USE_COLOR or not rgb:
        return s
    r, g, b = rgb
    return f"\033[38;2;{r};{g};{b}m{s}\033[0m"


def host_status(hosts):
    """Return the subset of hosts whose Navidrome port is currently open."""
    hosts = list(dict.fromkeys(hosts))
    if not hosts:
        return set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(hosts)) as pool:
        results = list(pool.map(lambda h: (h, port_open(h, timeout=1.0)), hosts))
    return {h for h, up in results if up}


def list_artists(force_refresh=False, show_host=False, show_offline=False):
    artists = merged_artists(force_refresh=force_refresh)
    if not artists:
        print(dim("no album artists found on " + ", ".join(active_hosts())))
        return
    online = host_status(h for a in artists for h in a["_hosts"])
    cmap = artist_color_map(a["name"] for a in artists)
    name_w = max(len(a["name"]) for a in artists)
    shown = 0
    for i, a in enumerate(artists, 1):
        is_offline = all(h not in online for h in a["_hosts"])
        if is_offline and not show_offline:
            continue
        shown += 1
        n = a.get("albumCount", 0)
        word = "album" if n == 1 else "albums"
        prefix_plain = f"  {str(i).rjust(2)}  "
        count_plain = f"  {str(n).rjust(2)} {word:<6}"
        where_plain = f"  [{', '.join(a['_hosts'])}]" if show_host and not EXPLICIT_HOST else ""
        avail = 80 - len(prefix_plain) - len(count_plain) - len(where_plain)
        w = min(name_w, max(4, avail))
        body = a["name"].ljust(w) if len(a["name"]) <= w else a["name"][:w - 1] + "…"
        if is_offline:
            print(dim(f"{prefix_plain}{body}{count_plain}{where_plain}"))
        else:
            body_c = fg_rgb(body, cmap.get(a["name"].strip().lower()))
            print(f"  {cyan(str(i).rjust(2))}  {body_c}{dim(count_plain)}{dim(where_plain) if where_plain else ''}")
    if not shown:
        print(dim("no online artists (use --show-offline to include cached)"))


def list_albums(artist_word="", force_refresh=False, show_host=False, show_numbers=False, show_offline=False):
    all_al = merged_albums(force_refresh=force_refresh)
    global_idx = {album_key(a): i for i, a in enumerate(all_al, 1)}
    albums = merged_albums(artist_word, force_refresh=force_refresh) if artist_word else all_al
    if not albums:
        print(dim("no albums found on " + ", ".join(active_hosts())))
        return
    online = host_status(h for a in albums for h in a.get("_hosts", [a["_host"]]))
    if not show_offline:
        albums = [a for a in albums if any(h in online for h in a.get("_hosts", [a["_host"]]))]
        if not albums:
            print(dim("no online albums (use --show-offline to include cached)"))
            return
    cmap = artist_color_map(a.get("artist", "") for a in all_al)
    if artist_word:
        names = sorted({a.get("artist", "") for a in albums if a.get("artist")})
        if names:
            print("  " + ", ".join(fg_rgb(bold(n), cmap.get(n.strip().lower())) for n in names))
    aliases = load_aliases()
    nums = [str(global_idx.get(album_key(a), i)) for i, a in enumerate(albums, 1)]
    num_w = max((len(x) for x in nums), default=0)
    al_labels = [alias_for_album(a.get("name"), aliases) for a in albums]
    if show_numbers:
        labels = [f"{n.rjust(num_w)} {al}" if al else n.rjust(num_w) for n, al in zip(nums, al_labels)]
    else:
        labels = [al or n for n, al in zip(nums, al_labels)]
    label_w = max((len(x) for x in labels), default=0)
    for a, lbl in zip(albums, labels):
        yr = str(a.get("year") or "----")
        prefix_plain = f"  {lbl.ljust(label_w)}  {yr}  "
        count_plain = f"  {str(a.get('songCount', 0)).rjust(3)}"
        hosts = a.get("_hosts", [a["_host"]])
        where_plain = f"  [{', '.join(hosts)}]" if show_host and not EXPLICIT_HOST else ""
        who_plain = f" — {a.get('artist', '')}" if not artist_word and a.get("artist") else ""
        avail = 80 - len(prefix_plain) - len(count_plain) - len(where_plain)
        raw = a["name"] + who_plain
        if all(h not in online for h in hosts):
            body = raw + (" " * (avail - len(raw))) if len(raw) <= avail else raw[:avail - 1] + "…"
            print(dim(f"{prefix_plain}{body}{count_plain}{where_plain}"))
            continue
        rgb = cmap.get((a.get("artist") or "").strip().lower())
        if len(raw) <= avail:
            pad = " " * (avail - len(raw))
            if who_plain:
                body_c = f"{a['name']} — {fg_rgb(a.get('artist', ''), rgb)}{pad}"
            else:
                body_c = raw + pad
        else:
            cut = raw[:avail - 1] + "…"
            if who_plain and len(a["name"]) + 3 < len(cut):
                sep_end = len(a["name"]) + 3
                body_c = f"{cut[:sep_end]}{fg_rgb(cut[sep_end:], rgb)}"
            else:
                body_c = cut
        print(f"  {accent(lbl.ljust(label_w))}  {dim(yr)}  {body_c}{dim(count_plain)}{dim(where_plain) if where_plain else ''}")


def split_track_arg(word):
    """Split optional trailing track number, e.g. 'nut 3' -> ('nut', 3)."""
    parts = word.rsplit(None, 1)
    if len(parts) == 2 and parts[1].isdigit() and int(parts[1]) >= 1:
        return parts[0], int(parts[1])
    return word, 1


def resolve_alias(query):
    return load_aliases().get(query.lower(), query)


def play(word="", shuffle=True):
    global HOST, API
    if word:
        query, start_track = split_track_arg(word)
        query = resolve_alias(query)
        playlists = call("getPlaylists").get("playlists", {}).get("playlist", [])
        if any(query.lower() in p.get("name", "").lower() for p in playlists) or query.isdigit():
            chosen = match_one(playlists, query, "playlist")
            songs = call("getPlaylist", id=chosen["id"]).get("playlist", {}).get("entry", [])
            title = chosen["name"]
            launch_mpv(songs, title, shuffle=shuffle if start_track == 1 else False, start_track=start_track)
            return
        albums = merged_albums()
        album_hits = [a for a in albums if query.lower() in a.get("name", "").lower()]
        if len(album_hits) == 1:
            al = album_hits[0]
            online = host_status(al.get("_hosts", [al["_host"]]))
            h, aid = pick_album_source(al, online)
            HOST = h
            API = f"http://{HOST}:4533/rest"
            songs = call_host(h, "getAlbum", id=aid).get("album", {}).get("song", [])
            yr = f" ({al['year']})" if al.get("year") else ""
            launch_mpv(songs, f"{al['name']}{yr}", shuffle=False, album_artist=al.get("artist") or "", start_track=start_track)
            return
        if len(album_hits) > 1:
            err("More than one album matches: " + ", ".join(a["name"] for a in album_hits))
        if not EXPLICIT_HOST and not port_open("alfspark") and switch_to_spark(f"Nothing matches {query} on {HOST}"):
            return play(word, shuffle=shuffle)
        err(f"No playlist or album matches {bold(query)}.")
    else:
        songs = call("getRandomSongs", size=200).get("randomSongs", {}).get("song", [])
        title = "the whole library"
        launch_mpv(songs, title, shuffle=shuffle)


def play_artist(word, shuffle=True):
    global HOST, API
    if not word:
        err(f"Give an artist number or name. See {cyan('nd artists')}.")
    artists = merged_artists()
    if not artists or (not word.isdigit() and not any(word.lower() in a["name"].lower() for a in artists)):
        if not EXPLICIT_HOST and not port_open("alfspark"):
            if switch_to_spark(f"No artist matches {word} on reachable servers"):
                return play_artist(word, shuffle=shuffle)
    artist = match_one(artists, word, "artist")
    albums = merged_albums(artist["name"])
    online = host_status(h for al in albums for h in al.get("_hosts", [al["_host"]]))
    songs = []
    for al in albums:
        h, aid = pick_album_source(al, online)
        HOST = h
        API = f"http://{HOST}:4533/rest"
        songs.extend(call_host(h, "getAlbum", id=aid).get("album", {}).get("song", []))
    launch_mpv(songs, artist["name"], shuffle=shuffle)


def play_album(word, shuffle=False):
    global HOST, API
    if not word:
        err(f"Give an album number or name. See {cyan('nd albums')}.")
    query, start_track = split_track_arg(word)
    query = resolve_alias(query)
    albums = merged_albums()
    if not albums or (not query.isdigit() and not any(query.lower() in a["name"].lower() for a in albums)):
        if not EXPLICIT_HOST and not port_open("alfspark"):
            if switch_to_spark(f"No album matches {query} on reachable servers"):
                return play_album(word, shuffle=shuffle)
    album = match_one(albums, query, "album")
    online = host_status(album.get("_hosts", [album["_host"]]))
    h, aid = pick_album_source(album, online)
    HOST = h
    API = f"http://{HOST}:4533/rest"
    songs = call_host(h, "getAlbum", id=aid).get("album", {}).get("song", [])
    yr = f" ({album['year']})" if album.get("year") else ""
    launch_mpv(songs, f"{album['name']}{yr}", shuffle=shuffle, album_artist=album.get("artist") or "", start_track=start_track)


MUSIC_ROOT = {
    "alfdroid": "music",
    "alfspark": "Music/library",
}


def _strip_year(name):
    return re.sub(r"\s*\(\d{4}\)$", "", name).strip()


def find_album_rel_dir(src, artist, album):
    """Locate the real on-disk '<Artist>/<Album>' folder relative to MUSIC_ROOT[src]."""
    root = MUSIC_ROOT[src]
    r = subprocess.run(
        ["ssh", src, f"find {shlex.quote(root)} -mindepth 2 -maxdepth 2 -type d"],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        err(f"Could not list folders on {bold(src)}: {r.stderr.strip() or f'exit {r.returncode}'}")
    prefix = root.rstrip("/") + "/"
    dirs = []
    for line in r.stdout.splitlines():
        line = line.strip()
        if line.startswith(prefix):
            dirs.append(line[len(prefix):])
        else:
            marker = "/" + prefix
            idx = line.find(marker)
            if idx != -1:
                dirs.append(line[idx + len(marker):])
    art_low = (artist or "").strip().lower()
    alb_low = (album or "").strip().lower()
    art_matches = [d for d in dirs if "/" in d and d.split("/", 1)[0].lower() == art_low]
    if not art_matches:
        art_matches = [d for d in dirs if "/" in d and art_low and art_low in d.split("/", 1)[0].lower()]
    if not art_matches:
        art_matches = dirs
    exact = [d for d in art_matches if _strip_year(d.split("/", 1)[1]).lower() == alb_low]
    if len(exact) == 1:
        return exact[0]
    starts = [d for d in art_matches if _strip_year(d.split("/", 1)[1]).lower().startswith(alb_low)]
    if len(starts) == 1:
        return starts[0]
    sub = [d for d in art_matches if alb_low and alb_low in _strip_year(d.split("/", 1)[1]).lower()]
    if len(sub) == 1:
        return sub[0]
    cands = exact or starts or sub
    if not cands:
        err(f"Could not find folder for {bold(album)} on {bold(src)}.")
    err(f"Multiple folders match {bold(album)} on {bold(src)}: " + ", ".join(cands))


def _render_progress(pct, speed="", eta="", files_txt="", width=36):
    filled = int(round(max(0, min(100, pct)) * width / 100.0))
    bar = fg_rgb("─" * filled, (0x8d, 0xd3, 0xc7)) + dim("─" * (width - filled))
    parts = [f"  {bar}", f"{pct:3d}%"]
    if speed:
        parts.append(speed)
    if files_txt:
        parts.append(files_txt)
    if eta:
        parts.append(f"eta {eta}")
    return "  ".join(parts)


def run_rsync_with_progress(cmd):
    """Run rsync via ssh alfdroid and draw a single-line progress bar."""
    proc = subprocess.Popen(
        ["ssh", "alfdroid", cmd],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    buf = b""
    last_line = ""
    last_files_txt = ""
    last_tot = 0
    pat = re.compile(r"(\d+)%\s+(\S+/s)\s+(\d+:\d+:\d+)(?:.*?(?:to-chk|ir-chk)=(\d+)/(\d+))?")
    fd = proc.stdout.fileno()
    while True:
        chunk = os.read(fd, 512)
        if not chunk:
            break
        buf += chunk
        while b"\r" in buf or b"\n" in buf:
            idx_r = buf.find(b"\r")
            idx_n = buf.find(b"\n")
            idxs = [x for x in (idx_r, idx_n) if x != -1]
            cut = min(idxs)
            raw = buf[:cut].decode("utf-8", "ignore").strip()
            buf = buf[cut + 1:]
            m = pat.search(raw)
            if m:
                pct = int(m.group(1))
                speed = m.group(2)
                eta = m.group(3)
                if eta.startswith("0:"):
                    eta = eta[2:]
                if m.group(4) is not None and m.group(5) is not None:
                    rem, tot = int(m.group(4)), int(m.group(5))
                    last_tot = tot
                    last_files_txt = f"{tot - rem}/{tot}"
                line = _render_progress(pct, speed, eta, last_files_txt)
                if line != last_line:
                    if sys.stdout.isatty():
                        sys.stdout.write("\r\033[K" + line)
                        sys.stdout.flush()
                    last_line = line
    stderr = proc.stderr.read().decode("utf-8", "ignore").strip()
    rc = proc.wait()
    if rc == 0:
        done_txt = f"{last_tot}/{last_tot}" if last_tot else last_files_txt
        done_line = _render_progress(100, files_txt=done_txt)
        if sys.stdout.isatty():
            sys.stdout.write("\r\033[K" + done_line + "\n")
            sys.stdout.flush()
        else:
            print(done_line)
    else:
        if sys.stdout.isatty() and last_line:
            sys.stdout.write("\n")
            sys.stdout.flush()
        if stderr:
            print(dim(stderr))
    return rc


def copy_albums(albums, dest="alfdroid"):
    if dest not in MUSIC_ROOT:
        err(f"Unknown destination host {bold(dest)}. Expected one of: {', '.join(MUSIC_ROOT)}.")
    copied = 0
    for al in albums:
        hosts = al.get("_hosts", [al["_host"]])
        if dest in hosts:
            print(dim(f"  {al['name']} is already on {dest}."))
            continue
        online = host_status(hosts)
        src, _ = pick_album_source(al, online)
        if src not in MUSIC_ROOT:
            err(f"Unknown source host {bold(src)}.")
        if src not in online:
            err(f"Source host {bold(src)} is offline.")
        rel = find_album_rel_dir(src, al.get("artist", ""), al.get("name", ""))
        src_rel = f"{MUSIC_ROOT[src]}/{rel}/"
        dest_rel = f"{MUSIC_ROOT[dest]}/{rel}/"
        dest_parent = posixpath.dirname(f"{MUSIC_ROOT[dest]}/{rel}")
        print(f"{cyan('copy')} {bold(al['name'])} {dim(f'({src} -> {dest})')}")
        rsync_opts = "-as --info=progress2 --no-inc-recursive"
        if src == "alfspark" and dest == "alfdroid":
            cmd = f"mkdir -p {shlex.quote(dest_parent)} && rsync {rsync_opts} {shlex.quote(f'alfspark:{src_rel}')} {shlex.quote(dest_rel)}"
        elif src == "alfdroid" and dest == "alfspark":
            mk = f"mkdir -p {shlex.quote(dest_parent)}"
            cmd = f"ssh alfspark {shlex.quote(mk)} && rsync {rsync_opts} {shlex.quote(src_rel)} {shlex.quote(f'alfspark:{dest_rel}')}"
        else:
            err(f"Unsupported copy direction: {src} -> {dest}.")
        rc = run_rsync_with_progress(cmd)
        if rc != 0:
            err(f"Copy failed for {bold(al['name'])} (exit {rc}).")
        copied += 1
    if copied:
        try:
            call_host(dest, "startScan", timeout=10)
            ok(f"Copied {copied} album{'s' if copied != 1 else ''} to {dest} and started Navidrome scan.")
        except (OSError, RuntimeError, FileNotFoundError, ValueError) as e:
            ok(f"Copied {copied} album{'s' if copied != 1 else ''} to {dest}; scan skipped ({e}).")
    else:
        print(dim("Nothing to copy."))


def cmd_cp(args, dest="alfdroid"):
    if len(args) < 2 or args[0] not in ("album", "artist"):
        err(f"Usage: {cyan('nd cp album <alias|word|#>')} or {cyan('nd cp artist <word|#>')} [--to <host>]")
    kind = args[0]
    word = " ".join(args[1:])
    if kind == "album":
        query = resolve_alias(word)
        album = match_one(merged_albums(), query, "album")
        copy_albums([album], dest=dest)
    else:
        artist = match_one(merged_artists(), word, "artist")
        albums = merged_albums(artist["name"])
        copy_albums(albums, dest=dest)


def main(args):
    global HOST, API, EXPLICIT_HOST
    rest = []
    i = 0
    shuffle_override = None
    force_refresh = False
    show_host = False
    show_numbers = False
    show_offline = False
    dest_host = "alfdroid"
    while i < len(args):
        a = args[i]
        if a in ("--host", "-H"):
            if i + 1 >= len(args):
                err(f"{bold(a)} needs a server name (e.g. alfdroid or alfspark).")
            HOST = args[i + 1]
            API = f"http://{HOST}:4533/rest"
            EXPLICIT_HOST = True
            i += 2
        elif a.startswith("--host="):
            HOST = a.split("=", 1)[1]
            API = f"http://{HOST}:4533/rest"
            EXPLICIT_HOST = True
            i += 1
        elif a == "--to":
            if i + 1 >= len(args):
                err(f"{bold(a)} needs a server name (e.g. alfdroid or alfspark).")
            dest_host = args[i + 1]
            i += 2
        elif a.startswith("--to="):
            dest_host = a.split("=", 1)[1]
            i += 1
        elif a == "--no-shuffle":
            shuffle_override = False
            i += 1
        elif a == "--shuffle":
            shuffle_override = True
            i += 1
        elif a == "--refresh":
            force_refresh = True
            i += 1
        elif a == "--show-host":
            show_host = True
            i += 1
        elif a == "--show-numbers":
            show_numbers = True
            i += 1
        elif a == "--show-offline":
            show_offline = True
            i += 1
        elif a == "--refresh-cache":
            refresh_albums_cache()
            return
        else:
            rest.append(a)
            i += 1
    if not rest or "-h" in rest or "--help" in rest or rest == ["help"]:
        usage()
        return
    if rest == ["setup"]:
        setup()
        return
    ensure_host()
    if rest == ["update"]:
        found = refresh_albums_cache()
        playlists = _fetch_merged_playlists()
        ok(f"Updated cache: {len(found)} complete albums.")
        prompt_missing_aliases(found, playlists)
        return
    if rest in (["list"], ["--list"]):
        list_playlists()
        return
    if rest == ["artists"]:
        list_artists(force_refresh=force_refresh, show_host=show_host, show_offline=show_offline)
        return
    if rest[0] == "albums":
        list_albums(" ".join(rest[1:]), force_refresh=force_refresh, show_host=show_host, show_numbers=show_numbers, show_offline=show_offline)
        return
    if rest[0] == "cp":
        cmd_cp(rest[1:], dest=dest_host)
        return
    if rest[0] == "artist":
        play_artist(" ".join(rest[1:]), shuffle=True if shuffle_override is None else shuffle_override)
        return
    if rest[0] == "album":
        play_album(" ".join(rest[1:]), shuffle=False if shuffle_override is None else shuffle_override)
        return
    if rest[0].startswith("-"):
        err(f"{bold(rest[0])} is not an option of {cyan('nd')}. See {cyan('nd --help')}.")
    shuffle = True if shuffle_override is None else shuffle_override
    if rest[0] == "play":
        play(" ".join(rest[1:]), shuffle=shuffle)
        return
    play(" ".join(rest), shuffle=shuffle)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (KeyboardInterrupt, EOFError):
        print("\n" + dim("cancelled"))
        sys.exit(130)
    except OSError as e:
        err(f"Cannot reach Navidrome at {HOST}:4533 ({e}).")
