# dizionario

`dizionario.py` serves an Italian dictionary page on port 8083 of the droid. A word's Treccani, Hoepli, and Garzanti definitions come from dict.numerosamente.it in three tabs. A word missing there comes from the dictionaries' own sites instead. The box suggests lemmas while you type, a miss offers the nearest spellings, and ↺ opens the history of searched words.

```
http://droid:8083/?q=rivaleggiare    # one entry
http://droid:8083/cronologia         # searched words
http://droid:8083/stato              # index crawl, cache, and history sizes
```

## Running it

```sh
setsid -f python3 ~/.settings/Scripts/dizionario/dizionario.py
```

`Termux/boot/dizionario` starts it at boot unless it is already running. On its first start the server crawls the site's lemma list in a separate process, so a restart leaves the crawl running. Python's standard library is all it needs.

## Files

- **`~/.cache/dizionario/`**: entries, icons, `index.json` with the lemma list, and the answers from Treccani, Hoepli, and Garzanti, each fetched once
- **`~/.local/share/dizionario/history.json`**: the words typed into the search box and found
- **`~/.local/share/dizionario/requests.log`**: requests, written through `Scripts/weblog.py`

## On the internet

Funnel publishes the page under the homepage's address as `/dizionario/`:

```sh
tailscale --socket=$HOME/.local/share/tailscale/tailscaled.sock funnel --bg --set-path=/dizionario http://127.0.0.1:8083
```

A request from the internet needs the radio's key, given once as `?k=`. The key comes back as the `rk` cookie, which the homepage also sets.
