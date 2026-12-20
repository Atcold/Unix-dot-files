# besagent-watch

BigFix's agent (`BESAgent`, an endpoint management agent that IT departments install) leaks memory: on one Mac it grew to 13 GB in three and a half days and pushed the Mac into swap, and after a restart it grew by 400 to 600 MB an hour. macOS cannot cap one process's memory, so a launch daemon checks the agent every 20 minutes and restarts it with `launchctl kickstart -k system/com.bigfix.BESAgent` once its footprint passes 200 MB. A fresh agent uses about 70 MB.

The footprint comes from `top`'s MEM column, which counts compressed memory; `ps` reports only resident memory, which showed the 13 GB agent at 119 MB.

## Install

    sudo ./install.sh

It copies the script to `/usr/local/libexec/besagent-watch` and the plist to `/Library/LaunchDaemons/`, then loads the daemon. Each restart adds a line to `/var/log/besagent-watch.log`.

## Settings

The limit in MB is the second item of `ProgramArguments` in `local.besagent-watch.plist`, and the interval in seconds is `StartInterval`. Run `install.sh` again after changing either.
