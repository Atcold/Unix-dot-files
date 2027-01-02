# pane

`pane` works the side tmux pane beside Claude, where status, questions, and findings are shown instead of in chat. It has four commands.

```sh
pane card ~/Work/Scratch/topic/card.json
pane send keys python q
pane form ~/Work/Scratch/topic/questions.json
```

- **`pane send`**: types into the side pane after checking what runs there, so keys meant for a shell never reach another program. `run` types a shell command at the pane's two-line prompt, `keys PROGRAM KEY…` sends tmux key names only while that program is in front, `show PROGRAM [command]` brings a suspended program to the front or starts it, and `pane` prints the side pane's id. When something else is in front, it types nothing and says what it found.
- **`pane card`**: draws a JSON spec as a status card and redraws it whenever the file changes, so the card is updated by rewriting the file. Sections that do not fit go on as few further pages as they need, split as evenly as the sections allow, with the page number in grey at the bottom: a trackpad swipe, `j`, or space turns forward, a swipe or `k` back, and a change to the file shows the last page, where a new section lands. `q` closes it.
- **`pane form`**: shows one answer field per question, each holding a proposal; Enter on Submit writes `<spec>.answers.json` and types a line naming that file into the Claude pane.
- **Showing without typing**: `pane card` and `pane form`, run from Claude's pane, start in a hidden tmux session and swap places with the side pane's shell, so nothing is typed in the side pane; when they close, the shell swaps back. Run in the side pane itself, or with `--here`, they draw where they are.
- **`pane serve`**: keeps the pane on a home page and opens each form spec written to `~/.local/state/pane/next.json`.

## The side pane

The side pane is the pane of the caller's window tagged `@claude-side`. With no tagged pane, `pane send` picks one: with no other pane it opens one, side by side on a wide window and stacked on a tall one; with one other pane it takes that one; with several, the panes show their numbers and the one you press is tagged. Each `pane send` also records the caller in the side pane's `@claude-pane`, which is where a form reports its answers.

## The card

The file holds a list of sections, each with a title, a line of grey context, a colour, column headers, and rows:

```json
{"sections": [
  {"title": "DLSP27", "context": "Deep Learning, Mondays from 25 Jan", "colour": "#80b1d3",
   "columns": ["Item", "Detail", "Status"],
   "rows": [["Final exam", "not on Albert yet", "waiting"]]}
]}
```

A row's last cell is its status, coloured red for `open`, orange for `waiting`, and green for `done`; the other cells take Rich markup. The columns line up across sections, and four empty lines separate them. Write a new file beside the old one and move it into place, so the card never reads a half-written file.

## Install

`make install pane` in `Scripts/` links the command, and `ln -s ~/.settings/Scripts/pane/skill ~/.claude/skills/pane` links the Claude skill that says what to show and how. It needs Python 3, tmux, `uv` (which installs Rich for the card), and bash with ble.sh in vi mode.
