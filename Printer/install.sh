#!/bin/sh
# HP Color LaserJet CP1215 on macOS, print dialog (⌘P) included, with every option
# of foo2zjs's own PPD. Builds foo2zjs and Ghostscript, fetches the CP1215 colour
# profiles, bundles them with GNU sed where the CUPS sandbox can read them, and adds
# the USB printer as the default queue, printing 2 bits per ink.
# Usage: ./install.sh   (asks for the password for the system part)
set -e
here=$(cd "$(dirname "$0")" && pwd)
D=/Library/Printers/foo2zjs
queue=HP_Color_LaserJet_CP1215
icon=/System/Library/Frameworks/ApplicationServices.framework/Versions/A/Frameworks/PrintCore.framework/Versions/A/Resources/GenericPostscriptPrinter.icns

# The printer's USB address: from the existing queue, or else from the connected printer
uri=$(lpstat -v "$queue" 2>/dev/null | awk '{print $NF; exit}')
[ -n "$uri" ] || uri=$(lpinfo -v | awk '/usb:.*CP1215/ {print $2; exit}')
[ -n "$uri" ] || { echo "Plug in the CP1215 by USB and switch it on first."; exit 1; }

brew install gnu-sed
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
mkdir -p "$build/root/bin" "$build/root/share/foo2hp/icm"

# Driver: foo2hp and the colour profile converter, each with its bundled library,
# the wrapper set to look for its files in $D, and its page helper
git clone --depth 1 https://github.com/OpenPrinting/foo2zjs.git "$build/foo2zjs"
make -C "$build/foo2zjs" LIBJBG="jbig.o jbig_ar.o" PREFIX="$D" \
  jbig.o jbig_ar.o foo2hp foo2hp2600-wrapper foo2zjs-pstops
(cd "$build/foo2zjs/icc2ps" && make foo2zjs-icc2ps LIB="$(echo cms*.c)" > /dev/null 2>&1)
# The wrapper writes its colour-profile files to /tmp, which the sandbox denies: use CUPS's $TMPDIR
sed -i '' 's|/tmp/|${TMPDIR:-/tmp}/|g' "$build/foo2zjs/foo2hp2600-wrapper"
cp "$build/foo2zjs/foo2hp" "$build/foo2zjs/foo2hp2600-wrapper" \
  "$build/foo2zjs/foo2zjs-pstops" "$build/foo2zjs/icc2ps/foo2zjs-icc2ps" "$build/root/bin/"

# Colour profiles, from the archives foo2zjs's getweb uses for the CP1215
mkdir "$build/icm"
for archive in hp1215 hpclj2600n km2430; do
  curl -fsSL "https://www.quirinux.org/printers/$archive.tar.gz" | tar -xz -C "$build/icm"
done
find "$build/icm" -name '*.icm' ! -name 'km2430_[!2]*.icm' -exec cp {} "$build/root/share/foo2hp/icm/" \;

# Ghostscript with its cups device, which writes the CUPS raster that 2 bits per ink needs.
# Homebrew builds it without that device. This build uses only macOS's own libraries.
gsv=10.08.1
curl -fsSL "https://github.com/ArtifexSoftware/ghostpdl-downloads/releases/download/gs$(echo $gsv | tr -d .)/ghostpdl-$gsv.tar.xz" -o "$build/gs.tar.xz"
echo "907c16d16b29ffcc4932dc92ce11b4e792e1ff69ae492d7a1b4f86c46f7d6eb7  $build/gs.tar.xz" | shasum -a 256 -c -
tar -xf "$build/gs.tar.xz" -C "$build"
(cd "$build/ghostpdl-$gsv" && ./configure --enable-cups --without-x --disable-gtk --without-tesseract \
  --disable-compile-inits --disable-fontconfig --disable-dbus --without-libidn > /dev/null && make -j8 > /dev/null)
mkdir -p "$build/root/share/ghostscript"
cp "$build/ghostpdl-$gsv/bin/gs" "$build/root/bin/"
cp -R "$build/ghostpdl-$gsv/Resource" "$build/ghostpdl-$gsv/lib" "$build/ghostpdl-$gsv/iccprofiles" "$build/root/share/ghostscript/"

# The PPD: foo2zjs's own for the CP1215, sending PDF to our filter, A4, colour, and 2 bits by default.
# Its Copies menu goes: the print dialog's own Copies field already makes the copies in CUPS.
perl -ne "if (/^\*OpenUI \*Copies/ .. /^\*CloseUI: \*Copies/) { next } next if /^\*(Param)?CustomCopies/;
  if (/^\*cupsFilter:/) { print qq{*cupsFilter: \"application/vnd.cups-pdf 0 $D/cp1215-filter\"\n*APPrinterIconPath: \"$icon\"\n} unless \$done++; next }
  s/^\*Default(PageSize|PageRegion|ImageableArea|PaperDimension): Letter/*Default\$1: A4/;
  s/^\*DefaultColorMode: Monochrome/*DefaultColorMode: Color/;
  s/^\*DefaultBitsPerPlane: 1-BPP/*DefaultBitsPerPlane: 2-BPP/; print" \
  "$build/foo2zjs/PPD/HP-Color_LaserJet_CP1215.ppd" > "$build/cp1215.ppd"

# The sandbox hides Homebrew's prefix from filters: copy gsed
cp "$(brew --prefix)/bin/gsed" "$build/root/bin/"
cp "$here/cp1215-filter" "$here/cp1215-options.awk" "$build/root/"

sudo rm -rf "$D"
sudo cp -R "$build/root" "$D"
sudo chown -R root:wheel "$D"
sudo chmod -R go-w "$D"
sudo chmod 755 "$D/cp1215-filter" "$D"/bin/*
sudo lpadmin -p "$queue" -E -v "$uri" -P "$build/cp1215.ppd" -D "HP Color LaserJet CP1215"
sudo lpadmin -d "$queue"
echo "Done: $queue is the default printer."
