# audio

Single-file tools for recording, listening, fetching, and browsing the self-hosted music library.

- **`audio-pipe.py`**: forwards `BlackHole 2ch` to `External Headphones` (or speakers) while `spotrec.py` records, passing samples untouched. Pass a level from `0.0` to `1.0` to set the headphone hardware volume through CoreAudio without changing the default output.
- **`spotrec.py`**: records a JSON queue of Spotify tracks from `BlackHole 2ch` into `~/Music/Spotify records/` as 320 kbps MP3s with live `m:ss` countdown, ANSI colours, track-ID verification, smart rewind, clean `^C` exit, an `External Headphones` chime before switching tracks, and automatic iTunes metadata and cover-art tagging (`ffmpeg -c copy`).
- **`nd.py`**: browses and plays playlists from Navidrome (`~/.config/nd/credentials`).
- **`slsk-fetch.py`**: queues one good copy of each song in a CSV list (`artist`, `title`) through [slskd](https://github.com/slskd/slskd)'s API (`~/.config/slsk-fetch/key`), saves outcomes to `~/.local/state/slsk-fetch/results.csv`, and writes an `.m3u` playlist for Navidrome.

## Install

    ln -s ~/.settings/Scripts/audio/audio-pipe.py ~/.local/bin/audio-pipe
    ln -s ~/.settings/Scripts/audio/spotrec.py ~/.local/bin/spotrec
    ln -s ~/.settings/Scripts/audio/nd.py ~/.local/bin/nd
    ln -s ~/.settings/Scripts/audio/slsk-fetch.py ~/.local/bin/slsk-fetch
