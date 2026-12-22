# Antigravity settings

`AGENTS.md` supplies Antigravity’s global instructions through a link in `~/.gemini/config/`. It tells Antigravity to read [`Claude/CLAUDE.md`](../Claude/CLAUDE.md) and the shared files in [`Claude/rules/`](../Claude/rules/), as well as the applicable project instructions, notes, and memory. It uses pointers rather than includes because the combined rule files exceed Antigravity’s 24,000-byte per-file limit.

Skills are already discovered automatically from `~/.agents/skills/` (a link to `~/.claude/skills/`).

`hooks.json` and `hooks.py` adapt the shared lifecycle hooks to Antigravity’s camelCase stdin and strict protojson stdout contract:

- At `SessionStart`, injects the machine name (`scutil --get LocalHostName`).
- Before `run_command` (`PreToolUse`), runs `tg-mail`’s `check-recipients.py` when present and blocks bare `gog` mail recipients.
- After `write_file`, `edit_file`, or `run_command` (`PostToolUse`), runs [`Claude/hooks/writing-check.py`](../Claude/hooks/writing-check.py) and queues any reminder in the session’s `scratch/` folder; the next `PreInvocation` drains it into `injectSteps` so tool output is left intact.

`statusline.py` translates Antigravity’s `.quota` payload (`remaining_fraction`, `reset_time`, `reset_in_seconds`) into Claude Code’s `.rate_limits` format and pipes it into [`Claude/statusline.sh`](../Claude/statusline.sh), so both harnesses share one status line.

`title.py` prints `conversation_title` in sentence case (falling back to the basename of `cwd`) so terminal and tmux pane titles omit the `Antigravity CLI · ` prefix.

From the repository root, run `bash Antigravity/install.sh` on each Mac to link `AGENTS.md` and `hooks.json` into `~/.gemini/config/` and set `statusLine`, `title`, and `altScreenMode` (`"always"`, so `PgUp`/`PgDn` scroll the chat) in `~/.gemini/antigravity-cli/settings.json` (preserving all other keys). Run `bash Claude/install.sh` as well so the shared Claude instructions, rules, `writing-check.py`, and `statusline.sh` exist. Existing runtime files are backed up under `~/Work/Scratch/antigravity-setup/`.
