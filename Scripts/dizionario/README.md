# dizionario

`dizionario.py` serves an Italian dictionary page on port 8083 of the droid. You type a word, and the page shows its definitions from Treccani, Hoepli, and Garzanti in three tabs, then its etymology and the neighbouring words, all taken from dict.numerosamente.it. The browser keeps the last tab chosen, so every word opens on it, and each tab's text ends with a ↗ link to its source page. The neighbouring words start folded; each one links to its own entry. A tap on any word in a definition or the etymology looks that word up.

The word must be a lemma, the form a dictionary lists, such as `rivaleggiare` for `rivaleggiava`. The site's addresses drop accents, so `rivalità` is looked up as `rivalita`. After a word is found the search box is empty for the next one; after a word that is missing, it keeps the word so a typo can be corrected. Each entry is fetched once and kept in `~/.cache/dizionario/`, with the site's icons in `~/.cache/dizionario/icons/`.

While you type, the box suggests lemmas that start with the typed letters, then lemmas that contain them. A word that is missing gets ‘Forse cercavi:’ and the lemmas nearest in spelling among those with its first letter and about its length, so `salamelecchi` offers salamelècco and `pumbleo` offers plùmbeo. Opening a suggestion counts as a search. The lemma list comes from the site's letter pages, which the server crawls once in a separate process into `~/.cache/dizionario/index.json`; a tap on the title opens a status page with the crawl, the index, the cache, and the history.

Some words, such as `glucosio`, are missing from the copy. For those the page asks the dictionaries' own sites: Treccani's vocabolario search, shown as its list of results, Hoepli's entry from dizionari.repubblica.it, and Garzanti's entry from the API its site uses. Each answer is cached under `~/.cache/dizionario/treccani/`, `hoepli/`, and `garzanti/`.

The copy and Treccani mark the voiced s and z with a dot, as ṡ and ż; the page shows Garzanti's ʃ and ʒ instead, as in glucòʃio and ʒanʒara, and keeps ġ for the hard gl and ï for a hiatus. Searching ignores all these marks.

The ↺ at the bottom opens the history: every word typed into the search box and found, newest first, under the day it was looked up. A tap on a word's × turns it red, and a tap on the red × removes the word. Taps and links leave the history alone, because the search box marks its own requests with `c=1`. The history is `~/.local/share/dizionario/history.json` on the droid, so every device shares it.

The page is black on white. The ◐ at the bottom switches it to light on dark, and each browser remembers its own choice. With no word, the title and the search box sit in the middle of the screen.

## Running it

```sh
setsid -f python3 ~/.settings/Scripts/dizionario/dizionario.py
```

`Termux/boot/dizionario` starts it at boot, unless it is already running.

## On the internet

Funnel publishes the page under the homepage's address as `/dizionario/`, so all its links are relative:

```sh
tailscale --socket=$HOME/.local/share/tailscale/tailscaled.sock funnel --bg --set-path=/dizionario http://127.0.0.1:8083
```

A request from the internet needs the radio's key. Given once as `?k=`, the key comes back as the `rk` cookie, which the homepage on the same address also sets. Requests are logged in `~/.local/share/dizionario/requests.log` through `Scripts/weblog.py`.
