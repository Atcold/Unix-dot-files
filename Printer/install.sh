#!/bin/sh
# HP Color LaserJet CP1215 on macOS, print dialog (⌘ P) included.
# Builds foo2zjs, bundles Ghostscript and GNU sed where the CUPS sandbox can
# read them, and adds the USB printer as the default queue.
# Usage: ./install.sh   (asks for the password for the system part)
set -e
here=$(cd "$(dirname "$0")" && pwd)
D=/Library/Printers/foo2zjs
queue=HP_Color_LaserJet_CP1215

uri=$(lpinfo -v | awk '/usb:.*CP1215/ {print $2; exit}')
[ -n "$uri" ] || { echo "Plug in the CP1215 by USB and switch it on first."; exit 1; }

brew install ghostscript gnu-sed dylibbundler
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT

# Driver: foo2hp with its bundled JBIG code, the wrapper, and its page helper
git clone --depth 1 https://github.com/OpenPrinting/foo2zjs.git "$build/foo2zjs"
make -C "$build/foo2zjs" LIBJBG="jbig.o jbig_ar.o" \
  jbig.o jbig_ar.o foo2hp foo2hp2600-wrapper foo2zjs-pstops

# The sandbox hides Homebrew's prefix from filters: copy gs with its libraries
mkdir -p "$build/bundle/libs"
cp "$(brew --prefix)/bin/gs" "$(brew --prefix)/bin/gsed" "$build/bundle/"
dylibbundler -of -b -x "$build/bundle/gs" -d "$build/bundle/libs/" \
  -p @executable_path/libs/ > /dev/null
cp -RL "$(brew --prefix ghostscript)/share/ghostscript" "$build/bundle/share"

sudo rm -rf "$D"
sudo mkdir -p "$D"
sudo cp "$build/foo2zjs/foo2hp" "$build/foo2zjs/foo2hp2600-wrapper" \
  "$build/foo2zjs/foo2zjs-pstops" "$here/cp1215-filter" "$D/"
sudo cp -R "$build/bundle/gs" "$build/bundle/gsed" "$build/bundle/libs" \
  "$build/bundle/share" "$D/"
sudo chown -R root:wheel "$D"
sudo chmod -R go-w "$D"
sudo chmod 755 "$D/foo2hp" "$D/foo2hp2600-wrapper" "$D/foo2zjs-pstops" \
  "$D/cp1215-filter" "$D/gs" "$D/gsed"
sudo lpadmin -p "$queue" -E -v "$uri" -P "$here/cp1215.ppd" -D "HP Color LaserJet CP1215"
sudo lpadmin -d "$queue"
echo "Done: $queue is the default printer."
