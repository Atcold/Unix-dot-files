# pane-send

`pane-send` types into the side pane of the caller's tmux window, and only after it has checked what runs there, so keys meant for a shell never reach another program.

```
pane-send run 'fg %1'
pane-send keys gmail g m 1a2b3c4d5e6f7a8b Enter
```

The first form runs a shell command: the pane must be at its two-line prompt, `user@machine folder` then `$`, and the command line is emptied before the command is typed. The second sends keys only while the named program is in front, as `ps` shows it; keys are tmux key names, such as `Enter`, `Escape`, or `C-z`, or plain text. When something else is in front, `pane-send` types nothing and says what it found.

## The side pane

The side pane is the pane of the caller's window tagged `@claude-side`. When no pane carries the tag, `pane-send` picks one: with no other pane it opens one, side by side on a wide window and stacked on a tall one; with one other pane it takes that one; with several, the panes show their numbers, as after the tmux prefix and `q`, and the one you press is tagged. `pane-send pane` prints the side pane's id.

## Switching programs

`pane-send show gmail` brings `gmail` to the front: it suspends what is there with `^Z`, waits for the shell prompt, and types `fg %?gmail`, so the job is found by name rather than by number. When `gmail` is not running, a command after the name starts it, as in `pane-send show serve 'tg-pane serve'`.

## Install

```
ln -s ~/.settings/Scripts/pane-send/pane-send.py ~/.local/bin/pane-send
```

It needs Python 3 and tmux, and expects the shell to be bash with ble.sh in vi mode.
