#!/usr/bin/env python3
"""nd: my Navidrome library, in the terminal, like radio.

  nd                show this help
  nd play [word]    shuffle the library (200 songs) or the playlist matching <word>
  nd <word>         shorthand for nd play <word>, e.g. nd swing
  nd list           list playlists and track counts
  nd setup          save login to ~/.config/nd/credentials (mode 600)
  nd help           this help (-h, --help)
"""
import getpass, json, os, re, sys, urllib.parse, urllib.request

CREDS = os.path.expanduser("~/.config/nd/credentials")


def saved_host():
    if os.path.exists(CREDS):
        lines = open(CREDS).read().splitlines()
        if len(lines) >= 3 and lines[2].strip():
            return lines[2].strip()
    return "alfdroid"


HOST = os.environ.get("ND_HOST") or saved_host()
API = f"http://{HOST}:4533/rest"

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
    ("play", "[n|word]", "Shuffle the library (200 songs), or playlist <n|word>. Use --no-shuffle for order."),
    ("list", "", "List playlists with numbers and track counts."),
    ("setup", "", "Save login to ~/.config/nd/credentials."),
    ("help", "", "This help (-h, --help)."),
]


def usage():
    print("\n" + accent("nd") + dim(f" — Navidrome on {HOST}:4533, via mpv"))
    print("\n" + bold("Usage"))
    print("  " + cyan("nd") + dim(" [command | word]"))
    print("\n" + bold("Commands"))
    width = max(len(n) for n, _, _ in COMMANDS) + 2
    slots = max(len(x) for _, x, _ in COMMANDS) + 2
    for name, slot, what in COMMANDS:
        print(f"  {cyan(name.ljust(width))}{dim(slot.ljust(slots))}{what}")
    print("\n" + dim(f"$ND_HOST={HOST}  creds: ~/.config/nd/credentials") + "\n")


def setup():
    host = input(f"Navidrome host [{HOST}]: ").strip() or HOST
    user = input("Navidrome user: ").strip()
    password = getpass.getpass("Navidrome password: ")
    if not user or not password:
        err("User and password are both required.")
    os.makedirs(os.path.dirname(CREDS), exist_ok=True)
    fd = os.open(CREDS, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(f"{user}\n{password}\n{host}\n")
    ok(f"Saved credentials for {host} to {CREDS} (mode 600).")


def creds():
    if not os.path.exists(CREDS):
        err(f"No credentials yet. Run {cyan('nd setup')}.")
    lines = open(CREDS).read().splitlines()
    if len(lines) < 2 or not lines[0].strip() or not lines[1]:
        err(f"Expected user on line 1 and password on line 2 of {CREDS}. Run {cyan('nd setup')}.")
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


def list_playlists():
    playlists = call("getPlaylists").get("playlists", {}).get("playlist", [])
    if not playlists:
        print(dim("no playlists on " + HOST))
        return
    for i, p in enumerate(playlists, 1):
        count = str(p.get("songCount", 0)).rjust(4)
        print(f"  {cyan(str(i).rjust(2))}  {p['name']}  {dim(count)}")


def play(word="", shuffle=True):
    if word:
        playlists = call("getPlaylists").get("playlists", {}).get("playlist", [])
        if word.isdigit():
            idx = int(word) - 1
            if not 0 <= idx < len(playlists):
                err(f"No playlist #{word}. See {cyan('nd list')}.")
            wanted = [playlists[idx]]
        else:
            wanted = [p for p in playlists if word.lower() in p["name"].lower()]
        if not wanted:
            err(f"No playlist matches {bold(word)}. See {cyan('nd list')}.")
        if len(wanted) > 1:
            err("More than one matches: " + ", ".join(p["name"] for p in wanted))
        songs = call("getPlaylist", id=wanted[0]["id"]).get("playlist", {}).get("entry", [])
        title = wanted[0]["name"]
    else:
        songs = call("getRandomSongs", size=200).get("randomSongs", {}).get("song", [])
        title = "the whole library"
    if not songs:
        err(f"No songs in {bold(title)}.")
    slug = re.sub(r"\W+", "_", title)
    m3u = os.path.expanduser(f"~/.cache/nd-{slug}.m3u")
    os.makedirs(os.path.dirname(m3u), exist_ok=True)
    open(m3u, "w").write(playlist_urls(songs))
    cmd = ["mpv", "--no-video", "--msg-level=all=error,statusline=status"]
    if shuffle:
        cmd.append("--shuffle")
    lua = os.path.expanduser("~/.config/mpv/nd.lua")
    if os.path.exists(lua):
        safe_title = title.replace(",", " ")
        shuf = "yes" if shuffle else "no"
        cmd += [f"--script={lua}", f"--script-opts=nd-playlist={safe_title},nd-host={HOST},nd-shuffle={shuf}"]
    else:
        print(f"{cyan('playing')} {len(songs)} songs from {bold(title)} ({dim(HOST)})")
    cmd.append(m3u)
    os.execvp("mpv", cmd)


def main(args):
    if not args or "-h" in args or "--help" in args or args == ["help"]:
        usage()
        return
    if args == ["setup"]:
        setup()
        return
    if args in (["list"], ["--list"]):
        list_playlists()
        return
    shuffle = "--no-shuffle" not in args
    rest = [a for a in args if a != "--no-shuffle"]
    if rest and rest[0].startswith("-"):
        err(f"{bold(rest[0])} is not an option of {cyan('nd')}. See {cyan('nd --help')}.")
    if rest and rest[0] == "play":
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
