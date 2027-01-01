#!/usr/bin/env python3
"""WhatsApp for one tailnet client on :8091, through wacli.

A client sends POST /wacli with a JSON body {"args": ["messages", "search", ...]}; the
server runs `wacli --json <args>` against the store that `sync --follow` keeps current
(see boot-alfdroid/wacli) and answers with wacli's JSON. Send commands and the chat state
commands go through the running sync, which owns the store's lock; a command that the
sync does not take, such as `groups leave`, fails with "store is locked" while it runs.
After a send succeeds, the server marks its chat read, through the message replied or
reacted to when there is one, as replying on the phone does; the answer carries the
outcome as "marked_read". The commands that set up or replace the linked device (accounts, auth, sync, store) and
the flags that pick another store or account are refused.

The config, ~/.config/wacli-server/config.json, holds what stays out of this repo:
  {"allow": ["100.x.y.z", "fd7a:..."]}
Only connections from the addresses in "allow" get an answer; Tailscale signs every
packet with the sending node's key, so a tailnet address identifies its machine.

GET /latest?since=<time> answers every message stored after that time (RFC 3339, such as
2027-01-01T16:00:00Z), oldest first, with its chat, sender, and text, and "latest", the
newest message's time, which the next call can pass as since. It also answers "unread",
every chat WhatsApp marks unread with its count, leaving out groups I have left, and marks each message "unread" when it
is among its chat's newest received messages within that count. It reads only the local
store, so it costs WhatsApp nothing.

GET /media?chat=<jid>&id=<message id> downloads that message's image, audio, video, or
document from WhatsApp and answers with the file itself, with its MIME type; the file is
deleted on the phone once sent.

GET /health answers {"ok": true} to the same clients.

Every request goes to ~/.local/share/wacli/requests.log with its time, caller, request
line, status, and duration. Every answer of 500 or more also goes to
~/.local/share/wacli/errors.log with its time and request line, and an error inside the
server also leaves its traceback there, while the client gets 500 with the error's last
line."""
import http.server
import ipaddress
import json
import socket
import subprocess
import tempfile
import time
import traceback
import urllib.parse
from datetime import datetime
from pathlib import Path

PORT = 8091
CONFIG = Path("~/.config/wacli-server/config.json").expanduser()
WACLI = Path("~/.local/bin/wacli").expanduser()
TIMEOUT = 60
PAGE = 500
ERRORS = Path("~/.local/share/wacli/errors.log").expanduser()
REQUESTS = Path("~/.local/share/wacli/requests.log").expanduser()
REQUESTS.parent.mkdir(parents=True, exist_ok=True)

# Commands that set up or replace the linked device, and flags that pick another store.
BLOCKED = {"accounts", "auth", "sync", "store", "completion"}
RESERVED = ("--store", "--account")

config = json.loads(CONFIG.read_text())
ALLOW = {ipaddress.ip_address(a) for a in config["allow"]}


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
    return any(arg == f or arg.startswith(f + "=") for f in RESERVED)


def wacli(*args):
    """Run wacli with JSON output and return its data."""
    p = subprocess.run([str(WACLI), "--json", *args], capture_output=True,
                       timeout=TIMEOUT, stdin=subprocess.DEVNULL)
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace").strip())
    return json.loads(p.stdout)["data"]


def latest(since):
    """Every message stored after since, oldest first, following wacli's cursor."""
    args = ["messages", "list", "--after", since, "--asc", "--limit", str(PAGE)]
    messages, cursor = [], None
    while True:
        data = wacli(*args, *(["--cursor", cursor] if cursor else []))
        for m in data.get("messages") or []:
            messages.append({"time": m["Timestamp"], "chat": m["ChatJID"],
                             "chat_name": m["ChatName"], "id": m["MsgID"],
                             "sender": m["SenderJID"], "sender_name": m["SenderName"],
                             "from_me": m["FromMe"], "text": m["DisplayText"] or m["Text"],
                             "media_type": m["MediaType"], "caption": m["MediaCaption"],
                             "reaction": m["ReactionEmoji"], "reaction_to": m["ReactionToID"]})
        page = data.get("page") or {}
        cursor = page.get("next_cursor") if page.get("has_more") else None
        if not cursor:
            break
    # WhatsApp keeps an unread count per chat; its newest received messages are the unread ones.
    # A group I left keeps its chat and count but drops out of the group list, so it is skipped.
    groups = {g["JID"] for g in wacli("groups", "list")
              if g["LeftAt"].startswith("0001-")}
    unread = [{"chat": c["jid"], "chat_name": c["name"], "kind": c["kind"],
               "unread_count": c["unread_count"], "archived": c["archived"],
               "muted": bool(c["muted_until"]), "last_message": c["last_message_ts"]}
              for c in wacli("chats", "list", "--unread", "--limit", "1000")
              if c["kind"] != "group" or c["jid"] in groups]
    left = {c["chat"]: c["unread_count"] for c in unread}
    for m in reversed(messages):
        m["unread"] = not m["from_me"] and left.get(m["chat"], 0) > 0
        if m["unread"]:
            left[m["chat"]] -= 1
    return {"since": since, "latest": messages[-1]["time"] if messages else None,
            "last_sync_at": (data.get("source") or {}).get("last_sync_at"),
            "unread": unread, "messages": messages}


