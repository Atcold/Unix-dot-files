# HP Color LaserJet CP1215 on macOS

HP made no macOS driver for this printer. This folder sets it up so that the print dialog (⌘P) works, with every option of Rick Richardson's open-source [foo2zjs](https://github.com/OpenPrinting/foo2zjs) driver, now maintained by OpenPrinting.

## Install

Plug the printer in by USB, switch it on, and run:

```bash
cd ~/.settings/Printer
./install.sh
```

It installs Homebrew's `gnu-sed`, builds foo2zjs, downloads the CP1215 colour profiles from the archives foo2zjs's `getweb` uses, builds Ghostscript from Artifex's source with its `cups` device, copies everything into `/Library/Printers/foo2zjs/`, and adds the queue `HP_Color_LaserJet_CP1215` as the default printer. To move to a newer Ghostscript, change the version and checksum in `install.sh` and run it again.

## How it prints

- **The PPD**: foo2zjs's own `PPD/HP-Color_LaserJet_CP1215.ppd`, with A4 and colour as defaults. Its menus appear under Printer Features in the print dialog. The installer replaces its filter line, so PDFs go to `cp1215-filter`, and adds an `*APPrinterIconPath` line for macOS's laser printer icon.
- **`cp1215-filter`**: the CUPS filter. It runs `foo2hp2600-wrapper`, which renders the page with Ghostscript and encodes it for the printer.
- **`cp1215-options.awk`**: builds the wrapper's flags from the PPD, as `foomatic-rip` does. Each option takes the job's choice or the PPD's default, and the PPD's `*FoomaticRIPOptionSetting` lines give its flag.

macOS runs print filters in a sandbox that hides Homebrew's folder and forbids writing to `/tmp`. The installer puts `gs`, its resource files, and `gsed` into `/Library/Printers/foo2zjs/`, which the sandbox lets filters read, and points the wrapper's temporary files at `$TMPDIR`, the folder CUPS gives each filter. Homebrew's Ghostscript has no `cups` device, which 2 bits per ink needs, so the installer builds its own.

## Settings

Defaults are A4, colour, 2 bits per ink, plain paper, and single-sided. For text-only pages, Color Mode › Monochrome gives the sharpest letters. For two-sided printing, choose Duplex in the General group of the printer options: the printer prints the first side, you put the stack back, and the green button prints the other side.

## Licence

foo2zjs is GPL-2.0, by Rick Richardson and the OpenPrinting contributors.
