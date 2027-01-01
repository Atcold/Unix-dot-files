# Rai FVG regional radio on a Google Home / Cast speaker.
# Configure MINI_IP and MINI_NAME in ~/.config/radiosveglia/config or environment.
[ -f "${XDG_CONFIG_HOME:-$HOME/.config}/radiosveglia/config" ] && . "${XDG_CONFIG_HOME:-$HOME/.config}/radiosveglia/config"
mini="${RADIOSVEGLIA_MINI_IP:-192.0.2.10}"
mini_name="${RADIOSVEGLIA_MINI_NAME:-Bedroom Speaker}"
gazzettino_relinker='https://mediapolis.rai.it/relinker/relinkerServlet.htm?cont=1330078&output=7'
gazzettino_fallback="${RADIOSVEGLIA_FALLBACK_URL:-}"

# Resolve the live HLS URL from Rai's relinker so CDN or token changes do not break playback.
_gazzettino_url() {
  local url
  url=$(curl -sS -o /dev/null -w '%{redirect_url}' --max-time 10 -A 'rainet/1.0' "$gazzettino_relinker" 2>/dev/null)
  if [ -n "$url" ]; then
    printf '%s\n' "$url"
  elif [ -n "$gazzettino_fallback" ]; then
    printf '%s\n' "$gazzettino_fallback"
  else
    return 1
  fi
}

# Colours for interactive screens only; pipes and logs stay plain.
_c_init() {
  if [ -t 1 ]; then
    _c_ok=$'\033[32m'; _c_warn=$'\033[33m'; _c_err=$'\033[31m'
    _c_info=$'\033[36m'; _c_dim=$'\033[2m'; _c_off=$'\033[0m'
  else
    _c_ok=''; _c_warn=''; _c_err=''; _c_info=''; _c_dim=''; _c_off=''
  fi
}

# Run catt with a timeout so a hung connection cannot stall a retry for minutes.
_catt() {
  if command -v timeout >/dev/null 2>&1; then
    timeout "${CATT_TIMEOUT:-20}" catt "$@"
  else
    catt "$@"
  fi
}

# gazzettino [volume]: cast, then check the speaker is really playing; retry up to 3 times.
# Tries 1 and 2 use the IP (mDNS drops with screen off); try 3 falls back to the name.
gazzettino() {
  local i dev url
  _c_init
  url=$(_gazzettino_url) || { echo "${_c_err}$(date +%H:%M) impossibile risolvere l'URL della radio${_c_off}"; return 1; }
  echo "$(date +%H:%M:%S) url: $url" >> ~/gazzettino.log
  # Wake the Wi-Fi first: after a long idle the first packets to the speaker get lost.
  ping -c 5 -i 1 "$mini" >/dev/null 2>&1
  _catt -d "$mini" status >/dev/null 2>&1
  for i in 1 2 3; do
    dev=$mini; [ "$i" -eq 3 ] && dev=$mini_name
    # Volume first, so the news never starts at the last volume used.
    _catt -d "$dev" volume "${1:-40}" >/dev/null 2>&1
    _catt -d "$dev" cast "$url" >/dev/null
    # The speaker may buffer for a while before it plays: look for up to 30 s.
    local ok=0 t st
    for t in 1 2 3 4 5 6; do
      sleep 5
      st=$(_catt -d "$dev" status 2>&1 | grep -m1 -E 'State:|Error' | tr -d '\r')
      echo "$(date +%H:%M:%S)   $dev: $st" >> ~/gazzettino.log
      case $st in *PLAYING*) ok=1; break ;; esac
    done
    if [ "$ok" = 1 ]; then
      echo "${_c_ok}$(date +%H:%M) Rai FVG in riproduzione, volume ${1:-40} (tentativo $i)${_c_off}"
      return 0
    fi
    echo "${_c_warn}$(date +%H:%M) tentativo $i ($dev): non suona, riprovo${_c_off}"
    _catt -d "$dev" stop >/dev/null 2>&1
    sleep 5
  done
  echo "${_c_err}$(date +%H:%M) riproduzione non partita${_c_off}"
  return 1
}
volume() { _c_init; _catt -d "$mini" volume "$1" 2>/dev/null || _catt -d "$mini_name" volume "$1"; echo "${_c_info}Volume $1${_c_off}"; }
basta() { _c_init; _catt -d "$mini" stop 2>/dev/null || _catt -d "$mini_name" stop; echo "${_c_dim}Riproduzione fermata${_c_off}"; }
