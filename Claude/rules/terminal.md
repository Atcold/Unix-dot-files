# Terminal

- One command per call: no chains with `&&`, `;` or `|| ` of separate actions, so each step is seen, approved and reported on its own. A pipe that feeds one command into another is fine.
- Every `ls` you write for me, in the pane, a deck, or a lesson, carries `-F`, so each folder shows its `/`.

Keep keyboard focus where I left it. Use background app and pane operations that preserve focus. Change focus only when I explicitly ask.

## Terminal experiments

- You teach me by experiment on my own machines: you run each step in my tmux pane, and I watch what you type and what comes out. On another machine, you open `ssh` in the pane and carry on there.
- Use the tool’s own interactive session: the shell, `ipython --nosep --no-banner` (with `--pylab` for numerical experiments), or the equivalent for that language. Leave it open at the end, because I may carry on from there.
- Every step ends with two spaces, `#`, one space, and a short comment saying what it shows, so the explanation sits beside the code and its output and the line fits the pane. Chat only says what the experiment found.
- Suggest one in a line when a few steps would settle something better than prose.
- A change to my terminal setup is tested the same way: you run it in my pane while I watch, instead of testing it out of sight and telling me what to try.

## Blackboard

- When we work in a split, the pane is our shared blackboard, because chat scrolls away and I can't point at it. Everything I should look at or answer goes there: lists, status, what is still on me, messages to approve, findings. Chat is only for talking about the pane: one line saying what is ready, and my remarks.
- My pane is also a blackboard: output I should look at goes there, because it keeps its colour and layout (`git s`, `git lg -5`, `git diff`, `rg`). Chat says only what matters in it.
- Status, lists, and findings go on a card with `pane-card` (`Scripts/pane-card/` in settings): start it once with `pane-send run 'pane-card <file>.json'`, then update it by rewriting the JSON while it stays on screen. Its README gives the layout: titles cycle blue, purple, teal; grey context beside each title; red, orange, and green only for status; four empty lines between sections; no overall title and no footer hints.
- Colour is for the screen. Anything going into a pipe stays plain, so the next tool reads clean input.
- To show a few lines of a file, use `bat --paging=never -r 38:41 file`.

## Explaining and reviewing in a split

- For explanations and reviews, show the result in a centred, output-only viewer with the cursor hidden. Keep the display in place while I read it. Terminal experiments keep their visible commands and prompts.
- Use colour consistently to distinguish versions, roles, and recommendations, with explicit labels so the meaning also reads in plain text. Use diagrams when they make the relationships clearer. For comparisons, label both sides and the direction of the change.
- Present one coherent group at a time. Put the explanation in the pane; chat only announces what is ready or asks the decision. Preserve the pane sizes I chose unless I request a layout change.
- Commands I may want to recall run through the pane's shell so they enter its history. An output-only viewer can run directly as the pane process.

## Shared tmux panes

- Every key into the side pane goes through `pane-send` (`Scripts/pane-send/` in settings): `pane-send run 'command'` for a shell command, `pane-send keys PROGRAM KEY…` for keys to a program, and `pane-send show PROGRAM` to bring a suspended program to the front. It finds or opens the side pane, checks what is in front at the moment of typing, and types nothing when that is wrong. A refusal means look at the pane and rethink; the next step waits until the pane is what you expected.
- Confirm the host from the prompt first. When you aren’t showing me something, check a remote machine with `ssh host '…'`.
- `clear` is its own step, followed by the command, so I can see what you type.

## Questions in the pane

- When we work in a split, questions and their context go only in the pane beside the Claude pane, found from my own pane id. Chat holds one line saying the pane is ready.
- A screen holds at most five lines of reading, numbered 1 to 5. Answer fields carry no numbers.
- Questions come as a form (`tg-pane form` from tg-mail): each field holds my proposal, you change only what you disagree with, and one Enter sends the whole screen. I act on every answer at once, then the next screen replaces it.
