#!/bin/bash
# Rebuilds the patched Deskreen CE from Homebrew's cached installer and installs it.
# Usage: build.sh <config>
set -e
here=$(cd "$(dirname "$0")" && pwd)
config=${1:?usage: build.sh <config>}
set -a; . "$config"; set +a
app="/Applications/Deskreen CE.app"
identity=${IDENTITY:-Deskreen local}

work=$(mktemp -d)
mnt="$work/dmg"
trap 'hdiutil detach -quiet "$mnt" 2>/dev/null; rm -rf "$work"' EXIT

# The pristine app comes from the installer Homebrew keeps in its cache.
dmg=$(brew --cache --cask deskreen)
[ -f "$dmg" ] || brew fetch --cask deskreen
hdiutil attach -quiet -nobrowse -readonly -mountpoint "$mnt" "$dmg"

npx --yes @electron/asar extract "$mnt/Deskreen CE.app/Contents/Resources/app.asar" "$work/app"
python3 "$here/patch.py" "$work/app"
npx --yes @electron/asar pack "$work/app" "$work/app.asar" --unpack-dir "**/{wrtc-darwin-arm64,jszip,resources}"

# Electron checks the asar header against this hash in Info.plist.
hash=$(python3 -c '
import struct, hashlib, sys
f = open(sys.argv[1], "rb"); d = f.read(16)
n = struct.unpack("<I", d[12:16])[0]
print(hashlib.sha256(f.read(n)).hexdigest())' "$work/app.asar")

mkdir "$work/icon.iconset"
for s in 16 32 128 256 512; do
  rsvg-convert -w $s -h $s "$here/icon.svg" -o "$work/icon.iconset/icon_${s}x${s}.png"
  rsvg-convert -w $((s*2)) -h $((s*2)) "$here/icon.svg" -o "$work/icon.iconset/icon_${s}x${s}@2x.png"
done
iconutil -c icns "$work/icon.iconset" -o "$work/icon.icns"

installed=$(plutil -extract 'ElectronAsarIntegrity.Resources/app\.asar.hash' raw "$app/Contents/Info.plist" 2>/dev/null || true)
if [ "$hash" = "$installed" ] && cmp -s "$work/icon.icns" "$app/Contents/Resources/icon.icns"; then
  echo "up to date, asar hash $hash"
  exit 0
fi

# Replacing the app under a running Deskreen breaks it: quit it and wait until it is gone.
was_running=$(pgrep -x "Deskreen CE" >/dev/null && echo yes || true)
pkill -x "Deskreen CE" || true
while pgrep -x "Deskreen CE" >/dev/null; do sleep 0.5; done

# A Homebrew upgrade installs the app from the same installer, so the app's other files match it.
rsync -a --delete "$mnt/Deskreen CE.app/" "$app/"
cp "$work/app.asar" "$app/Contents/Resources/app.asar"
rsync -a --delete "$work/app.asar.unpacked/" "$app/Contents/Resources/app.asar.unpacked/"
plutil -replace 'ElectronAsarIntegrity.Resources/app\.asar.hash' -string "$hash" "$app/Contents/Info.plist"
cp "$work/icon.icns" "$app/Contents/Resources/icon.icns"
# A stable local identity keeps the Screen Recording permission across rebuilds.
codesign --force --deep --sign "$identity" "$app"
touch "$app"
echo "installed, asar hash $hash"
[ -n "$was_running" ] && open -a "Deskreen CE"
exit 0
