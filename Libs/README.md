# Libs

Python modules that several tools import. A tool adds this folder to `sys.path` before the import.

- **`weblog.py`**: the request log of the web servers on the Termux host: the homepage, Dizionario, Cucina, and the radio. Each request becomes one line of `requests.log`: the time, the tailnet or the internet with the address, the status, the path, and for the internet the browser. A key in `?k=` is written as `k=…`, each server names the paths it leaves out, and a log over 1 MB moves to `requests.log.1`.
