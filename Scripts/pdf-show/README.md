# pdf-show

`pdf-show` opens PDFs side by side on the screen next to the terminal, or on another Mac.

```sh
pdf-show [--to <peer>] [--fit] [--page <n>] a.pdf [b.pdf …]
```

- **By day**: the files open in Skim, which reloads itself on every rebuild.
- **After sunset**: the files open in Preview with View ▸ Use Dark Appearance for PDF. Every Preview document is closed first, because Preview names windows by file name alone. A PDF whose first page is already dark, such as slides on black, keeps its colours.
- **Before macOS 26**: Preview has no dark appearance, so at night Skim shows a dark copy that `pdf-darken` writes to `/tmp/pdf-show/dark/`. It uses Preview's colours: each sRGB channel `c` becomes `1 − m + (c − m)/2`, with `m` the mean of the three, while images and gradients keep theirs and the paper turns grey 30. A watcher in the background remakes the copy after every rebuild, and syncs it with `--to`, until the document is closed in Skim. `pdf-darken` runs with uv, which fetches pikepdf.
- **Night**: it falls at sunset in the time zone's main city, New York or Rome.
- **Layout**: the script finds the screen beside the one holding the terminal, lays the windows in a grid of columns at least about 720 px wide, and prints which app took the files.
- **`--to <peer>`**: copies the PDFs with rsync to `/tmp/pdf-show/` on another Mac over ssh, and shows them there the same way, Skim by day and dark Preview after sunset.
- **`--fit`**: in Skim, resizes the front window to the desktop and zooms the page to fit.
- **`--page <n>`**: in Skim, jumps to page `n`.
