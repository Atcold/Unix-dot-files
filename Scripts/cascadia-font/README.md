# cascadia-font

`patch_cascadia_font.py` turns Caskaydia Cove Nerd Font, Cascadia Code with the Nerd Font icons added, into AlfFONT, the terminal font. AlfFONT is written beside the original as its own family, so both stay installed.

```sh
uv run --with fonttools --quiet python Scripts/cascadia-font/patch_cascadia_font.py ~/Library/Fonts/CaskaydiaCoveNerdFont-ExtraLight.ttf
```

- **Pinyin**: Cascadia lacks seven tone-marked vowels (ǐ, ǒ, ǔ, and the four tones of ü). They are assembled from letters and marks already in the font, so pinyin keeps the font's shapes and stays aligned.
- **Mac keys**: ⌘, ⌥, ⇧, and ⌃ are copied from Menlo and fitted to one cell. Menlo is Apple's, so Termux, which lacks it, skips this step.
- **Ligatures**: `<=` and `<<=` stay two characters, because they are assignments in Verilog and C. Runs of hyphens, such as git's `-----`, stay plain, while `->`, `<--`, and `|--` still join.

`Mac/install.sh` and `Termux/install.sh` run it when they install the font.
