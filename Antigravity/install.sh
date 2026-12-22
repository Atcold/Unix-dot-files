#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
source_dir=$PWD
mkdir -p "$HOME/.gemini/config" "$HOME/.gemini/antigravity-cli" "$HOME/Work/Scratch/antigravity-setup"
backup=$(mktemp -d "$HOME/Work/Scratch/antigravity-setup/install.XXXXXX")

# Preserve each old file, then link its versioned source.
for name in AGENTS.md hooks.json; do
    target="$HOME/.gemini/config/$name"
    if [ -L "$target" ] && [ "$(readlink "$target")" = "$source_dir/$name" ]; then
        continue
    fi
    if [ -e "$target" ] || [ -L "$target" ]; then
        mv "$target" "$backup/$name"
    fi
    ln -s "$source_dir/$name" "$target"
done

# Configure statusLine, title, and altScreenMode in ~/.gemini/antigravity-cli/settings.json without touching other keys.
BACKUP_DIR="$backup" python3 - <<'PY'
import json, os, shutil
path = os.path.expanduser("~/.gemini/antigravity-cli/settings.json")
backup_dir = os.environ.get("BACKUP_DIR")
data = {}
if os.path.isfile(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
want = {
    "statusLine": {"type": "command", "command": "python3 ~/.settings/Antigravity/statusline.py"},
    "title": {"type": "command", "command": "python3 ~/.settings/Antigravity/title.py"},
    "altScreenMode": "always",
}
if any(data.get(k) != v for k, v in want.items()):
    if backup_dir and os.path.isfile(path):
        shutil.copy2(path, os.path.join(backup_dir, "settings.json"))
    data.update(want)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
PY

echo "Antigravity settings installed; previous files are in $backup"
