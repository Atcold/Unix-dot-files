#!/usr/bin/env python3
"""nd: my Navidrome library, in the terminal, like radio.

  nd                shuffle the whole library (200 songs) through mpv
  nd <word>         shuffle the playlist whose name contains <word>, e.g. nd salsa
  nd --list         the playlist names on the server

$ND_HOST names the server (alfspark). The login lives in ~/.config/nd/credentials,
two lines: the user, then the password. It speaks the Subsonic API: every playlist
entry is a /rest/stream URL, and mpv plays and seeks them like any file.
"""
import json, os, re, subprocess, sys, urllib.parse, urllib.request

HOST = os.environ.get("ND_HOST", "alfspark")
API = f"http://{HOST}:4533/rest"
CREDS = os.path.expanduser("~/.config/nd/credentials")


def call(path, **params):
    user, password = open(CREDS).read().split("\n", 1)
    q = {"u": user.strip(), "p": password.strip(), "v": "1.16.1", "c": "nd"}
    q.update(params)
    url = f"{API}/{path}?" + urllib.parse.urlencode(q)
    with urllib.request.urlopen(url, timeout=20) as r:
        body = json.load(r)["subsonic-response"]
    if body.get("status") != "ok":
        sys.exit(f"Navidrome said {body.get('error', {}).get('message', 'an error')}")
    return body


def stream_url(song_id):
    user, password = open(CREDS).read().split("\n", 1)
    q = {"u": user.strip(), "p": password.strip(), "v": "1.16.1", "c": "nd", "id": song_id}
    return f"{API}/stream?" + urllib.parse.urlencode(q)


def playlist_urls(song_ids):
    return "\n".join(["#EXTM3U"] + [stream_url(i) for i in song_ids]) + "\n"


def main():
    if not os.path.exists(CREDS):
        sys.exit(f"Put the Navidrome user on line 1 and the password on line 2 of {CREDS}")
    args = sys.argv[1:]
    if args == ["--list"]:
        for p in call("getPlaylists").get("playlists", {}).get("playlist", []):
            print(f"{p['tracks']:>4}  {p['name']}")
        return
    if args:
        word = " ".join(args).lower()
        wanted = [p for p in call("getPlaylists")["playlists"]["playlist"] if word in p["name"].lower()]
        if not wanted:
            sys.exit(f"no playlist matches {word!r}; nd --list shows them")
        if len(wanted) > 1:
            sys.exit("more than one matches: " + ", ".join(p["name"] for p in wanted))
        songs = call("getPlaylist", **{"playlist.id": wanted[0]["id"]})["playlist"]["entry"]
        title = wanted[0]["name"]
    else:
        songs = call("getRandomSongs", size=200)["randomSongs"]["song"]
        title = "the whole library"
    m3u = os.path.expanduser(f"~/.cache/nd-{re.sub(r'\\W+' '_', title)}.m3u")
    os.makedirs(os.path.dirname(m3u), exist_ok=True)
    open(m3u, "w").write(playlist_urls([s["id"] for s in songs]))
    print(f"playing {len(songs)} songs from {title}")
    os.execvp("mpv", ["mpv", "--no-video", "--shuffle", m3u])


if __name__ == "__main__":
    main()
