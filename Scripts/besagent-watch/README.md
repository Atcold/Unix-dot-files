# besagent-watch

BigFix's agent (`BESAgent`), the endpoint management agent IT departments install, leaks memory. On one Mac it grew to 13 GB in three and a half days and pushed the Mac into swap. macOS cannot cap one process's memory, so a launch daemon restarts the agent instead.

- **Check**: every 20 minutes, the daemon reads the agent's footprint from `top`'s MEM column, which counts compressed memory. `ps` shows only resident memory, which put the 13 GB agent at 119 MB.
- **Restart**: past 200 MB, it runs `launchctl kickstart -k system/com.bigfix.BESAgent`. A fresh agent uses about 70 MB and grows by 400 to 600 MB an hour.
- **Log**: each restart adds a line to `/var/log/besagent-watch.log`.

## Install

```sh
sudo ./install.sh
```

It copies the script to `/usr/local/libexec/besagent-watch` and the plist to `/Library/LaunchDaemons/`, then loads the daemon.

## Checking it

```sh
launchctl print system/local.besagent-watch | grep -E "runs|last exit|run interval"
tail /var/log/besagent-watch.log
top -l 1 -pid "$(pgrep -x BESAgent)" -stats pid,mem
```

- **Daemon**: `runs` goes up by one every 20 minutes, and `last exit code = 0` means the last check worked. Between checks the state shows `not running`, because each check exits when it is done.
- **Restarts**: the log's last lines, with the footprint that triggered each one.
- **Agent**: its footprint now, as the daemon reads it.

## Settings

- **Limit**: the second item of `ProgramArguments` in `local.besagent-watch.plist`, in MB.
- **Interval**: `StartInterval` in the same plist, in seconds.

Run `install.sh` again after changing either.
