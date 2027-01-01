#!/usr/bin/env python3
"""Turn a Samsung Tizen TV on (Wake-on-LAN) or off (WebSocket remote)."""

import asyncio
import base64
import json
import os
import pathlib
import socket
import ssl
import sys
import urllib.parse


def load_config():
    cfg = {}
    path = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config")) / "gazzettino" / "config"
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
    return cfg


_CFG = load_config()
CFG_DIR = pathlib.Path(os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config")) / "gazzettino"
TV_IP = os.environ.get("GAZZETTINO_TV_IP", _CFG.get("GAZZETTINO_TV_IP", "192.0.2.20"))
TV_MAC = os.environ.get("GAZZETTINO_TV_MAC", _CFG.get("GAZZETTINO_TV_MAC", "00:00:5E:00:53:00"))
TV_BROADCAST = os.environ.get("GAZZETTINO_TV_BROADCAST", _CFG.get("GAZZETTINO_TV_BROADCAST", "192.0.2.255"))
TOKEN_FILE = pathlib.Path(os.environ.get("GAZZETTINO_TV_TOKEN_FILE", CFG_DIR / "tv-token.txt"))
CLIENT_NAME = base64.b64encode(b"gazzettino").decode()


def wol():
    mac = bytes.fromhex(TV_MAC.replace(":", ""))
    pkt = b"\xff" * 6 + mac * 16
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    for port in (9, 7):
        s.sendto(pkt, (TV_BROADCAST, port))
    s.sendto(pkt, (TV_IP, 9))
    print(f"WoL sent to {TV_MAC}")


async def send_key(key):
    import websockets

    params = {"name": CLIENT_NAME}
    if TOKEN_FILE.exists():
        params["token"] = TOKEN_FILE.read_text().strip()
    url = f"wss://{TV_IP}:8002/api/v2/channels/samsung.remote.control?{urllib.parse.urlencode(params)}"
    ctx = ssl._create_unverified_context()
    print(f"Connecting to {TV_IP}:8002 (approve prompt on TV if shown)...", flush=True)
    async with websockets.connect(url, ssl=ctx, open_timeout=15) as ws:
        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=30))
        event = msg.get("event")
        print(f"TV response: {event}", flush=True)
        token = msg.get("data", {}).get("token")
        if token:
            TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
            TOKEN_FILE.write_text(token + "\n")
            print(f"Saved token to {TOKEN_FILE}", flush=True)
        if event != "ms.channel.connect":
            raise RuntimeError(f"Unexpected event: {msg}")
        payload = {
            "method": "ms.remote.control",
            "params": {
                "Cmd": "Click",
                "DataOfCmd": key,
                "Option": "false",
                "TypeOfRemote": "SendRemoteKey",
            },
        }
        await ws.send(json.dumps(payload))
        print(f"Sent {key}", flush=True)
        await asyncio.sleep(0.5)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "off"
    if cmd == "on":
        wol()
    elif cmd == "off":
        asyncio.run(send_key("KEY_POWER"))
    else:
        print(f"Usage: {sys.argv[0]} [on|off]", file=sys.stderr)
        sys.exit(2)
