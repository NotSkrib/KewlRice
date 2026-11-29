#!/usr/bin/env bash
# Opens the Kewl system monitor when a Waybar stat is clicked (or focuses it if already open).
# Usage: stats.sh cpu|memory|temp|battery
if pgrep -f "^python3 .*kewl-sysmon.py$" >/dev/null; then
  hyprctl dispatch 'hl.dsp.focus({ window = "class:^kewl-sysmon$" })' >/dev/null 2>&1
  exit 0
fi
setsid python3 "$HOME/.config/hypr/system-monitor/kewl-sysmon.py" >/dev/null 2>&1 < /dev/null &
