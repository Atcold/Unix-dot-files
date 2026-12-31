# Gazzettino FVG

Plays the Rai Friuli Venezia Giulia regional radio news (GR Regionale) on a Google Cast speaker and on a Samsung Tizen TV.

## Files

- `radio.bashrc`: resolves the live HLS stream from Rai's relinker (`rainet/1.0`) and casts it with `catt` (IP first, name on the third try, `timeout 20` per call, ANSI colours on interactive terminals).
- `sveglia.bashrc`: provides `sveglia HH:MM [vol]` and `radiosveglia [vol] [min]` using the official daily schedule (Mon–Fri `07:19 12:29 14:59 18:29`, Sat `07:19 12:29 14:29 18:29`, Sun `08:29 12:14 18:29`).
- `tv-relay.py`: transcodes the live HLS stream to HTTP MP3 with `ffmpeg` and starts DLNA playback on a Samsung Tizen TV (which rejects `.m3u8` directly).
- `tv-power.py`: wakes the TV with Wake-on-LAN (`on`) and sends `KEY_POWER` over the Tizen WebSocket API (`off`), saving the one-time pairing token locally.
- `tv-test.sh`: runs the wake, stream, and power-off sequence end to end.
- `service.py`: scheduler and HTTP API (port 8090) for the daily broadcast schedule, per-broadcast target (`mini`, `tv`, `both`, `none`), skip/restore dates, live play/stop/off/move, and status.

## Configuration

Put local device details in `~/.config/gazzettino/config` (untracked):

```sh
GAZZETTINO_MINI_IP=192.0.2.10
GAZZETTINO_MINI_NAME="Bedroom Speaker"
GAZZETTINO_TV_IP=192.0.2.20
GAZZETTINO_TV_MAC=00:00:5E:00:53:00
GAZZETTINO_TV_BROADCAST=192.0.2.255
GAZZETTINO_LAN_IP=192.0.2.1
GAZZETTINO_RELAY_PORT=8765
```

## Usage

```sh
source radio.bashrc && source sveglia.bashrc && radiosveglia
python3 tv-relay.py
uv run --with websockets python3 tv-power.py off
bash tv-test.sh 20
```
