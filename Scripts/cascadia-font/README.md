# cascadia-font

`patch_cascadia_font.py` turns Cascadia Code, as Caskaydia Cove, into AlfFONT, the terminal font.

```sh
uv run --with fonttools --quiet python Scripts/cascadia-font/patch_cascadia_font.py ~/Library/Fonts/CaskaydiaCoveNerdFont-ExtraLight.ttf
```

- **Pinyin**: the seven tone-marked vowels Cascadia lacks (ǐ, ǒ, ǔ, and the four tones of ü) are assembled from letters and marks already in the font, so pinyin keeps the font's own shapes and stays aligned.
- **Mac keys**: ⌘, ⌥, ⇧, and ⌃ take one cell.
- **Ligatures**: `->`, `=>`, and `!=` draw as one sign.

`Mac/install.sh` and `Termux/install.sh` run it when they install the font.
