# gchat

Google Chat for the agent Muse, served on port 8090 through `gog`, the Google command-line client.

```
curl -X POST http://alfdroid:8090/gog -d '{"args": ["chat", "spaces", "list"]}'
curl 'http://alfdroid:8090/latest?since=2026-12-16T19:01:45Z'
```

- **`POST /gog`** runs `gog chat …` with the given arguments and answers with its JSON.
- **`GET /latest?since=`** answers every message after that time, in every chat, with sender names. It opens only the spaces whose last activity is newer, so a quiet check costs one call to Google.
- **`GET /health`** answers `{"ok": true}`.

Only the tailnet addresses in the config get an answer. Every request is appended to `~/.local/share/gchat/requests.log` with its time, caller, path, status, and duration. Every answer of 500 or more is appended to `~/.local/share/gchat/errors.log` with its time and request, together with the traceback when the server itself failed.

## Install

`gog` is built on the phone, because its Linux build dies on a system call Android forbids:

```
pkg install golang
GOBIN=~/.local/bin go install github.com/openclaw/gogcli/cmd/gog@v0.48.3
```

## Settings

- **`~/.config/gogcli`**: the `gog` login, copied from a Mac, with the keyring password in `keyring-password`.
- **`~/.config/gchat/config.json`**: `{"account": …, "client": …, "allow": [addresses]}`.
