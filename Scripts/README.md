# Scripts

Standalone utility scripts. Portable across macOS and Linux.

## `spark.py`

Runs AlfSPARK end to end from any machine (macOS or Termux): powers the Kasa smart plug through TP-Link's cloud, starts the container that serves a model, opens this machine's ssh tunnel to it, and reports each fact on its own line.

  spark s                      plug, tailnet, service, tunnel, api
  spark on [--wait] | off | restart
  spark serve [<model> [server] | tunnel]    start a service, open the pipe, wait for the API; tunnel joins one already running
  spark unserve ...                          stop it; tunnel closes only this machine's pipe
  spark serving                what runs on the Spark
  spark models                 the model store, numbered, heaviest first
  spark model <n | org/name>   what the Hub records: quantization, parameters, base model, licence
  spark speed                  tokens per second from a live probe: first token, prefill, generation
  spark wattage                live chart of the plug's draw
  spark setup                  first run: names and the TP-Link login

`spark help <cmd>` explains any command. The config is `~/.config/spark/config.toml` (`model`, `hf`, and a `[models]` table of `[server, local, remote]` triples); the TP-Link login lives in the Keychain on macOS, in `~/.config/spark/credentials.toml` (mode 600) elsewhere. Runs with `uv run --script`, which fetches its one dependency; link it onto the `PATH` as `spark` with `ln -s ~/.settings/Scripts/spark.py ~/.local/bin/spark`.

## `wget-resume.sh`

Resumable `wget` with stall detection. Re-launches `wget` if the file size hasn't grown for ~30 s, so a silently-frozen download (server stops sending bytes but keeps the connection open) doesn't hang forever.

## `pdf-show`

Opens PDFs side by side on the screen next to the terminal:

    pdf-show a.pdf [b.pdf …]

By day the files open in Skim, which reloads itself on every rebuild. After sunset they open in Preview with View ▸ Use Dark Appearance for PDF, after every Preview document is closed, because Preview names windows by file name alone. Night falls by the time zone's own sunrise and sunset (a NOAA approximation; cities for New York and Rome). The script finds the screen beside the one holding the Terminal, lays the windows in a grid of columns at least ~720 px wide, and prints which app took the files.

## `radio/`

The terminal radio player and the always-on streaming service share this folder. `radio` plays locally; `radio status`, `watch`, and `deploy` manage the server. See [radio/README.md](radio/README.md).

## `slides/`

`slides` shows a deck of slides in one tmux pane and runs its commands in a shell in another. See [slides/README.md](slides/README.md).

## `pane-send/`

`pane-send` types into the side pane of the caller's tmux window, and only after checking that the shell prompt or the expected program is in front. See [pane-send/README.md](pane-send/README.md).

## `besagent-watch/`

A root launch daemon that restarts BigFix's agent every 20 minutes if its memory footprint has passed 200 MB, because the agent leaks memory. See [besagent-watch/README.md](besagent-watch/README.md).

## `cucina/`

`cucina` searches recipe titles and previews ingredients and preparation details. ‘Mostra qui’ opens cooking cards on this device; ‘Invia al tablet’ selects them on the listening tablet. The browser interface and terminal picker use the same service. See [cucina/README.md](cucina/README.md).

## `audio/`

Single-file tools for the self-hosted music library: `audio-pipe.py` (listen while recording), `spotrec.py` (record Spotify tracks from BlackHole), `nd.py` (Navidrome CLI), and `slsk-fetch.py` (queue songs through slskd's API and write `.m3u` playlists). See [audio/README.md](audio/README.md).

## `deskreen-patch/`

Rebuilds Deskreen CE as a dark, Retina second screen for one known Mac, from the installer Homebrew caches, and signs it with a local identity so its Screen Recording permission survives rebuilds. See [deskreen-patch/README.md](deskreen-patch/README.md).

## `maclink.py`

Checks the TB/Ethernet, Wi-Fi, and Tailnet links between two Macs (with parallel pings and coloured, aligned output), sets manual IPv4 addresses on `Thunderbolt Bridge` or an active `USB Ethernet` service, and optionally adds `<localhost>-tb` entries to `/etc/hosts` on both Macs with `--hosts` (override with `--local-name` and `--peer-name`). Link it onto the `PATH` as `maclink` with `ln -s ~/.settings/Scripts/maclink.py ~/.local/bin/maclink`.

  maclink [peer] [--detail]                             check TB/Ethernet, Wi-Fi, and Tailnet
  maclink set-tb <local-ip> <peer> <peer-ip> [--hosts]  set Thunderbolt Bridge IPs (and /etc/hosts)
  maclink set-usb <local-ip> <peer> <peer-ip>           set manual USB Ethernet IPs
