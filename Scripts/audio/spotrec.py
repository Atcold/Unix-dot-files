#!/usr/bin/env python3
"""spotrec --tape: record my whole queue as one continuous session.

  spotrec --tape tape-queue.json

For each song: load it (a throwaway track first, so loading always starts a
fresh song), rewind to 0 with the one AppleScript that works, kick play with
the real media key (key code 164, the keyboard, which Spotify always obeys),
then wait for the verified position from 0 and the song's real length while
one ffmpeg tapes BlackHole throughout. Length check per song; nothing else is
trusted. Output: ~/Music/Spotify records/<Artist>/<Artist> - <Title>.mp3
"""
import json, os, re, subprocess, sys, tempfile, time, urllib.parse, urllib.request

OUT = os.path.expanduser("~/Music/Spotify records")
DEVICE = "BlackHole 2ch"
PAD_BEFORE, PAD_AFTER, TOLERANCE = 1.5, 2.0, 0.12
THROWAWAY = "spotify:track:0UOzQ48NbBEcaCtvE0Mm5v"  # For Elise, 6 s of silence-ish, never in the list

_TTY = sys.stdout.isatty()
def _c(code, text):
    return f"\033[{code}m{text}\033[0m" if _TTY else text


def _fmt(sec):
    s = max(0, int(round(sec)))
    return f"{s // 60}:{s % 60:02d}"


def run(args, **kw):
    return subprocess.run(args, capture_output=True, text=True, **kw)


def ascript(*lines):
    return run(["osascript"] + sum((["-e", l] for l in lines), [])).stdout.strip()


def media_key():
    run(["osascript", "-e",
         'tell application "System Events" to key code 164'])  # play/pause, hardware key


def blackhole_index():
    out = run(["ffmpeg", "-hide_banner", "-f", "avfoundation",
               "-list_devices", "true", "-i", ""]).stderr
    m = re.findall(r"\[(\d+)\] " + re.escape(DEVICE), out)
    if not m:
        sys.exit(f"{DEVICE} not in ffmpeg's audio list")
    return m[0]


def duration(path):
    out = run(["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", path]).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def fetch_itunes_meta(artist, title, want_ms):
    """Look up album, year, genre, track number, and 600x600 cover art on iTunes."""
    def _query(term):
        q = urllib.parse.urlencode({"term": term, "entity": "song", "limit": 8})
        req = urllib.request.Request(f"https://itunes.apple.com/search?{q}",
                                     headers={"User-Agent": "spotrec/1.0"})
        return json.load(urllib.request.urlopen(req, timeout=15)).get("results", [])

    try:
        results = _query(f"{artist} {title}") or _query(title)
    except Exception:
        return None
    if not results:
        return None
    title_l = title.lower()
    artist_l = artist.lower().split("&")[0].split(",")[0].strip()

    def score(r):
        dt = abs(r.get("trackTimeMillis", 0) - want_ms) / 1000.0
        rt = r.get("trackName", "").lower()
        ra = r.get("artistName", "").lower()
        t_ok = title_l[:10] in rt or rt[:10] in title_l
        a_ok = artist_l[:6] in ra
        return (0 if (t_ok and a_ok) else (1 if t_ok else 2), dt)

    best = min(results, key=score)
    if abs(best.get("trackTimeMillis", 0) - want_ms) > 25000 and artist_l[:6] not in best.get("artistName", "").lower():
        return None
    return best


