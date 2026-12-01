#!/usr/bin/env bash
# Demo of `para new "<what I want to work on>"`: the Haiku call and the form are real,
# the rest is a dry run that prints the commands it would run.
set -euo pipefail
[[ ${1-} == new ]] && shift
want="$*"
[[ $want ]] || read -r -e -p "What do you want to work on? " want
mkdir -p ~/Work/Scratch/para
spec=~/Work/Scratch/para/para-new-form.json

# 1. The catalogue Haiku chooses from: every project note with a status, and every lesson
catalog=$(
    for f in ~/md-Wiki/Projects/*.md; do
        awk -v n="$(basename "$f" .md)" '
            NR==1 && /^---$/ {f=1; next} f && /^---$/ {f=0}
            f && /^status:/ {s=$2} f && /^area:/ {a=$2} f && /^key:/ {k=$2}
            /^\*\*Goal:\*\*/ {g=$0; sub(/^\*\*Goal:\*\* */, "", g)}
            END {if (s) printf "project %s | area %s | key %s | %s\n", n, a, k, substr(g, 1, 160)}' "$f"
    done
    for l in ~/Work/GitHub/learning-with-claude/*/; do echo "lesson learning-with-claude/$(basename "$l")"; done
)
echo "Asking Haiku about: $want"
echo "($(wc -l <<<"$catalog" | tr -d ' ') projects and lessons in the catalogue)"

schema='{"type":"object","required":["kind","name","area","key","folders","close"],"properties":{
  "kind":{"enum":["existing project","new project","new lesson","existing lesson"]},
  "name":{"type":"string","description":"kebab-case; for an existing one, its exact name"},
  "area":{"type":"string"},
  "key":{"type":"string","description":"two letters, unused by other projects"},
  "folders":{"type":"string","description":"which of: note, repo, local"},
  "close":{"type":"string","description":"the nearest existing project or lesson, and why, in a few words"}}}'

prompt="I keep my work in PARA. Here is every project and lesson:
$catalog

I want to work on: $want

Decide whether this belongs to an existing project, an existing lesson in learning-with-claude, a new lesson there, or a new project. A new project needs a repo only when it produces code."

answer=$(claude -p --model haiku --tools "" --output-format json --json-schema "$schema" "$prompt" |
    jq -c '.structured_output // (.result | fromjson)')

# 2. The form: Haiku's proposals as defaults; change what is wrong, Enter sends
jq --arg want "$want" '{
  title: "para new",
  context: ["1  " + $want],
  items: [
    {name: "kind   ", text: "", default: .kind, options: ["existing project","new project","new lesson","existing lesson"]},
    {name: "name   ", text: "", default: .name},
    {name: "area   ", text: "", default: .area},
    {name: "key    ", text: "", default: .key},
    {name: "folders", text: "", default: .folders}]}' <<<"$answer" >"$spec"
env -u CLAUDE_PANE ~/Work/GitHub/tg-mail/.venv/bin/python ~/Work/GitHub/tg-mail/src/tg_mail/pane/form.py "$spec"

# 3. The dry run: what para new would do with those answers
read -r kind name area key folders < <(jq -r '[.[]] | map(gsub(" "; "_")) | join(" ")' "${spec%.json}.answers.json")
kind=${kind//_/ } folders=${folders//_/ }
echo
echo "para new would run:"
case $kind in
    "new project")
        echo "  mkdir ~/PARA/Projects/$name"
        echo "  write ~/md-Wiki/Projects/$name.md   (title, status: active, area: ${area//_/ }, key: $key; Goal, Output, Next action)"
        echo "  ln -s ~/md-Wiki/Projects/$name.md ~/PARA/Projects/$name/note.md"
        [[ $folders == *repo* ]] && echo "  git init ~/Work/GitHub/$name" &&
            echo "  ln -s ~/Work/GitHub/$name ~/PARA/Projects/$name/repo"
        cwd=~/PARA/Projects/$name ;;
    "existing project") cwd=~/PARA/Projects/$name ;;
    "new lesson")
        echo "  mkdir ~/Work/GitHub/learning-with-claude/$name"
        cwd=~/Work/GitHub/learning-with-claude/$name ;;
    *) cwd=~/Work/GitHub/learning-with-claude/$name ;;
esac
printf '  tmux new-window -n %s -c %s %q\n' "$name" "$cwd" "claude \"$want\""