def flag(args, name):
    """The value given to a flag, as --name value or --name=value, or None."""
    for i, a in enumerate(args):
        if a == name and i + 1 < len(args):
            return args[i + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return None


def mark_read(args):
    """After a send, mark its chat read: through the message replied or reacted to, if any.
    Answering a chat means it has been seen, as when replying on the phone. Returns the
    outcome for the client, or the error as text, since the send itself already went out."""
    chat = flag(args, "--to")
    if not chat:
        return None
    through = flag(args, "--reply-to") or (flag(args, "--id") if args[1:2] == ["react"] else None)
    try:
        return wacli("chats", "mark-read", "--chat", chat,
                     *(["--through-message-id", through] if through else []))
    except (RuntimeError, subprocess.TimeoutExpired) as e:
        return f"not marked read: {e}"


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
        if url.path == "/media":
            return self.media(urllib.parse.parse_qs(url.query))
        if url.path != "/latest":
            return self.reply(404, {"error": "not found"})
        try:
            since = urllib.parse.parse_qs(url.query)["since"][0]
            assert datetime.fromisoformat(since.replace("Z", "+00:00")).tzinfo
        except (KeyError, ValueError, AssertionError):
            return self.reply(400, {"error": "since must be a time such as 2027-01-01T16:00:00Z"})
        try:
            self.reply(200, latest(since))
        except subprocess.TimeoutExpired:
            self.reply(504, {"error": f"wacli took over {TIMEOUT} s"})
        except RuntimeError as e:
            self.reply(502, {"error": str(e)})

    def media(self, query):
        """Download one message's media into a temporary folder and answer with its bytes."""
        try:
            chat, msg = query["chat"][0], query["id"][0]
        except KeyError:
            return self.reply(400, {"error": "media needs chat and id"})
        with tempfile.TemporaryDirectory() as tmp:
            try:
                info = wacli("media", "download", "--chat", chat, "--id", msg, "--output", tmp + "/")
            except subprocess.TimeoutExpired:
                return self.reply(504, {"error": f"wacli took over {TIMEOUT} s"})
            except RuntimeError as e:
                return self.reply(502, {"error": str(e)})
            data = Path(info["path"]).read_bytes()
        self.status = 200
        self.send_response(200)
        self.send_header("Content-Type", info.get("mime_type") or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Disposition", f'attachment; filename="{Path(info["path"]).name}"')
        self.end_headers()
        self.wfile.write(data)

    def post(self):
        if not self.allowed():
            return
        if self.path != "/wacli":
            return self.reply(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            args = json.loads(self.rfile.read(length))["args"]
            assert isinstance(args, list) and args and all(isinstance(a, str) for a in args)
        except (ValueError, KeyError, TypeError, AssertionError):
            return self.reply(400, {"error": 'body must be {"args": ["messages", ...]}'})
        if args[0] in BLOCKED:
            return self.reply(400, {"error": f"{args[0]} is not served here"})
        if bad := [a for a in args if reserved(a)]:
            return self.reply(400, {"error": f"reserved flags: {bad}"})
        try:
            p = subprocess.run([str(WACLI), "--json", *args], capture_output=True,
                               timeout=TIMEOUT, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return self.reply(504, {"error": f"wacli took over {TIMEOUT} s"})
        if p.returncode == 0 and args[0] == "send":
            self.reply(200, dict(json.loads(p.stdout), marked_read=mark_read(args)))
        elif p.returncode == 0:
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