def embed_meta(path, artist, title, want_ms):
    """Embed iTunes metadata and cover art losslessly; returns label string or None."""
    hit = fetch_itunes_meta(artist, title, want_ms)
    if not hit:
        return None
    album = hit.get("collectionName", "")
    year = (hit.get("releaseDate") or "")[:4]
    genre = hit.get("primaryGenreName", "")
    tn, tc = hit.get("trackNumber"), hit.get("trackCount")
    art_url = (hit.get("artworkUrl100") or "").replace("100x100bb", "600x600bb")
    with tempfile.TemporaryDirectory() as tmp:
        art_path = os.path.join(tmp, "cover.jpg")
        has_art = False
        if art_url:
            try:
                urllib.request.urlretrieve(art_url, art_path)
                has_art = os.path.exists(art_path) and os.path.getsize(art_path) > 1000
            except Exception:
                has_art = False
        out_tmp = path + ".tag.mp3"
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", path]
        if has_art:
            cmd += ["-i", art_path, "-map", "0:a", "-map", "1:v", "-c", "copy",
                    "-disposition:v:0", "attached_pic",
                    "-metadata:s:v", "title=Album cover",
                    "-metadata:s:v", "comment=Cover (front)"]
        else:
            cmd += ["-map", "0:a", "-c", "copy"]
        cmd += ["-id3v2_version", "3", "-metadata", f"artist={artist}",
                "-metadata", f"title={title}", "-metadata", f"album={album}"]
        if year:
            cmd += ["-metadata", f"date={year}"]
        if genre:
            cmd += ["-metadata", f"genre={genre}"]
        if tn:
            cmd += ["-metadata", f"track={tn}/{tc}" if tc else f"track={tn}"]
        cmd.append(out_tmp)
        if run(cmd).returncode == 0 and os.path.exists(out_tmp) and os.path.getsize(out_tmp) > 10000:
            os.replace(out_tmp, path)
            return f"{album} ({year})" if year else album
        if os.path.exists(out_tmp):
            os.remove(out_tmp)
    return None


def safe(name):
    return re.sub(r'[/:*?"<>|]', " - ", name).strip()


def chime():
    """Play a short cue directly on External Headphones (never BlackHole 2ch)
    so the user knows before Spotify takes focus."""
    py = os.path.expanduser("~/Work/Scratch/self-hosting/record/venv/bin/python")
    if not os.path.exists(py):
        return
    code = (
        "import numpy as np, sounddevice as sd;"
        "names=[d['name'] or '' for d in sd.query_devices()];"
        "out=next((i for i,n in enumerate(names) if n.startswith('External Headphones')),None);"
        "t=np.linspace(0,0.3,int(48000*0.3),False);"
        "w=(0.8*np.sin(2*np.pi*880*t)*np.hanning(len(t))).astype('float32');"
        "out is not None and (sd.play(w,48000,device=out),sd.wait())"
    )
    run([py, "-c", code])


def play_from_zero(song_id):
    """Load the song fresh and get it playing from 0; returns elapsed position
    in seconds on proof, or None on failure. Tries background open (-g) first
    so Spotify never steals keyboard focus; chimes on External Headphones
    before falling back to activate."""
    want_id = f"spotify:track:{song_id}"
    for attempt in range(6):
        chime()
        time.sleep(1.0)
        if attempt == 0:
            run(["open", "-g", want_id])
            time.sleep(1.5)
        else:
            ascript('tell application "Spotify" to activate',
                    'delay 0.5',
                    f'tell application "Spotify" to open location "{want_id}"',
                    'delay 1.2')
        cur_id = ascript('tell application "Spotify" to get id of current track')
        if cur_id != want_id:
            continue
        state = ascript('tell application "Spotify" to get player state')
        pos = float(ascript('tell application "Spotify" to get player position') or -1)
        if state == "playing" and 0 <= pos <= 5.0:
            return pos
        if pos > 5.0:
            chime()
            time.sleep(1.0)
            ascript('tell application "Spotify" to activate',
                    'tell application "Spotify" to set player position to 0',
                    'delay 0.5',
                    'tell application "Spotify" to play')
            time.sleep(0.8)
            cur_id = ascript('tell application "Spotify" to get id of current track')
            state = ascript('tell application "Spotify" to get player state')
            pos = float(ascript('tell application "Spotify" to get player position') or -1)
            if cur_id == want_id and state == "playing" and 0 <= pos <= 8.0:
                return pos
        else:
            chime()
            time.sleep(1.0)
            ascript('tell application "Spotify" to activate',
                    'tell application "Spotify" to play')
            time.sleep(0.8)
    return None


