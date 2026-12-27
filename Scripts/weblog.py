"""One request log for the droid's web servers: a line per request, with the time, where it
came from, the status, the method, and the path, plus the browser for requests from the
internet. A key given as ?k= is written as k=…, so the log never holds a key. Each server
passes a pattern for the paths it polls or serves as plain files, so they stay out. A log that passes
1 MB moves to <name>.1, replacing the older one, so each server keeps at most 2 MB."""
import re
import threading
import time
from pathlib import Path

LIMIT = 1 << 20
LOCK = threading.Lock()


def write(log, handler, status, quiet=None):
    """Append handler's request to the log at path log, unless its path matches the pattern quiet."""
    path = handler.path
    if quiet and re.match(quiet, path.split("?", 1)[0]):
        return
    status = getattr(status, "value", status)
    path = re.sub(r"([?&]k=)[^&]*", r"\1…", path)
    # Funnel's proxy connects from 127.0.0.1 and names the visitor in X-Forwarded-For
    forwarded = handler.headers.get("X-Forwarded-For", "")
    if forwarded or handler.headers.get("Tailscale-Funnel-Request"):
        who = "public " + (forwarded.split(",")[0].strip() or "?")
        agent = handler.headers.get("User-Agent", "-")[:120]
    else:
        who = "tailnet " + handler.client_address[0]
        agent = ""
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{who}\t{status}\t{handler.command} {path}"
    line = line + (f"\t{agent}" if agent else "") + "\n"
    log = Path(log).expanduser()
    with LOCK:
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            if log.exists() and log.stat().st_size > LIMIT:
                log.replace(log.with_name(log.name + ".1"))
            with open(log, "a") as f:
                f.write(line)
        except OSError:
            pass
