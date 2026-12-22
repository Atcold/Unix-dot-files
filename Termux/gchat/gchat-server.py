#!/usr/bin/env python3
"""Google Chat for one tailnet client on :8090, through gog.

A client sends POST /gog with a JSON body {"args": ["chat", ...]}; the server runs
`gog <args>` for the one account named in the config, with JSON output, and answers
with gog's JSON. gog only runs its `chat` commands here, and the server keeps the
account, the OAuth client, and gog's command filter to itself, so a client can read
and send Chat messages and nothing else.

The config, ~/.config/gchat/config.json, holds what stays out of this repo:
  {"account": "...", "client": "...", "allow": ["100.x.y.z", "fd7a:..."]}
Only connections from the addresses in "allow" get an answer; Tailscale signs every
packet with the sending node's key, so a tailnet address identifies its machine.
gog's keyring password is read from ~/.config/gogcli/keyring-password.

GET /latest?since=<time> answers every message written after that time (RFC 3339, such
as 2026-12-16T19:01:45Z), oldest first, with its space, thread, sender name, and text,
and "latest", the newest message's time, which the next call can pass as since. Chat's
own space list carries each space's last activity, which gog's `chat spaces list`
leaves out, so the server asks for it through `gog api call` and reads only the spaces
that changed: a quiet half hour costs one call to Google.

GET /health answers {"ok": true} to the same clients.

Every request goes to ~/.local/share/gchat/requests.log with its time, caller, request
line, status, and duration. Every answer of 500 or more also goes to
~/.local/share/gchat/errors.log with its time and request line, and an error inside the
server also leaves its traceback there, while the client gets 500 with the error's last
line."""
import http.server
import ipaddress
import json
import os
import re
import socket
import subprocess
import time
import traceback
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

PORT = 8090
CONFIG = Path("~/.config/gchat/config.json").expanduser()
KEYRING_PASSWORD = Path("~/.config/gogcli/keyring-password").expanduser()
GOG = Path("~/.local/bin/gog").expanduser()
TIMEOUT = 60
ERRORS = Path("~/.local/share/gchat/errors.log").expanduser()
REQUESTS = Path("~/.local/share/gchat/requests.log").expanduser()
REQUESTS.parent.mkdir(parents=True, exist_ok=True)

# Flags that would change whose data gog touches or which commands it allows.
RESERVED = ("-a", "--account", "--client", "--access-token", "--home",
            "--enable-commands", "--enable-commands-exact", "--disable-commands")

config = json.loads(CONFIG.read_text())
ALLOW = {ipaddress.ip_address(a) for a in config["allow"]}
ENV = dict(os.environ, GOG_KEYRING_BACKEND="file",
           GOG_KEYRING_PASSWORD=KEYRING_PASSWORD.read_text().strip())


def log_error(text):
    """Append one error, with the time, to the error log."""
    ERRORS.parent.mkdir(parents=True, exist_ok=True)
    with ERRORS.open("a") as f:
        f.write(f"{datetime.now().astimezone():%F %T %z} {text.rstrip()}\n")


def peer(address):
    """The caller's address, with an IPv4 caller on the dual-stack socket unwrapped."""
    ip = ipaddress.ip_address(address.split("%")[0])
    return ip.ipv4_mapped or ip


def reserved(arg):
    return any(arg == f or arg.startswith(f + "=") for f in RESERVED) or (
        arg.startswith("-a") and not arg.startswith("--"))


def when(stamp):
    """A Chat time as a datetime. Google writes up to nine decimals; Python reads six."""
    stamp = re.sub(r"(\.\d{6})\d+", r"\1", stamp.replace("Z", "+00:00"))
    return datetime.fromisoformat(stamp)


def gog(*args):
    """Run gog for the configured account and return its JSON."""
    cmd = [str(GOG), "--account", config["account"], "--client", config["client"],
           "--json", "--no-input", *args]
    p = subprocess.run(cmd, capture_output=True, env=ENV, timeout=TIMEOUT)
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace").strip())
    return json.loads(p.stdout or "{}")


def changed_spaces(since):
    """Spaces whose last message is newer than since, with Chat's last-activity field."""
    spaces, token = [], ""
    while True:
        params = {"pageSize": 1000, "fields":
                  "spaces(name,displayName,spaceType,lastActiveTime),nextPageToken"}
        if token:
            params["pageToken"] = token
        data = gog("api", "call", "chat", "v1", "spaces.list", "--params", json.dumps(params))
        spaces += [s for s in data.get("spaces") or []
                   if s.get("lastActiveTime") and when(s["lastActiveTime"]) > since]
        token = data.get("nextPageToken")
        if not token:
            return spaces


