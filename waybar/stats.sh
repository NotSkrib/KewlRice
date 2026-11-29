#!/usr/bin/env bash
# Opens Stacer (system monitor window) when a Waybar stat is clicked.
# Usage: stats.sh cpu|memory|temp|battery
pgrep -x stacer >/dev/null && { hyprctl dispatch 'hl.dsp.focus({ window = "class:^stacer$" })' >/dev/null 2>&1; exit 0; }
setsid stacer >/dev/null 2>&1 < /dev/null &
