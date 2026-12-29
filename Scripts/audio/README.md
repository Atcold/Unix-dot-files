# audio

Single-file tools for recording, listening, fetching, and browsing the self-hosted music library.

- **`spotrec.py`**: records a JSON queue of Spotify tracks from `BlackHole 2ch` into `~/Music/Spotify records/` as 320 kbit/s MP3s. It checks each track's ID, rewinds smartly, chimes in `External Headphones` before the next track, and tags each file with iTunes metadata and cover art.
- **`audio-pipe.py`**: plays `BlackHole 2ch` on `External Headphones` or the speakers while `spotrec.py` records, with the samples untouched. A level from `0.0` to `1.0` sets the headphones' volume without changing the default output.
- **`slsk-fetch.py`**: queues one good copy of each song in a CSV of `artist` and `title` through [slskd](https://github.com/slskd/slskd)'s API, saves what happened to each in `~/.local/state/slsk-fetch/results.csv`, and writes an `.m3u` playlist for Navidrome.
- **`nd.py`**: browses and plays Navidrome's playlists with `mpv`. `nd.lua` gives it coloured output, a legend line, and a `c` track picker.

## Install

```sh
brew install ffmpeg switchaudio-osx mpv
brew install --cask blackhole-2ch
ln -s ~/.settings/Scripts/audio/spotrec.py ~/.local/bin/spotrec
ln -s ~/.settings/Scripts/audio/audio-pipe.py ~/.local/bin/audio-pipe
ln -s ~/.settings/Scripts/audio/slsk-fetch.py ~/.local/bin/slsk-fetch
ln -s ~/.settings/Scripts/audio/nd.py ~/.local/bin/nd
ln -s ~/.settings/Scripts/audio/nd.lua ~/.config/mpv/nd.lua
```

## Settings

- **`~/.config/slsk-fetch/key`**: slskd's API key.
- **`~/.config/nd/credentials`**: Navidrome's login and optional host line, created by `nd setup` (mode `600`).
