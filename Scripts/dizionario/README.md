# dizionario

`dizionario.py` serves an Italian dictionary page on port 8083 of the droid. You type a word, and the page shows its definitions from Treccani, Hoepli, and Garzanti in three tabs, then its etymology and the neighbouring words, all taken from dict.numerosamente.it. The browser keeps the last tab chosen, so every word opens on it, and each tab's text ends with a ↗ link to its source page. The neighbouring words start folded; each one links to its own entry. A tap on any word in a definition or the etymology looks that word up.

The word must be a lemma, the form a dictionary lists, such as `rivaleggiare` for `rivaleggiava`. The site's addresses drop accents, so `rivalità` is looked up as `rivalita`. After a word is found the search box is empty for the next one; after a word that is missing, it keeps the word so a typo can be corrected. Each entry is fetched once and kept in `~/.cache/dizionario/`, with the site's icons in `~/.cache/dizionario/icons/`.

The ‘cronologia’ link at the bottom opens the history: every word typed into the search box and found, newest first, under the day it was looked up. Taps and links leave the history alone, because the search box marks its own requests with `c=1`. The history is `~/.local/share/dizionario/history.json` on the droid, so every device shares it.

The page is black on white. The ◐ at the bottom switches it to light on dark, and each browser remembers its own choice. With no word, the title and the search box sit in the middle of the screen.

## Running it

```sh
setsid -f python3 ~/.settings/Scripts/dizionario/dizionario.py
```

## On the internet

Funnel publishes the page under the homepage's address as `/dizionario/`, so all its links are relative:

```sh
tailscale --socket=$HOME/.local/share/tailscale/tailscaled.sock funnel --bg --set-path=/dizionario http://127.0.0.1:8083
```

A request from the internet needs the radio's key. Given once as `?k=`, the key comes back as the `rk` cookie, which the homepage on the same address also sets. Requests are logged in `~/.local/share/dizionario/requests.log` through `Scripts/weblog.py`.
