# pdf-show

`pdf-show` opens PDFs side by side on the screen next to the terminal, or on another Mac.

```sh
pdf-show [--to <peer>] [--fit] [--page <n>] a.pdf [b.pdf …]
```

- **By day**: the files open in Skim, which reloads itself on every rebuild.
- **After sunset**: the files open in Preview with View ▸ Use Dark Appearance for PDF. Every Preview document is closed first, because Preview names windows by file name alone. A PDF whose first page is already dark, such as slides on black, keeps its colours.
- **Night**: it falls at sunset in the time zone's main city, New York or Rome.
- **Layout**: the script finds the screen beside the one holding the terminal, lays the windows in a grid of columns at least about 720 px wide, and prints which app took the files.
- **`--to <peer>`**: copies the PDFs with rsync to `/tmp/pdf-show/` on another Mac over ssh, and opens them in Skim there.
- **`--fit`**: resizes the front Skim window to the desktop and zooms the page to fit.
- **`--page <n>`**: jumps to page `n`.
