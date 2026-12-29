# maclink

`maclink` checks the Thunderbolt or Ethernet, Wi-Fi, and tailnet links between two Macs, with parallel pings and coloured, aligned output. It also sets manual IPv4 addresses on the links.

- **`maclink [peer] [--detail]`**: checks the three links.
- **`maclink set-tb <local-ip> <peer> <peer-ip> [--hosts]`**: sets the addresses on `Thunderbolt Bridge`. `--hosts` also adds `<localhost>-tb` entries to `/etc/hosts` on both Macs; `--local-name` and `--peer-name` change those names.
- **`maclink set-usb <local-ip> <peer> <peer-ip>`**: sets the addresses on an active `USB Ethernet` service.

## Install

```sh
ln -s ~/.settings/Scripts/maclink/maclink.py ~/.local/bin/maclink
```
