# cucina

Search GialloZafferano's recipes and cook from one card per step. The first card shows the photo, servings, times, ingredients, and notes; each following card shows one step. Turn pages with a tap, a click, or the arrow keys.

```sh
cucina palline cocco    # fuzzy title search in the terminal, using fzf
cucina web              # search and cook in this browser
cucina tablet           # open the tablet's page, which shows what the terminal sends
cucina --help           # all commands
```

## Install

On the server, which runs Termux and stays on:

```sh
python3 install.py --host 0.0.0.0 --boot
cucina up
```

On a Mac:

```sh
python3 install.py --url http://recipe-server:8082
```

The server needs Python 3.10 or later and nothing else; the terminal picker also needs `fzf`. Termux:Boot starts the server after a reboot, and `cucina status`, `down`, and `restart` manage it.

## Settings

- **`~/.config/cucina/config.json`**: the client's `url`, and the server's `host` and `port`; `CUCINA_URL` overrides the `url`
- **`~/.local/share/cucina/`**: notes, the tablet's selection, logs, and guest `keys`
- **`~/.cache/cucina/`**: the recipe index, recipes, photos, and icons

## On the internet

`tailscale funnel --bg --https=10000 http://127.0.0.1:8082` publishes the server. A request from the internet needs a key: the radio's key, or a guest's `name key` line in `~/.local/share/cucina/keys`. Opened once as `/?k=<key>`, the key comes back as a cookie. Deleting a guest's line shuts that guest out.
