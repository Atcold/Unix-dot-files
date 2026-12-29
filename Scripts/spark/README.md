# spark

`spark` runs a model server on a Kasa smart plug end to end, from any machine, macOS or Termux. It powers the plug through TP-Link's cloud, starts the container that serves a model, opens this machine's ssh tunnel to it, and reports each fact on its own line.

- **`spark s`**: the plug, the tailnet, the service, the tunnel, and the API.
- **`spark on [--wait]`, `off`, `restart`**: power the server through its plug.
- **`spark serve [<model> [server] | tunnel]`**: starts a service, opens the tunnel, and waits for the API; `tunnel` joins a service already running.
- **`spark unserve …`**: stops it; `tunnel` closes only this machine's tunnel.
- **`spark serving`**: what runs on the server.
- **`spark models`**: the model store, numbered, heaviest first.
- **`spark model <n | org/name>`**: what the Hub records: quantization, parameters, base model, and licence.
- **`spark speed`**: tokens per second from a live probe: first token, prefill, and generation.
- **`spark wattage`**: a live chart of the plug's draw.
- **`spark setup`**: the first run, which asks for the names and the TP-Link login.
- **`spark help <cmd>`**: explains any command.

## Install

```sh
ln -s ~/.settings/Scripts/spark/spark.py ~/.local/bin/spark
```

It runs with `uv run --script`, which fetches its one dependency.

## Settings

- **`~/.config/spark/config.toml`**: `model`, `hf`, and a `[models]` table of `[server, local, remote]` triples.
- **TP-Link login**: in the Keychain on macOS, and in `~/.config/spark/credentials.toml` (mode 600) elsewhere.
