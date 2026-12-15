# slides

`slides` shows a deck of slides in one tmux pane and runs the deck's commands in a shell in another, so each command lands in that shell's history and its output stays on screen beside the explanation.

```
slides lesson.slides 3
```

The panes then show their numbers, as after the tmux prefix and `q`, and the one you press is the shell. The number after the deck is the first slide to show. A pane id such as `%7` skips the choice. When the deck's commands name machines with `$@`, the player skips the choice: the first slide lists each machine and the pane its commands will run in, or asks you to open a shell there, and it updates as you open panes. Commands without a machine then run in the pane on the Mac you are on.

## Keys

`$` runs the slide's command in the shell, and again if pressed again. `n` or Return goes to the next slide, `b` goes back, and `q` quits. While the deck runs, its file name is the pane's title.

## Decks

Slides are separated by `---`. In a slide, `# ` starts the title, `$ ` a command that `$` runs (`$@server lpstat -v` runs in the window's pane whose prompt is on the machine `server`), `% ` a command you type yourself, `! ` a step to follow, with keys in square brackets, `> ` a note shown once the command has run, and `| ` a line drawn as it is, for diagrams, where `code` in backticks is orange too and, in a two-column row, the label before the gap of two or more spaces is green. Any other line is text, with `code` in backticks. A slide without a title is a title slide, whose `| ` lines and the line under them take the title's colour.

Lines such as `@ machine: linserv1, AlfDROID` at the top list names by kind (machine, program, port, file, format, section), and every slide shows them in the colour of their kind. A section is the name of a part of the deck, shown in the title's colour, so a list of the parts matches the title slides that open them.

After the deck's file changes, `pkill -USR1 -f '/slides(\.py)? '` makes the player read it again, on the same slide. If `slides.py` itself changed, the same signal starts the new version in its place, on the same slide. The pattern matches only the player: any other program that gets this signal stops.

## Install

```
ln -s ~/.settings/Scripts/slides/slides.py ~/.local/bin/slides
```

It needs Python 3 and tmux, and expects the shell to be bash with ble.sh in vi mode.
