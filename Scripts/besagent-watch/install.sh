#!/bin/bash
# Installs the BESAgent watcher as a root launch daemon. Run with sudo.
set -e
cd "$(dirname "$0")"

install -d -o root -g wheel /usr/local/libexec
install -o root -g wheel -m 755 besagent-watch /usr/local/libexec/besagent-watch
install -o root -g wheel -m 644 local.besagent-watch.plist /Library/LaunchDaemons/local.besagent-watch.plist

launchctl bootout system/local.besagent-watch 2>/dev/null || true
launchctl bootstrap system /Library/LaunchDaemons/local.besagent-watch.plist
echo "installed; restarts go to /var/log/besagent-watch.log"
