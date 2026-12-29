# deskreen-patch

Rebuilds Deskreen CE as a second screen for one known Mac.

- **Resolution**: it captures every pixel the screen draws, not one per point.
- **Address**: it shows the host's fixed address in place of the Wi-Fi address and QR code, and names the viewing Mac in its prompts.
- **Look**: the app window and the viewer page get a plain dark theme with Set3 accents and a new icon.
- **Permission**: the app is signed with a local identity that stays the same, so macOS keeps its Screen Recording permission across rebuilds.

```sh
build.sh path/to/config
```

It prints `up to date` when the installed app already matches. Otherwise it quits Deskreen, installs the new build, and reopens Deskreen if it was running. Run it again after every `brew upgrade --cask deskreen`; if the new version changed a text the patch looks for, `patch.py` stops with an error and nothing is installed.

## How it builds

- **`build.sh`**: unpacks the app's `app.asar` from Homebrew's cached installer, patches it, packs it again, writes the new hash into `Info.plist`, and signs the app.
- **`patch.py`**: the changes to Deskreen's interface.
- **`alf.css`** and **`viewer.css`**: the themes of the app window and the viewer page.

## Install

Deskreen comes from `brew install --cask deskreen`. `build.sh` also needs `npx` (Node), `rsvg-convert` (librsvg), and Xcode's command-line tools. The signing identity is a self-signed certificate in the login keychain, made once:

```sh
openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj "/CN=Deskreen local" -addext "keyUsage=critical,digitalSignature" -addext "extendedKeyUsage=critical,codeSigning" -keyout key.pem -out cert.pem
openssl pkcs12 -export -legacy -inkey key.pem -in cert.pem -name "Deskreen local" -passout pass:tmp -out id.p12
security import id.p12 -k ~/Library/Keychains/login.keychain-db -P tmp -T /usr/bin/codesign
```

Then delete the three files. The first signing asks for the login password; *Always Allow* keeps later builds quiet.

## Settings

The config file sets shell variables:

- **`SHARER`**: the Mac running Deskreen.
- **`HOST`**: its address, as the viewer reaches it.
- **`VIEWER`** and **`VIEWER_IP`**: the Mac showing the stream, and its address, which names it in the connection prompt.
- **`CAPTURE_SCALE`**: pixels captured per point, 2 by default.
- **`SEND_SCALE`**: pixels per point sent to the viewer, `CAPTURE_SCALE` by default. Set it to the viewer's panel width over the screen's width in points, so an older viewer decodes fewer pixels and keeps up. On a 2017 MacBook Pro showing a 3840-pixel screen, `SEND_SCALE=1.5` cut the lag while scrolling from 1.5 s to 0.05 s.
- **`IDENTITY`**: the signing identity, `Deskreen local` by default.

## Licence

MIT.
