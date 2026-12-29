# dizionario

`dizionario.py` serves an Italian dictionary page on port 8083, from Termux.

- **Entries**: a word's Treccani, Hoepli, and Garzanti definitions come from dict.numerosamente.it in three tabs, with its etymology and the words around it. A tap on any word looks it up.
- **Fallback**: a word the copy lacks, such as `glucosio`, comes from the dictionaries' own sites: Treccani's vocabolario search, Hoepli's entry, and Garzanti's entry.
- **Suggestions**: the box suggests lemmas while you type, and a miss offers the nearest spellings, so `pumbleo` offers plùmbeo.
- **History**: ↺ opens the words typed and found, newest first. A tap on a word's × turns it red, and a second tap removes the word.
- **Marks**: the voiced s and z show as Garzanti's ʃ and ʒ, ġ marks a hard gl, and ï a hiatus. Searching ignores them.

```
http://server:8083/?q=rivaleggiare    # one entry
http://server:8083/cronologia         # searched words
http://server:8083/stato              # index crawl, cache, and history sizes
```

## Running it

```sh
setsid -f python3 ~/.settings/Scripts/dizionario/dizionario.py
```

`Termux/boot/dizionario` starts it at boot unless it is already running. On its first start the server crawls the site's lemma list in a separate process, so a restart leaves the crawl running. Python's standard library is all it needs.

## Files

- **`~/.cache/dizionario/`**: entries, icons, `index.json` with the lemma list, and the answers from Treccani, Hoepli, and Garzanti, each fetched once.
- **`~/.local/share/dizionario/history.json`**: the words typed into the search box and found.
- **`~/.local/share/dizionario/requests.log`**: requests, written through `Libs/weblog.py`.

## On the internet

```sh
tailscale --socket=$HOME/.local/share/tailscale/tailscaled.sock funnel --bg --set-path=/dizionario http://127.0.0.1:8083
```

- **Address**: Funnel publishes the page under the homepage's address as `/dizionario/`.
- **Key**: a request from the internet needs the radio's key, given once as `?k=`. It comes back as the `rk` cookie, which the homepage also sets.
