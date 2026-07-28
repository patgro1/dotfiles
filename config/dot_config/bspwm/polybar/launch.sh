#!/bin/bash
# Launch one polybar per connected monitor. Because each bar sets
# monitor=${MONITOR}, the internal/bspwm module shows only THAT
# monitor's desktops — matching the per-monitor-independent layout.

killall -q polybar
while pgrep -u "$UID" -x polybar >/dev/null; do sleep 1; done

CFG="$XDG_CONFIG_HOME/bspwm/polybar/config.ini"

if type xrandr >/dev/null 2>&1; then
    for m in $(polybar --list-monitors | cut -d":" -f1); do
        MONITOR=$m polybar --reload top -c "$CFG" &
    done
else
    polybar --reload top -c "$CFG" &
fi
