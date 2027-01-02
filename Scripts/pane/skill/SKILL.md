---
name: pane
description: How to show Alf status, lists, findings, and decisions in the side tmux pane with the pane command (send, card, form). Load before putting anything in the side pane, and whenever a reply would otherwise carry a list, a status, or a question with context.
---

# Showing things in the side pane

The side pane is where Alf looks; chat only says, in one line, that something is ready. He does not read prose there: a card shows, it does not explain.

## The toolbox

Pick the tool by what is being shown. `pane card` and `pane form` put themselves in the side pane; the others run there through `pane send run`.

- **`pane card`**: status, lists, and findings as tables that stay on screen and redraw when the JSON changes.
- **`pane form`**: questions with an answer field each, sent with one Enter.
- **Rich** (`uvx --with rich python`): anything `pane card` does not draw, such as a tree of what decomposes, a side-by-side comparison in columns, syntax-highlighted code, or a progress bar for a long job.
- **`glow`**: a Markdown file rendered with headings and lists, for a note or README Alf should look at.
- **`bat --paging=never -r 38:41 file`**: a few lines of a file, highlighted.
- **`gum`**: one quick choice or confirmation (`gum choose`, `gum confirm`) when a whole form is too much.
- **`fzf`**: picking one item from a long list.
- **Alf's own tools** (`git s`, `git lg -5`, `git diff`, `rg`): their output, run in the pane as they are.

The pane is in Apple Terminal, which draws no images: diagrams are built from text and box characters.

## The card

Start the card once per session with `pane card <file>.json`, run from my own shell: it appears in the side pane with nothing typed there. Keep it on screen. Everything shown from then on goes into that same file: a new topic is a new section added below the others, and the sections already there stay. Write the new JSON beside the file and move it into place, and the card redraws by itself. Never quit it to start a second card.

- **Data first.** Show what exists and what is missing as a table. A decision about data is that table with one question under it.
- **Only the columns that bear on the point.** Identifiers, course codes, and ids stay out unless the decision turns on them.
- **Short cells.** A cell says the state in a few words (‘not on Albert yet’), never a sentence with a reason.
- **Status is a word and a colour**: red `open`, orange `waiting`, green `done`. The status says exactly what it means; a count (‘2 of 4’) beats a vague word (‘partly’).
- **Titles** cycle blue, purple, teal, yellow; red, orange, and green belong to status. Each title has a short grey line of context beside it, such as the course and its days.
- **Empty space**: four empty lines between sections, one between a title and its table, single-spaced rows. Rules are grey. No overall title, no boxes, no footer hints such as ‘any key closes’.
- **Names**: people by name, machines by name, 🦉 Anacleto in bold brown (`[bold #a0785a]🦉 Anacleto[/]`).

## Questions

Questions go through `pane form <spec>.json`, run from my own shell like the card; the answers come back to my pane.

- Ask only what I cannot find or decide myself. When I already know the answer (the TA of a course, a date in a note), I act and say so instead of asking.
- Each question carries its own context and sits directly above its answer field. The form's `context` block stays empty.
- The default in each field is my proposal, so one Enter accepts everything.
- No colour markup inside question text: it breaks where the line wraps.

## Before showing

- Check the facts first: the calendar, the mail, the live page. A card built from a stale note is wrong, and a wrong card costs more than a late one.
- Look at the pane after drawing (`tmux capture-pane -p -t "$(pane send pane)"`) and fix misalignment before Alf sees it. A row wider than the pane cuts off the status column: shorten the cells. A card taller than the pane splits into even pages by itself, so sections never need trimming to fit.
