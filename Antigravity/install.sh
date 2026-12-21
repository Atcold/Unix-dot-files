#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
source_dir=$PWD
mkdir -p "$HOME/.gemini/config" "$HOME/Work/Scratch/antigravity-setup"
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

echo "Antigravity settings installed; previous files are in $backup"
