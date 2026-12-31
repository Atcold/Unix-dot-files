DEVICE="${1:-}"
if [ -z "$DEVICE" ] && [ -f "$PREFIX/etc/machine-info" ]; then
    DEVICE="$(grep '^PRETTY_HOSTNAME=' "$PREFIX/etc/machine-info" | cut -d= -f2 | tr '[:upper:]' '[:lower:]')"
fi
if [ -z "$DEVICE" ] || [ ! -d "$(pwd)/boot-$DEVICE" ]; then
    echo "Usage: ./install.sh <device>  (available: $(ls -d boot-* 2>/dev/null | sed 's/^boot-//' | tr '\n' ' '))" >&2
    exit 1
fi

echo "Installing essential command line tools for $DEVICE"

pkg install -y git bash-completion eza fzf ripgrep htop tmux openssh neovim vim python uv ncurses-utils

echo 'Done.'


echo 'Installing Termux configurations'

mkdir -p $HOME/.termux
rm -rf $HOME/.termux/termux.properties $HOME/.termux/colors.properties
ln -s $(pwd)/termux.properties $HOME/.termux/termux.properties
ln -s $(pwd)/colors.properties $HOME/.termux/colors.properties

# Termux:Boot runs the scripts in ~/.termux/boot when the phone starts. That folder is a
# link to boot-$DEVICE/ here, so only this device's services start with the phone. A
# real folder left from an older install is kept aside as boot.old.
if [ -d $HOME/.termux/boot ] && [ ! -L $HOME/.termux/boot ]; then
    mv $HOME/.termux/boot $HOME/.termux/boot.old
fi
ln -sfn "$(pwd)/boot-$DEVICE" $HOME/.termux/boot

# The terminal font: AlfFONT, Cascadia's ExtraLight Nerd Font face patched by Scripts/,
# as on the Mac, without the Mac key symbols, which come from Menlo. Termux takes one
# font file and derives bold and italic from it.
FONT_TMP="$(mktemp -d)"
curl -L https://github.com/ryanoasis/nerd-fonts/releases/latest/download/CascadiaCode.tar.xz | tar xJf - -C "$FONT_TMP"
uv run --with fonttools --quiet python ../Scripts/cascadia-font/patch_cascadia_font.py "$FONT_TMP/CaskaydiaCoveNerdFont-ExtraLight.ttf"
cp "$FONT_TMP/AlfFONT-ExtraLight.ttf" $HOME/.termux/font.ttf
rm -rf "$FONT_TMP"
termux-reload-settings

echo 'Done.'


echo 'Setting Android up to keep the phone reachable'

# Tailscale is the always-on VPN, which Android starts at every boot; Tailscale and Termux
# are exempt from battery optimisation, so Android lets them run while the phone sits idle;
# and the clock follows the network. Magisk gives Termux root, which these settings need.
# `settings` hands its input and output to Android's system server, which refuses Termux's
# terminal with "Failed transaction", so each command reads and writes files instead.
as_root() {
    su -c "$* < /dev/null > /data/local/tmp/install.out 2>&1; cat /data/local/tmp/install.out; rm -f /data/local/tmp/install.out"
}
if su -c true > /dev/null 2>&1; then
    as_root settings put secure always_on_vpn_app com.tailscale.ipn
    as_root dumpsys deviceidle whitelist +com.tailscale.ipn
    as_root dumpsys deviceidle whitelist +com.termux
    as_root settings put global auto_time 1
    echo 'Done.'
else
    echo 'No root: run the four adb commands in README.md from a computer with USB debugging.'
fi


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
