# Scripts

Each tool has its own folder with its README. Modules that several tools share are in `Libs/`.

The `Makefile` puts the command-line tools on the PATH as links in `~/.local/bin`: `make install` links every tool, `make install pdf-show` links one, and `make list` shows which links are in place. A new tool goes into its `TOOLS` list. The radio, the BESAgent watcher, and cucina have their own installers for what they need beyond the link.

- **[audio/](audio/README.md)**: the music library's tools: recording Spotify from BlackHole, listening while recording, fetching songs through slskd, and browsing Navidrome.
- **[besagent-watch/](besagent-watch/README.md)**: a launch daemon that restarts BigFix's agent when its memory passes 200 MB.
- **[cascadia-font/](cascadia-font/README.md)**: patches Cascadia's Nerd Font into AlfFONT, with pinyin, Mac key symbols, and tamer ligatures.
- **[cucina/](cucina/README.md)**: GialloZafferano's recipes as cooking cards, from the terminal or a browser.
- **[deskreen-patch/](deskreen-patch/README.md)**: rebuilds Deskreen CE as a dark, Retina second screen for one known Mac.
- **[dizionario/](dizionario/README.md)**: an Italian dictionary page, served from Termux.
- **[radiosveglia/](radiosveglia/README.md)**: plays the Rai FVG regional radio news (the gazzettino) on a Cast speaker and on a Samsung Tizen TV.
- **[maclink/](maclink/README.md)**: checks and sets the Thunderbolt, Ethernet, Wi-Fi, and tailnet links between two Macs.
- **[pane-card/](pane-card/README.md)**: a live status card in the side tmux pane, redrawn whenever its JSON file changes.
- **[pane-send/](pane-send/README.md)**: types into the side tmux pane, after checking what runs there.
- **[para/](para/README.md)**: Tab completion for Taskwarrior's PARA projects, and a demo of `para new`.
- **[pdf-show/](pdf-show/README.md)**: opens PDFs side by side on the screen next to the terminal, or on another Mac.
- **[radio/](radio/README.md)**: my radio stations, played in the terminal and relayed by a server to the browser.
- **[slides/](slides/README.md)**: a slide deck in one tmux pane that runs its commands in another.
- **[spark/](spark/README.md)**: runs a model server on a smart plug from any machine: the plug, the model, and the tunnel to it.
- **[wget-resume/](wget-resume/README.md)**: `wget` that starts again when a download stalls.
