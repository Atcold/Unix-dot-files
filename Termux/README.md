# Termux settings

Settings for Termux, the Linux terminal app on Android, as used on `AlfDROID`.

## Install

```
pkg install git
git clone git@github.com:Atcold/Unix-dot-files.git ~/.settings
cd ~/.settings/Termux && ./install.sh <device>   # e.g. alfdroid or alfdroid2
```

The installer sets up:

- **tools**: `git`, `tmux`, `neovim`, `python`, and the rest, with `pkg`.
- **Termux**: `termux.properties`, the Monokai colours, and the `AlfFONT` terminal font.
- **shell**: `bashrc`, which loads the shared `Bash/bashrc`, plus the Git and Neovim settings. The prompt takes the phone's name from `$PREFIX/etc/machine-info`, and `htop` runs as root through `htop-root`. On a phone without root, `./adb-htop` shows every core and process from a computer with USB debugging, by running Termux's `htop` through `adb`.
- **Android**: on a rooted phone, through `su`, Tailscale as the always-on VPN, no battery optimisation for Tailscale and Termux, and the clock from the network. Without root, run the same four commands from a computer with `adb shell`; they are in `install.sh`.

## Services

`Termux:Boot` runs each script in `~/.termux/boot`, linked by `install.sh <device>` to `boot-<device>/` (`boot-alfdroid/` or `boot-alfdroid2/`). A `# status:` line in each script names its services for the status page.

- **sshd** (`boot/start-sshd`, port 8022): SSH, the wake lock, and a nudge to Tailscale after boot.
- **home** (`boot/home`, port 8000): the homepage and its status page, in `home/`.
- **radio** and **icecast** (`boot/radio`, ports 8080 and 8001): the radio, in `Scripts/radio/`.
- **droid-serve** (`boot/radio`): a second Tailscale, built in Termux, that publishes the pages through Funnel, which the Android Tailscale app lacks.
- **cucina** (`boot/cucina`, port 8082): the recipes, in `Scripts/cucina/`.
- **gchat** (`boot/gchat`, port 8090): Google Chat for Muse, in `gchat/`.
- **navidrome** (`boot/navidrome`, port 4533): the music server, playing `~/music`.
- **music-sync** (`boot/music-sync`): copies AlfSPARK's finished downloads into `~/music` once an hour, and while AlfSPARK does not answer, asks again every 5 min.
- **net-watchdog** (`boot/net-watchdog`): checks every minute that Tailscale's server answers. After 3 misses it turns Wi-Fi off and on, because an access point can drop the phone while the phone still thinks it is connected; after 20 misses it reboots the phone, once it has been up for 30 min. It logs each event to `~/.local/share/net-watchdog.log`.
