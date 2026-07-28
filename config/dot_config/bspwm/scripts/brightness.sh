#!/bin/sh
# Brightness control + OSD via dunst.

case "$1" in
    up)   brightnessctl set +5% >/dev/null ;;
    down) brightnessctl set 5%-  >/dev/null ;;
esac

pct=$(brightnessctl -m 2>/dev/null | cut -d, -f4 | tr -d '%')
dunstify -h int:value:"${pct:-0}" -h string:x-dunst-stack-tag:brightness -u low "Brightness" "${pct:-0}%"
