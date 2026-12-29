# Radio

My stations, from one folder. `radio` plays them in the terminal on the Macs through mpv, and AlfDROID relays and records them on the tailnet, so AlfPHONE listens three minutes behind live out of the droid's tape and rides out a subway run on its buffer.

```sh
radio            # play: a header per station, then a line per piece
radio status     # the droid's service
radio help       # all commands
```

## Keys

- **`1-8`** and letters: jump to a station. **`<`** and **`>`**: step.
- **`9`** and **`0`**: the volume. **`space`**: pause. **`q`**: quit.
- **`c`**: the channels menu, with what each station plays now.
- **`l`**: like the piece.

A piece that plays 30 s goes to `~/.local/share/radio/log.tsv` as date, time, station, and piece.

## Files

- **`radio`**: the command on the Macs. Bare, it plays; `status`, `watch`, `log`, `on`, `off`, `start`, `stop`, `up`, `down`, `restart`, `deploy`, and `logos` look after the droid's service.
- **`radio.m3u`**: the stations, in the order their keys are handed out.
- **`radio.lua`** and **`mpv.conf`**: the mpv script that draws the pane and writes the log, and the profile that loads it.
- **`radio_core.py`**: the rules both sides share: it reads the stations' titles, undoes broken encodings, drops a station's own announcements, and decides when a piece is new. `python3 radio_core.py --selftest` checks them.
- **`radio-server.py`**: the droid's service. One ffmpeg per station re-encodes it to 128 kbit/s MP3 for icecast on :8001 and for a five-minute tape in RAM, and the page and its streams are on :8080. Safari gets HLS from the tape, starting three minutes back; the lock screen names the piece you hear, with its cover from iTunes. Relays sleep fifteen minutes after the last listener.
- **`radio-page.html`**: the page, read fresh on every request, so `radio deploy` ships it without a restart.
- **`logos-dark`**: draws dark versions of the bright station logos; `radio logos` runs it.
- **`boot/radio`**: starts the service and droid-serve, the second Tailscale whose Funnel publishes the homepage and the radio. A request from the internet needs the key in `~/.local/share/radio/key`, given once as `?k=`.
- **`install.sh`**: `./install.sh mac`, `droid`, or `all`, with `--boot` for the boot script and `-y` for a scripted run.

## Settings

- **`$RADIO_M3U`**: a playlist elsewhere. Otherwise the Macs use mpv's config folder and the droid this one.
- **`$RADIO_CORE`**: the shared rules, when they are not next to the script.
- **`~/.local/share/radio/`**: state, logs, and logos, on every machine; likes are in `liked.json` on the droid.
