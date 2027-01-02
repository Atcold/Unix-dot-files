# pane-card

`pane-card` shows a status card in the side tmux pane and redraws it whenever its JSON file changes, so the card is updated by rewriting the file while the card stays on screen. `q` closes it.

```sh
pane-send run 'pane-card ~/Work/Scratch/topic/card.json'
```

The file holds a list of sections. Each section has a title in its own colour, a line of grey context beside the title, column headers, and rows:

```json
{"sections": [
  {"title": "DLSP27", "context": "Deep Learning, Mondays from 25 Jan", "colour": "#80b1d3",
   "columns": ["Item", "Detail", "Status"],
   "rows": [["Final exam", "not on Albert yet", "waiting"]]}
]}
```

- **Status**: the last cell of a row, coloured red for `open`, orange for `waiting`, and green for `done`.
- **Markup**: the other cells take Rich markup, such as `[bold #a0785a]text[/]`.
- **Layout**: the columns line up across sections, a grey rule sits under each header, four empty lines separate sections, and the block is centred in the pane.
- **Updating**: write the new file beside the old one and move it into place, so the card never reads a half-written file; a file that fails to parse leaves the last good screen up.

The script runs under `uv`, which installs Rich on first use.

The `skill/` folder is the Claude skill that says what goes on a card; link it with `ln -s ~/.settings/Scripts/pane-card/skill ~/.claude/skills/pane-card` on each Mac.
