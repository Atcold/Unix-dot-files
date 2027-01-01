#!/usr/bin/env bash
set -e
dir="$(dirname "$0")"
cfg="${XDG_CONFIG_HOME:-$HOME/.config}/gazzettino/config"
[ -f "$cfg" ] && . "$cfg"
tv_ip="${GAZZETTINO_TV_IP:-192.0.2.20}"
duration="${1:-20}"

echo "[1/4] Sending Wake-on-LAN..."
python3 "$dir/../tv/tv-power.py" on

echo "[2/4] Waiting for TV DLNA/API to come online..."
for i in $(seq 1 30); do
  if curl -fsS --max-time 2 "http://${tv_ip}:9197/dmr" >/dev/null 2>&1; then
    echo "TV is online after ${i}s"
    break
  fi
  sleep 1
done
sleep 2

echo "[3/4] Streaming Rai FVG to TV for ${duration}s..."
python3 "$dir/tv-relay.py" &
relay_pid=$!
sleep "$duration"
kill "$relay_pid" 2>/dev/null || true
wait "$relay_pid" 2>/dev/null || true

echo "[4/4] Turning TV off..."
uv run --with websockets python3 "$dir/../tv/tv-power.py" off
echo "Done."
