#!/usr/bin/env bash
# Shows detailed stats as a notification when a Waybar stat is clicked.
# Usage: stats.sh cpu|memory|temp|battery
case "$1" in
  cpu)
    title="CPU"
    body="$(uptime | sed 's/.*load average: /load: /') on $(nproc) threads
$(ps -eo pcpu,comm --sort=-pcpu | sed -n '2,6p' | awk '{printf "%5s%%  %s\n", $1, $2}')"
    ;;
  memory)
    title="Memory"
    body="$(free -h | awk '/^Mem:/ {printf "used %s of %s (free %s)\n", $3, $2, $4}')
$(ps -eo pmem,comm --sort=-pmem | sed -n '2,6p' | awk '{printf "%5s%%  %s\n", $1, $2}')"
    ;;
  temp)
    title="Temperatures"
    body="$(sensors 2>/dev/null | grep -E '°C' | head -6 | sed 's/  */ /g')"
    ;;
  battery)
    title="Battery"
    bat="$(upower -e | grep -m1 -i bat)"
    body="$(upower -i "$bat" 2>/dev/null | grep -E 'state|percentage|time to|energy-rate' | sed 's/^ *//' | sed 's/:  */: /')"
    ;;
  *) exit 1 ;;
esac
notify-send -t 8000 -a "System stats" "$title" "${body:-no data}"
