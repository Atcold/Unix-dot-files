# HP Color LaserJet CP1215 on macOS

HP made no macOS driver for this printer. This folder sets it up so that the print dialog (⌘ P) works, using Rick Richardson's open-source [foo2zjs](https://github.com/OpenPrinting/foo2zjs) driver, now maintained by OpenPrinting.

## Install

Plug the printer in by USB, switch it on, and run:

```bash
cd ~/.settings/Printer
./install.sh
```

It installs Homebrew's `ghostscript`, `gnu-sed`, and `dylibbundler`, builds foo2zjs, copies everything into `/Library/Printers/foo2zjs/`, and adds the queue `HP_Color_LaserJet_CP1215` as the default printer. Run it again after a Ghostscript update you want to pick up.

## How it prints

- **`cp1215.ppd`**: the queue's description, A4 only, with a Color or Grayscale menu. macOS refuses raw queues, and its `*cupsFilter` line sends the PDF to the filter. Its `*APPrinterIconPath` line picks macOS's laser printer icon, which otherwise falls back to the inkjet one for a PDF queue.
- **`cp1215-filter`**: the CUPS filter. It runs `foo2hp2600-wrapper -p9 -z1 [-c] -d1`, which renders the page with Ghostscript and encodes it for the printer.

macOS runs print filters in a sandbox that hides Homebrew's folder, so the filter cannot use `gs` and `gsed` from there. The installer copies them, with Ghostscript's libraries and resource files, into `/Library/Printers/foo2zjs/`, which the sandbox lets filters read.

## Settings

Paper is A4. The printer has no duplex unit: print one side, then put the sheet back face down for the other.

## Licence

foo2zjs is GPL-2.0, by Rick Richardson and the OpenPrinting contributors.