def new_messages(space, since):
    """The messages of one space written after since, as gog lists them, with names."""
    out, page = [], ""
    while True:
        args = ["chat", "messages", "list", space["name"], "--max", "100",
                "--order", "createTime desc"]
        if page:
            args += ["--page", page]
        data = gog(*args)
        for m in data.get("messages") or []:
            if when(m["createTime"]) <= since:
                return out
            out.append({"time": m["createTime"], "space": space["name"],
                        "space_name": space.get("displayName", ""),
                        "space_type": space.get("spaceType", ""),
                        "thread": m.get("thread", ""), "message": m.get("resource", ""),
                        "sender": m.get("sender", ""), "text": m.get("text", "")})
        page = data.get("nextPageToken")
        if not page:
            return out


def latest(since):
    spaces = changed_spaces(since)
    with ThreadPoolExecutor(max_workers=4) as pool:
        messages = [m for ms in pool.map(lambda s: new_messages(s, since), spaces) for m in ms]
    messages.sort(key=lambda m: when(m["time"]))
    return {"since": since.isoformat().replace("+00:00", "Z"),
            "latest": messages[-1]["time"] if messages else None,
            "spaces": len(spaces), "messages": messages}


class Handler(http.server.BaseHTTPRequestHandler):
    def reply(self, code, body):
        self.status = code
        if code >= 500:
            error = body.get("error") if isinstance(body, dict) else ""
            log_error(f"{self.command} {self.path} -> {code}: {error}")
        data = json.dumps(body).encode() if not isinstance(body, bytes) else body
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        if peer(self.client_address[0]) in ALLOW:
            return True
        self.reply(403, {"error": "forbidden"})
        return False

    def guarded(self, handle):
        started, self.status = time.monotonic(), None
        try:
            handle()
        except Exception as e:
            log_error(f"{self.command} {self.path} raised\n{traceback.format_exc()}")
            try:
                self.reply(500, {"error": f"{type(e).__name__}: {e}"})
            except OSError:
                pass
        finally:
            with REQUESTS.open("a") as f:
                f.write(f"{datetime.now().astimezone():%F %T %z} {peer(self.client_address[0])} "
                        f"{self.command} {self.path} {self.status} {time.monotonic() - started:.1f}s\n")

    def do_GET(self):
        self.guarded(self.get)

    def do_POST(self):
        self.guarded(self.post)

    def get(self):
        if not self.allowed():
            return
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/health":
            return self.reply(200, {"ok": True})
        if url.path != "/latest":
            return self.reply(404, {"error": "not found"})
        try:
            since = when(urllib.parse.parse_qs(url.query)["since"][0])
            assert since.tzinfo
        except (KeyError, ValueError, AssertionError):
            return self.reply(400, {"error": "since must be a time such as 2026-12-16T19:01:45Z"})
        try:
            self.reply(200, latest(since))
        except subprocess.TimeoutExpired:
            self.reply(504, {"error": f"gog took over {TIMEOUT} s"})
        except RuntimeError as e:
            self.reply(502, {"error": str(e)})

    def post(self):
        if not self.allowed():
            return
        if self.path != "/gog":
            return self.reply(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            args = json.loads(self.rfile.read(length))["args"]
            assert isinstance(args, list) and all(isinstance(a, str) for a in args)
        except (ValueError, KeyError, TypeError, AssertionError):
            return self.reply(400, {"error": 'body must be {"args": ["chat", ...]}'})
        if not args or args[0] != "chat":
            return self.reply(400, {"error": "only chat commands"})
        if bad := [a for a in args if reserved(a)]:
            return self.reply(400, {"error": f"reserved flags: {bad}"})
        cmd = [str(GOG), "--account", config["account"], "--client", config["client"],
               "--enable-commands", "chat", "--json", "--no-input", *args]
        try:
            p = subprocess.run(cmd, capture_output=True, env=ENV, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            return self.reply(504, {"error": f"gog took over {TIMEOUT} s"})
        if p.returncode == 0:
            self.reply(200, p.stdout)
        else:
            self.reply(502, {"error": p.stderr.decode(errors="replace").strip(),
                             "exit": p.returncode})

    def log_message(self, fmt, *args):
        pass


class Server(http.server.ThreadingHTTPServer):
    address_family = socket.AF_INET6

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


if __name__ == "__main__":
    Server(("::", PORT), Handler).serve_forever()
