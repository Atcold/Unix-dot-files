# tv

Controls a Samsung Tizen TV on the local network using Wake-on-LAN, the Tizen WebSocket remote, and DLNA, and relays Jellyfin movies and episodes for playback. Other tools such as `radiosveglia` import `dlna_play` from `tv.py` and call `tv.py on` / `tv.py off`.

## Install

```sh
ln -s ~/.settings/Scripts/tv/tv.py ~/.local/bin/tv
```

## Configuration

Put local device details in `~/.config/tv/config` (untracked); `~/.config/radiosveglia/config` is also read as a fallback:

```sh
TV_IP=192.0.2.20
TV_LAN_IP=192.0.2.1
TV_PORT=8091
TV_RELAY_PORT=8096
TV_JELLYFIN_URL=http://198.51.100.10:8096
TV_JELLYFIN_API_KEY=<jellyfin-api-key>
RADIOSVEGLIA_TV_MAC=00:00:5E:00:53:00
RADIOSVEGLIA_TV_BROADCAST=192.0.2.255
```

## Usage

```sh
tv on
tv library 883
tv cache 883 1 2
tv play 883 1 1
tv volume 15
tv stop
tv off
tv serve
```

`tv serve` exposes `GET /status`, `GET /library?q=…`, `POST /play`, `POST /cache`, `POST /pause`, `POST /resume`, `POST /seek`, `POST /key`, `POST /stop`, `POST /volume`, and `POST /off` on port `8091`, and relays video on port `8096`.

The TV plays from a copy in `~/.local/share/tv/cache/`, because a live relay from Jellyfin stutters. `POST /play` on an item with no copy starts the copy and answers `202`; `GET /status` lists it under `caching` until it is ready, in about 10 minutes, and `"live": true` plays the relay at once. Playing an episode also starts the copy of the next one. The TV always shows the first subtitle track inside a file, whatever its flags, so a copy whose first audio track is Italian loses its subtitle tracks.
