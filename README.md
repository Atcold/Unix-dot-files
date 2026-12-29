# Unix-dot-files

This repository aims to achieve the highest beauty in terms of Unix configuration dot-files.
This goal is not too ambitious since we are starting from my personal settings (he, he, he :wink:) which could be improved with forking and pull-requesting further updates.

[`CHEATSHEET.md`](CHEATSHEET.md) collects my Unix shortcuts and tips for Bash, Git, Vim, Tmux, the Mac, FFmpeg, LaTeX, Python tools, and networking.

Each folder holds the settings of one tool or system:

- [**Antigravity**](Antigravity/README.md): Antigravity's global instructions, hooks, and status line.
- [**Bash**](Bash/README.md): the shared `bashrc`, loaded by the Mac, Linux, and CIMS ones, and a cheatsheet.
- [**CIMS**](CIMS/): the `bashrc` for the CIMS cluster.
- [**Claude**](Claude/README.md): Claude Code's global instructions, rules, and hooks, shared with Codex, Antigravity, and OpenCode.
- [**Codex**](Codex/README.md): Codex's global instructions and hooks.
- [**Eza**](Eza/): the colour theme of `eza`, the `ls` replacement.
- [**Git**](Git/): the `gitconfig`.
- [**LaTeX**](LaTeX/): the `latexmkrc`, TeXstudio's settings, and a font-renaming script.
- [**Libs**](Libs/README.md): Python modules shared by the scripts.
- [**Linux**](Linux/): the Linux `bashrc` and terminal colours.
- [**Mac**](Mac/README.md): the Mac `bashrc`, Karabiner, the Terminal theme, and keeping the Mac's name.
- [**Nvim**](Nvim/README.md): Neovim, set up for the Obsidian vault.
- [**OpenCode**](OpenCode/README.md): OpenCode's plugin for the shared hooks.
- [**Printer**](Printer/README.md): the HP Color LaserJet CP1215 driver for macOS.
- [**Ranger**](Ranger/): the Ranger file manager's colours and icons.
- [**Scripts**](Scripts/README.md): small tools and services, each in its own folder.
- [**Termux**](Termux/README.md): Termux, the Linux terminal app on Android.
- [**Tmux**](Tmux/README.md): the `tmux.conf`, status-line scripts, and a cheatsheet.
- [**Vim**](Vim/README.md): the `vimrc`, its plugins, and a cheatsheet.


## Setting up your Mac

- Since I'm still using Bash (and I'm not moving to `zsh`) we should tell Mac to revert to the old shell. \
  `System Settings…` / `Users & Groups` / (`^-click`) `Advanced options…` / `Login shell` choose `/bin/bash`.
- Install [`brew`](https://brew.sh/).

## Installation instructions

Clone the repository

```bash
git clone https://github.com/Atcold/Unix-dot-files.git ~/.settings
```

Then, after having chosen the subfolder of interest (say for example [`Vim`](https://github.com/Atcold/Unix-dot-files/tree/master/Vim))

```bash
cd ~/.settings
cd Vim
./install.sh
```

Don't forget to backup your previous configuration, since it will be overwritten.

Installation is required once only. Then you will simply need to pull in any new update.


## Modernisation (work in progress)

I'm experimenting with a more modern terminal stack. Candidates under consideration:

- `eza` as the `ls` replacement (icons via the Nerd Font) — **already in.**
- `bash-completion@2` instead of the stale v1 we currently source; \
  possibly `carapace` on top for broader, any-command flag completion.
- [Ghostty](https://ghostty.org/) as the terminal, with `tmux` fixed to pass through all SGR codes (strikethrough, etc.).
- `nvim` superseding `vim`.

**Escape hatch:** the last known-good configuration is tagged `stable`. To revert at any time:

```bash
git checkout stable      # inspect / reinstall the old config
git checkout master      # back to the bleeding edge
```


# Better colours

Let's give to our *Unix* some pretty colours!


## Linux

`cd` into `Linux` and run `install.sh`. It will take care of everything.  
If you'd like only to fix the colours, then run `Linux/fix_colours.sh` only.

Bash is layered: `Bash/bashrc` holds the shared settings, and `Mac/bashrc` and `Linux/bashrc` add what is platform-specific before loading it.
On the CIMS cluster, run `CIMS/install.sh` instead: it links `~/.bashrc` to `CIMS/bashrc`, which loads the cluster defaults before the shared Linux settings.


## MacOS

In order to customise your *Terminal* application, you can simply import the file `Mac/Monokai.terminal` and set it as default.


# Substituting <kbd>Caps Lock</kbd> with <kbd>Ctrl</kbd>

Since you will never use your <kbd>Caps Lock</kbd> key, let's get another <kbd>Ctrl</kbd>, handy for our left pinkie when writing code in *Vim* within *Tmux*.
(Remember that <kbd>Esc</kbd> can be obtained by typing `^[`, that is <kbd>Ctrl</kbd>-<kbd>[</kbd>.)


## Ubuntu

In `/etc/default/keyboard` we ought to change something, so

```bash
sudo vim /etc/default/keyboard +/XKBOPTIONS
```

and let's set

```lua
XKBOPTIONS="ctrl:nocaps,compose:ralt"
```

> To exchange the position of <kbd>Caps Lock</kbd> and <kbd>Ctrl</kbd>, instead
> ```lua
> XKBOPTIONS="ctrl:swapcaps,compose:ralt"
> ```

and, therefore, run

```bash
sudo dpkg-reconfigure keyboard-configuration
```

We have also mapped the <kbd>AltGr</kbd> (the <kbd>Alt</kbd> on the right) to the *compose-key*, so that we can write accented letters in Ubuntu.
For example, we can type an *È* by typing <kbd>AltGr</kbd>-<kbd>`</kbd> <kbd>Shift</kbd>-<kbd>E</kbd>.
We can type an *é* with <kbd>AltGr</kbd>-<kbd>'</kbd> <kbd>E</kbd>.


## MacOS

`System Settings…` / `Keyboard` / `Keyboard Shortcuts…` / `Modifier Keys` / `Caps Lock` > choose `^ Control`.
