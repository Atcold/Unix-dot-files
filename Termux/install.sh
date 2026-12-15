echo 'Installing essential command line tools'

pkg install -y git bash-completion eza fzf ripgrep htop tmux openssh neovim vim python uv ncurses-utils

echo 'Done.'


echo 'Installing Termux configurations'

mkdir -p $HOME/.termux
rm -rf $HOME/.termux/termux.properties $HOME/.termux/colors.properties
ln -s $(pwd)/termux.properties $HOME/.termux/termux.properties
ln -s $(pwd)/colors.properties $HOME/.termux/colors.properties

# Termux:Boot runs the scripts in ~/.termux/boot when the phone starts. Each script is
# linked from the folder that owns it, so any part of the settings can add a service.
if [ -L $HOME/.termux/boot ]; then rm -f $HOME/.termux/boot; fi
mkdir -p $HOME/.termux/boot
rm -f $HOME/.termux/boot/start-sshd
ln -s $(pwd)/boot/start-sshd $HOME/.termux/boot/start-sshd

# The terminal font: AlfFONT, Cascadia's ExtraLight Nerd Font face patched by Scripts/,
# as on the Mac, without the Mac key symbols, which come from Menlo. Termux takes one
# font file and derives bold and italic from it.
FONT_TMP="$(mktemp -d)"
curl -L https://github.com/ryanoasis/nerd-fonts/releases/latest/download/CascadiaCode.tar.xz | tar xJf - -C "$FONT_TMP"
uv run --with fonttools --quiet python ../Scripts/patch_cascadia_font.py "$FONT_TMP/CaskaydiaCoveNerdFont-ExtraLight.ttf"
cp "$FONT_TMP/AlfFONT-ExtraLight.ttf" $HOME/.termux/font.ttf
rm -rf "$FONT_TMP"
termux-reload-settings

echo 'Done.'


echo 'Installing Bash configurations'

rm -rf $HOME/.bashrc
ln -s $(pwd)/bashrc $HOME/.bashrc

echo 'Done.'


echo 'Installing Git configurations'

rm -rf ~/.gitconfig
ln -s $(dirname $(pwd))/Git/gitconfig $HOME/.gitconfig

echo 'Done.'


echo 'Installing Neovim configuration'

mkdir -p ~/.config
rm -rf ~/.config/nvim
ln -s $(dirname $(pwd))/Nvim ~/.config/nvim
nvim --headless "+Lazy! sync" +qa

echo 'Done.'
