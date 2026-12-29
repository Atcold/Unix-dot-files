# cucina

Search GialloZafferano's recipes and cook from one card per step.

- **First card**: the photo, servings, times, difficulty, calories, ingredients, notes, and links to the search and the source.
- **Following cards**: one step each, with its photos. Turn pages with a tap, a click, or the arrow keys.
- **Terminal**: a fuzzy search with a coloured preview. ‘Mostra qui’ opens the cards on this device, and ‘Invia al tablet’ sends them to the tablet's `/screen` page.

```sh
cucina palline cocco    # fuzzy title search in the terminal, using fzf
cucina web              # search and cook in this browser
cucina tablet           # open the tablet's page
cucina --help           # all commands
```

## Install

```sh
python3 install.py --host 0.0.0.0 --boot    # on the server, which runs Termux and stays on
cucina up
python3 install.py --url http://recipe-server:8082    # on a Mac
```

- **Server**: Python 3.10 or later and nothing else. Termux:Boot starts it after a reboot, and `cucina status`, `down`, and `restart` manage it.
- **Terminal**: the picker also needs `fzf`.

## Settings

- **`~/.config/cucina/config.json`**: the client's `url`, and the server's `host` and `port`. `CUCINA_URL` overrides the `url`.
- **`~/.local/share/cucina/`**: notes, the tablet's selection, logs, and guest `keys`.
- **`~/.cache/cucina/`**: the recipe index, recipes, photos, and icons.

## On the internet

```sh
tailscale funnel --bg --https=10000 http://127.0.0.1:8082
```

- **Key**: a request from the internet needs the radio's key or a guest's `name key` line in `~/.local/share/cucina/keys`. Opened once as `/?k=<key>`, the key comes back as a cookie.
- **Guests**: deleting a guest's line shuts that guest out, without a restart.
