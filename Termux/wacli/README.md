# wacli

WhatsApp for the agent Muse, served on port 8091 through `wacli`, a WhatsApp command-line client that links to the account as a WhatsApp Web device and keeps the messages in a local SQLite store.

```
curl -X POST http://alfdroid:8091/wacli -d '{"args": ["messages", "search", "picnic"]}'
curl 'http://alfdroid:8091/latest?since=2027-01-01T16:00:00Z'
```

- **`POST /wacli`** runs `wacli --json …` with the given arguments and answers with its JSON. After a send, it marks the chat read through the message replied or reacted to, as replying on the phone does. The commands that set up the linked device (`accounts`, `auth`, `sync`, `store`) are refused.
- **`GET /latest?since=`** answers every message stored after that time, in every chat, oldest first, with chat and sender names, and the chats WhatsApp marks unread with their counts. Each message says whether it is unread. It reads only the local store.
- **`GET /media?chat=&id=`** answers with one message's image, audio, video, or document, downloaded from WhatsApp.
- **`GET /health`** answers `{"ok": true}`.

`boot-alfdroid/wacli` keeps the store current with `wacli sync --follow`, which holds the store's lock. Sends and chat state changes go through it; a command it does not take, such as `groups leave`, fails with "store is locked" until the sync stops. On the Macs, `Scripts/wacli` runs every command on the phone over SSH.

Only the tailnet addresses in the config get an answer. Requests go to `~/.local/share/wacli/requests.log`, answers of 500 or more to `errors.log` beside it, and the sync's output to `sync.log`.

## Install

`wacli` is built on the phone with full-text search, then linked once from WhatsApp → Linked devices:

```
pkg install golang
GOBIN=~/.local/bin go install -tags sqlite_fts5 github.com/openclaw/wacli/cmd/wacli@v0.31.0
wacli auth
```

## Settings

- **`~/.wacli`**: the linked device's session and the message store.
- **`~/.config/wacli-server/config.json`**: `{"allow": [addresses]}`.