def main():
    songs = json.load(open(sys.argv[1])) if len(sys.argv) > 1 else []
    run(["SwitchAudioSource", "-s", DEVICE, "-t", "output"])
    idx = blackhole_index()
    os.makedirs(OUT, exist_ok=True)
    tape = "/tmp/spotrec-tape.wav"
    total = sum(s["ms"] for s in songs) / 1000 + 6 * len(songs) + 600
    ff = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                           "-f", "avfoundation", "-i", f"none:{idx}",
                           "-t", f"{total:.0f}", "-c:a", "pcm_s16le", tape])
    done, fails = 0, []
    todo_idx = 0
    todo_total = sum(
        1 for s in songs
        if not (os.path.exists(os.path.join(OUT, safe(s["artist"]), safe(s["artist"]) + " - " + safe(s["title"]) + ".mp3"))
                and duration(os.path.join(OUT, safe(s["artist"]), safe(s["artist"]) + " - " + safe(s["title"]) + ".mp3")) > 5)
    )
    try:
        for s in songs:
            want = s["ms"] / 1000
            target = os.path.join(OUT, safe(s["artist"]), safe(s["artist"]) + " - " + safe(s["title"]) + ".mp3")
            if os.path.exists(target) and duration(target) > 5:
                print(f"{_c('36', 'skip')} (have it): {s['artist']} - {s['title']}", flush=True)
                continue
            todo_idx += 1
            print(f"{_c('33', 'recording')} [{todo_idx}/{todo_total}] {s['artist']} - {s['title']} ({_fmt(want)}) ...", flush=True)
            pos = play_from_zero(s["id"])
            if pos is None:
                print(f"{_c('31;1', 'FAIL start')}: {s['artist']} - {s['title']}", flush=True)
                fails.append(s)
                continue
            start = max(0.0, duration(tape) - pos - 0.5)
            deadline = time.time() + want + PAD_AFTER + 30
            while time.time() < deadline:
                elapsed = duration(tape) - start
                if elapsed >= want + PAD_AFTER:
                    break
                if _TTY:
                    left = max(0.0, want - elapsed)
                    print(f"\r  {_fmt(elapsed)} / {_fmt(want)}  (-{_fmt(left)})  ", end="", flush=True)
                time.sleep(1.0)
            if _TTY:
                print("\r\033[2K", end="", flush=True)
            ascript('tell application "Spotify" to pause')
            end = duration(tape)
            got = end - start
            if abs(got - want) > max(3.0, want * TOLERANCE):
                print(f"{_c('31;1', 'FAIL length')} {_fmt(got)} / want {_fmt(want)}: {s['artist']} - {s['title']}", flush=True)
                fails.append(s)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            cut = target + ".part.mp3"
            run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                 "-ss", f"{start:.2f}", "-t", f"{got:.2f}", "-i", tape,
                 "-c:a", "libmp3lame", "-b:a", "320k",
                 "-metadata", f"artist={s['artist']}", "-metadata", f"title={s['title']}",
                 "-metadata", "album=Spazam records", cut])
            if duration(cut) > want * 0.8:
                os.replace(cut, target)
                tag = embed_meta(target, s["artist"], s["title"], int(s["ms"]))
                suffix = f"  [{tag}]" if tag else ""
                done += 1
                print(f"{_c('32;1', 'ok')} {_fmt(got)} / {_fmt(want)}: {s['artist']} - {s['title']}{suffix}", flush=True)
            else:
                os.remove(cut)
                print(f"{_c('31;1', 'FAIL cut')}: {s['artist']} - {s['title']}", flush=True)
                fails.append(s)
    except KeyboardInterrupt:
        print(f"\n{_c('33', 'stopped')}")
    finally:
        ff.terminate()
        ff.wait(timeout=5)
        ascript('tell application "Spotify" to pause')
        run(["SwitchAudioSource", "-s", "External Headphones", "-t", "output"])
    summary_color = "32;1" if not fails else "33;1"
    print(f"{_c(summary_color, 'tape done')}: {done} recorded, {len(fails)} failed")
    for s in fails:
        print("   ", s["artist"] + " - " + s["title"])


if __name__ == "__main__":
    main()
