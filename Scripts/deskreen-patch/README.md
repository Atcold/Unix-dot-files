# deskreen-patch

Rebuilds Deskreen CE as a second screen for one known Mac. It captures at full pixel resolution instead of point size, shows a fixed host address in place of the Wi-Fi address and QR code, names the viewing Mac in its prompts, and gives both the app window and the viewer page a plain dark theme with Set3 accents and a new icon. Deskreen keeps its interface in `app.asar`, so `build.sh` unpacks the pristine app from Homebrew's cached installer, applies `patch.py` with `alf.css` (app window) and `viewer.css` (viewer page), packs it again, writes the new archive hash into `Info.plist`, and signs the app with a local identity. Because the identity stays the same, macOS keeps the Screen Recording permission across rebuilds.

## Example

```bash
build.sh path/to/config
```

It prints `up to date` when the installed app already matches, and otherwise quits Deskreen, installs the new build, and reopens Deskreen if it was running. Run it again after every `brew upgrade --cask deskreen`. If a new Deskreen version changes a text the patch looks for, `patch.py` stops with an error and nothing is installed.

## Install

Deskreen comes from `brew install --cask deskreen`; `build.sh` also needs `npx` (Node), `rsvg-convert` (librsvg), and Xcode's command-line tools. The signing identity is a self-signed code-signing certificate in the login keychain, created once:

```bash
openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj "/CN=Deskreen local" -addext "keyUsage=critical,digitalSignature" -addext "extendedKeyUsage=critical,codeSigning" -keyout key.pem -out cert.pem
openssl pkcs12 -export -legacy -inkey key.pem -in cert.pem -name "Deskreen local" -passout pass:tmp -out id.p12
security import id.p12 -k ~/Library/Keychains/login.keychain-db -P tmp -T /usr/bin/codesign
```

Then delete the three files. The first signing asks for the login password; *Always Allow* keeps later builds quiet.

## Settings

The config file is shell variables: `SHARER` (the Mac running Deskreen), `HOST` (its address as the viewer reaches it), `VIEWER` (the Mac showing the stream), `VIEWER_IP` (the viewer's address, used to name it in the connection prompt), and optionally `CAPTURE_SCALE`, `SEND_SCALE`, and `IDENTITY`. `CAPTURE_SCALE` is the number of pixels captured per point, 2 by default, which keeps every pixel the screen draws. `SEND_SCALE`, equal to `CAPTURE_SCALE` by default, is the number of pixels per point sent to the viewer. When it is smaller, a stream transform redraws every captured frame into a smaller canvas on the GPU with the high-quality filter, and Deskreen streams the result. Set it to the viewer's panel width divided by the screen's width in points, so the stream arrives at the panel's own pixels: an older viewer then decodes far fewer pixels and keeps up, and text stays as sharp as a Lanczos shrink. On a 2017 MacBook Pro showing a 3840-pixel screen, sending all pixels queued frames for 1.5 s while scrolling, and `CAPTURE_SCALE=2` with `SEND_SCALE=1.5` for 0.05 s. `IDENTITY` names the signing identity, `Deskreen local` by default.

## Licence

MIT.
