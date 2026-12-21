#!/usr/bin/env python3
"""Adapter connecting Antigravity CLI lifecycle hooks to the shared Claude hooks.

Antigravity sends camelCase JSON payloads on stdin and parses strict protojson on
stdout. This script translates between that contract and the existing hooks:
  - session-start: injects the machine name (scutil --get LocalHostName).
  - pre-tool-use:  runs tg-mail's check-recipients.py before run_command.
  - post-tool-use: runs ~/.claude/hooks/writing-check.py after write_file,
                   edit_file, or run_command, queueing any reminder for the
                   next PreInvocation call instead of overwriting tool output.
  - pre-invocation: drains any queued writing-check reminder into injectSteps.
"""

import json
import os
import subprocess
import sys

WRITING_CHECK = os.path.expanduser("~/.claude/hooks/writing-check.py")
CHECK_RECIPIENTS = os.path.expanduser(
    "~/Work/GitHub/tg-mail/dot-claude/hooks/check-recipients.py"
)


def emit(obj: dict) -> None:
    print(json.dumps(obj))


def machine_name() -> str:
    for cmd in (["scutil", "--get", "LocalHostName"], ["hostname", "-s"]):
        try:
            out = subprocess.check_output(
                cmd, stderr=subprocess.DEVNULL, text=True, timeout=3
            ).strip()
            if out:
                return out
        except (OSError, subprocess.SubprocessError):
            continue
    return ""


def pending_file(payload: dict) -> str:
    artifact_dir = payload.get("artifactDirectoryPath")
    if artifact_dir:
        return os.path.join(artifact_dir, "scratch", ".writing-check-pending.jsonl")
    conv_id = payload.get("conversationId") or "default"
    return os.path.expanduser(f"~/.cache/antigravity-writing-check/{conv_id}.jsonl")


def handle_session_start() -> None:
    host = machine_name()
    if not host:
        emit({})
        return
    emit(
        {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": f"This session runs on {host}."
                    }
                }
            ]
        }
    )


def handle_pre_tool_use(payload: dict) -> None:
    tool_call = payload.get("toolCall") or {}
    if tool_call.get("name") != "run_command":
        emit({})
        return
    if not os.path.isfile(CHECK_RECIPIENTS):
        emit({})
        return
    command = (tool_call.get("args") or {}).get("CommandLine") or ""
    if "gog" not in command:
        emit({})
        return
    translated = {"tool_name": "Bash", "tool_input": {"command": command}}
    proc = subprocess.run(
        ["python3", CHECK_RECIPIENTS],
        input=json.dumps(translated),
        text=True,
        capture_output=True,
        timeout=10,
    )
    if proc.returncode != 0:
        reason = (proc.stderr or proc.stdout or "Blocked by check-recipients.py").strip()
        emit({"decision": "deny", "reason": reason})
        return
    emit({})


def handle_post_tool_use(payload: dict) -> None:
    if payload.get("error") or not os.path.isfile(WRITING_CHECK):
        emit({})
        return
    tool_call = payload.get("toolCall") or {}
    name = tool_call.get("name") or ""
    args = tool_call.get("args") or {}
    if name in ("write_file", "edit_file"):
        path = args.get("Path") or ""
        if not path.endswith(".tex"):
            emit({})
            return
        translated = {
            "tool_name": "Write" if name == "write_file" else "Edit",
            "cwd": payload.get("cwd") or "",
            "tool_input": {"file_path": path},
        }
    elif name == "run_command":
        command = args.get("CommandLine") or ""
        if not command:
            emit({})
            return
        translated = {
            "tool_name": "Bash",
            "cwd": payload.get("cwd") or "",
            "tool_input": {"command": command},
        }
    else:
        emit({})
        return

    proc = subprocess.run(
        ["python3", WRITING_CHECK],
        input=json.dumps(translated),
        text=True,
        capture_output=True,
        timeout=10,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        emit({})
        return
    try:
        out = json.loads(proc.stdout)
        note = (out.get("hookSpecificOutput") or {}).get("additionalContext") or ""
    except ValueError:
        note = ""
    if note:
        queue = pending_file(payload)
        os.makedirs(os.path.dirname(queue), exist_ok=True)
        with open(queue, "a", encoding="utf-8") as f:
            f.write(json.dumps(note) + "\n")
    emit({})


def handle_pre_invocation(payload: dict) -> None:
    queue = pending_file(payload)
    if not os.path.isfile(queue):
        emit({})
        return
    try:
        with open(queue, encoding="utf-8") as f:
            notes = [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        notes = []
    try:
        os.remove(queue)
    except OSError:
        pass
    if not notes:
        emit({})
        return
    emit(
        {
            "injectSteps": [
                {"systemMessage": {"systemMessage": "\n\n".join(notes)}}
            ]
        }
    )


def main() -> int:
    if len(sys.argv) != 2:
        emit({})
        return 0
    mode = sys.argv[1]
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        emit({})
        return 0

    try:
        if mode == "session-start":
            handle_session_start()
        elif mode == "pre-tool-use":
            handle_pre_tool_use(payload)
        elif mode == "post-tool-use":
            handle_post_tool_use(payload)
        elif mode == "pre-invocation":
            handle_pre_invocation(payload)
        else:
            emit({})
    except Exception:
        emit({})
    return 0


if __name__ == "__main__":
    sys.exit(main())
