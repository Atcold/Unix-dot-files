#!/usr/bin/env python3
"""Translate Antigravity CLI statusLine JSON into Claude Code's format and run statusline.sh.

Antigravity sends the same workspace, model, and context_window fields as Claude Code,
but reports plan quotas under `.quota.<bucket>` with `remaining_fraction` and ISO
`reset_time` instead of `.rate_limits.five_hour` / `.rate_limits.seven_day`.
"""

from datetime import datetime, timezone
import json
import os
import re
import subprocess
import sys
import time

STATUSLINE_SH = os.path.expanduser("~/.claude/statusline.sh")
FIVE_HOUR_SECS = 18000


def parse_reset_epoch(entry: dict, now: float) -> float | None:
    reset_time = entry.get("reset_time")
    if isinstance(reset_time, str) and reset_time:
        try:
            dt = datetime.fromisoformat(reset_time.replace("Z", "+00:00"))
            return dt.astimezone(timezone.utc).timestamp()
        except ValueError:
            pass
    reset_in = entry.get("reset_in_seconds")
    if isinstance(reset_in, (int, float)):
        return now + reset_in
    return None


def active_quota_prefix(payload: dict) -> str:
    model = payload.get("model") or {}
    raw = f"{model.get('id') or ''} {model.get('display_name') or ''}".lower()
    return "gemini-" if "gemini" in raw else "3p-"


def translate_quota(payload: dict) -> dict:
    quota = payload.get("quota")
    if not isinstance(quota, dict) or not quota:
        return payload
    prefix = active_quota_prefix(payload)
    scoped = {k: v for k, v in quota.items() if k.lower().startswith(prefix)}
    if scoped:
        quota = scoped
    now = time.time()
    rate_limits: dict[str, dict] = {}
    for name, entry in quota.items():
        if not isinstance(entry, dict):
            continue
        rem = entry.get("remaining_fraction")
        if not isinstance(rem, (int, float)):
            continue
        used_pct = max(0.0, min(100.0, (1.0 - rem) * 100.0))
        resets_at = parse_reset_epoch(entry, now)
        if resets_at is None:
            continue
        lname = name.lower()
        reset_in = entry.get("reset_in_seconds")
        if "week" in lname or "7d" in lname or (
            isinstance(reset_in, (int, float)) and reset_in > FIVE_HOUR_SECS
        ):
            target = "seven_day"
        else:
            target = "five_hour"
        # If multiple buckets map to the same window, keep the most consumed one.
        prev = rate_limits.get(target)
        if prev is None or used_pct > prev["used_percentage"]:
            rate_limits[target] = {
                "used_percentage": used_pct,
                "resets_at": resets_at,
            }
    if rate_limits:
        payload = dict(payload)
        payload["rate_limits"] = rate_limits
    return payload


def shorten_model(payload: dict) -> dict:
    model = payload.get("model")
    if not isinstance(model, dict):
        return payload
    name = model.get("display_name") or model.get("id")
    if not isinstance(name, str) or not name.strip():
        return payload
    # "Gemini Helium (High)" -> "Helium"; "Gemini 4 Neon (Medium)" -> "Neon"
    short = re.sub(r"\s*\([^)]*\)\s*$", "", name.strip())
    short = re.sub(r"^Gemini\s+(?:\d+(?:\.\d+)?\s+)?", "", short)
    if short:
        payload = dict(payload)
        model = dict(model)
        model["display_name"] = short
        payload["model"] = model
    return payload


def main() -> int:
    if not os.path.isfile(STATUSLINE_SH):
        return 0
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return 0
    translated = shorten_model(translate_quota(payload))
    proc = subprocess.run(
        ["bash", STATUSLINE_SH],
        input=json.dumps(translated),
        text=True,
    )
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
