# sveglia HH:MM [volume]: keep the phone awake and start gazzettino at the next HH:MM.
sveglia() {
  local t now
  t=$(date -d "$1" +%s); now=$(date +%s)
  [ "$t" -le "$now" ] && t=$(date -d "tomorrow $1" +%s)
  echo "Gazzettino alle $(date -d @$t '+%a %d %b %H:%M'). Lascia Termux aperto."
  termux-wake-lock 2>/dev/null
  sleep $((t - now)) && gazzettino "${2:-40}"
}

# Official GR Regionale Rai FVG times (1 min early so the speaker starts on time):
# Mon–Fri: 07:20, 12:30, 15:00, 18:30
# Sat:     07:20, 12:30, 14:30, 18:30
# Sun:     08:30, 12:15, 18:30
_gazzettino_times() {
  case "$1" in
    6) echo '07:19 12:29 14:29 18:29' ;;
    7) echo '08:29 12:14 18:29' ;;
    *) echo '07:19 12:29 14:59 18:29' ;;
  esac
}

# radiosveglia [volume] [minuti]: play gazzettino on the official daily schedule,
# then stop the speaker after minuti (default 30) if it is still playing.
radiosveglia() {
  local vol="${1:-40}" min="${2:-30}" now t day day_str dow hhmm cand st
  termux-wake-lock 2>/dev/null
  while true; do
    now=$(date +%s)
    t=0
    for day in 0 1; do
      day_str=$(date -d "+$day days" +%Y-%m-%d)
      dow=$(date -d "$day_str" +%u)
      for hhmm in $(_gazzettino_times "$dow"); do
        cand=$(date -d "$day_str $hhmm" +%s)
        if [ "$cand" -gt "$now" ]; then
          if [ "$t" -eq 0 ] || [ "$cand" -lt "$t" ]; then t=$cand; fi
        fi
      done
    done
    _c_init
    echo "${_c_info}$(date '+%a %d %b %H:%M')${_c_off} -> prossimo gazzettino alle ${_c_info}$(date -d @$t '+%a %d %b %H:%M')${_c_off}, vol $vol, stop dopo ${min} min"
    sleep $((t - now))
    if gazzettino "$vol"; then
      sleep $((min * 60))
      st=$(_catt -d "$mini" status 2>/dev/null)
      [ -z "$st" ] && st=$(_catt -d "$mini_name" status 2>/dev/null)
      case $st in
        *State:*PLAYING*|*State:*BUFFERING*)
          basta
          echo "${_c_dim}$(date +%H:%M) stop automatico dopo ${min} min${_c_off}"
          ;;
        *)
          echo "${_c_dim}$(date +%H:%M) già ferma${_c_off}"
          ;;
      esac
    fi
  done
}
