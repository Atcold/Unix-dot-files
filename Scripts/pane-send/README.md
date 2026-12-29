# pane-send

`pane-send` types into the side pane of the caller's tmux window, after checking what runs there, so keys meant for a shell never reach another program.

```sh
pane-send run 'fg %1'
pane-send keys gmail g m 1a2b3c4d5e6f7a8b Enter
pane-send show gmail
```

- **`run`**: runs a shell command. The pane must be at its two-line prompt, `user@machine folder` then `$`, and the command line is emptied before the command is typed.
- **`keys`**: sends keys only while the named program is in front, as `ps` shows it. Keys are tmux key names, such as `Enter`, `Escape`, or `C-z`, or plain text.
- **`show`**: brings a program to the front. It suspends what is there with `^Z`, waits for the prompt, and types `fg %?gmail`, so the job is found by name. When the program is not running, a command after its name starts it, as in `pane-send show serve 'tg-pane serve'`.
- **`pane`**: prints the side pane's id.

When something else is in front, `pane-send` types nothing and says what it found.

## The side pane

The side pane is the pane of the caller's window tagged `@claude-side`. With no tagged pane, `pane-send` picks one:

- **No other pane**: it opens one, side by side on a wide window and stacked on a tall one.
- **One other pane**: it takes that one.
- **Several**: the panes show their numbers, as after the tmux prefix and `q`, and the one you press is tagged.

## Install

```sh
ln -s ~/.settings/Scripts/pane-send/pane-send.py ~/.local/bin/pane-send
```

It needs Python 3 and tmux, and expects bash with ble.sh in vi mode.
