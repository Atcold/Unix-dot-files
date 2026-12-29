# slides

`slides` shows a deck of slides in one tmux pane and runs the deck's commands in a shell in another, so each command lands in that shell's history and its output stays beside the explanation.

```sh
slides lesson.slides 3
```

The panes show their numbers, as after the tmux prefix and `q`, and the one you press is the shell; `3` is the first slide to show. A pane id such as `%7` skips the choice. When the deck's commands name machines with `$@`, the first slide lists each machine and its pane, or asks you to open a shell there.

## Keys

- **`$`**: runs the slide's command in the shell, again if pressed again.
- **`n`** or **Return**: the next slide. **`b`**: the slide before.
- **`q`**: quits.

## Decks

Slides are separated by `---`. A line's first characters give its kind:

- **`# `**: the title. A slide without one is a title slide.
- **`$ `**: a command that `$` runs. `$@server lpstat -v` runs in the pane whose prompt is on `server`.
- **`% `**: a command you type yourself.
- **`! `**: a step to follow, with keys in square brackets.
- **`> `**: a note shown once the command has run.
- **`| `**: a line drawn as it is, for diagrams. `code` is orange, and in a two-column row the label before a gap of two spaces is green.
- **`@ machine: linserv1, AlfDROID`**: at the top, names by kind (machine, program, port, file, format, section), which every slide colours by kind.
- **Any other line**: text, with `code` in backticks.

After the deck changes, `pkill -USR1 -f '/slides(\.py)? '` reloads it on the same slide; after `slides.py` changes, the same signal starts the new version. Any other program matching the pattern stops.

## Install

```sh
ln -s ~/.settings/Scripts/slides/slides.py ~/.local/bin/slides
```

It needs Python 3 and tmux, and expects bash with ble.sh in vi mode.
