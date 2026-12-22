#!/usr/bin/env python3
"""Print the Antigravity CLI conversation title in sentence case without the product prefix."""

import json
import os
import re
import sys


def _lower_token(token: str, is_first: bool) -> str:
    core = token.strip(".,:;!?()[]{}\"'`")
    if not core:
        return token
    if core == "I":
        return token
    # Keep acronyms (CLI, PDF, GPU) and mixed-case names (macOS, GitHub, AlfMAC5).
    if len(core) >= 2 and core.isupper():
        return token
    if any(ch.isupper() for ch in core[1:]):
        return token
    if is_first:
        return token[:1].upper() + token[1:].lower() if token[0].isupper() else token
    return token.lower()


def sentence_case(title: str) -> str:
    words = title.split()
    out = []
    for i, word in enumerate(words):
        parts = re.split(r"(-)", word)
        converted = []
        for j, part in enumerate(parts):
            if part == "-":
                converted.append(part)
            else:
                converted.append(_lower_token(part, is_first=(i == 0 and j == 0)))
        out.append("".join(converted))
    return " ".join(out)


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return 0
    title = payload.get("conversation_title")
    if isinstance(title, str) and title.strip():
        print(sentence_case(title.strip()))
        return 0
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        print(os.path.basename(cwd.rstrip(os.sep)) or cwd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
