# pdf-show

`pdf-show` opens PDFs side by side on the screen next to the terminal.

```sh
pdf-show a.pdf [b.pdf …]
```

- **By day**: the files open in Skim, which reloads itself on every rebuild.
- **After sunset**: the files open in Preview with View ▸ Use Dark Appearance for PDF. Every Preview document is closed first, because Preview names windows by file name alone.
- **Night**: it falls at the time zone's own sunset, from a NOAA approximation, with cities for New York and Rome.
- **Layout**: the script finds the screen beside the one holding the Terminal, lays the windows in a grid of columns at least about 720 px wide, and prints which app took the files.
