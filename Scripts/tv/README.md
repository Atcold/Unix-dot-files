# TV

Controls a Samsung Tizen TV on the local network using Wake-on-LAN, the Tizen WebSocket remote, and DLNA. Other tools such as `gazzettino` import `dlna.py` and call `tv-power.py`.

## Files

- `dlna.py`: shared config loader and DLNA SOAP helpers (`dlna_play`, `dlna_stop`, `dlna_set_volume`).
- `tv-power.py`: wakes the TV with Wake-on-LAN (`on`) and sends `KEY_POWER` over the Tizen WebSocket API (`off`), saving the one-time pairing token locally.
- `tv-play.py`: relays a single Jellyfin static video stream over the LAN (forwarding HTTP `Range` headers) and starts DLNA playback on the TV.
- `tv-service.py`: HTTP API (default port `8091`) and LAN relay (port `8096`) for searching Jellyfin and playing movies or episodes on the TV (`GET /status`, `GET /library?q=…`, `POST /play`, `POST /stop`, `POST /volume`, `POST /off`).

## Configuration

Put local device details in `~/.config/tv/config` (untracked); `~/.config/gazzettino/config` is also checked as a fallback:

```sh
TV_IP=192.0.2.20
TV_LAN_IP=192.0.2.1
TV_PORT=8091
TV_RELAY_PORT=8096
TV_JELLYFIN_URL=http://198.51.100.10:8096
TV_JELLYFIN_API_KEY=<jellyfin-api-key>
GAZZETTINO_TV_MAC=00:00:5E:00:53:00
GAZZETTINO_TV_BROADCAST=192.0.2.255
```

## Usage

```sh
python3 tv-power.py on
python3 tv-play.py <jellyfin-item-id> "Episode title"
curl -s http://127.0.0.1:8091/library?q=883
curl -s -X POST http://127.0.0.1:8091/play -d '{"query":"883","season":1,"episode":1}'
```
