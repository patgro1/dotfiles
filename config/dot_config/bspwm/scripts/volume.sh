#!/bin/sh
# Volume control + OSD via dunst (replaces Awesome's naughty OSD).
# The stack-tag makes repeated presses replace the popup in place.

sink="@DEFAULT_SINK@"
case "$1" in
    up)   pactl set-sink-mute "$sink" 0; pactl set-sink-volume "$sink" +5% ;;
    down) pactl set-sink-mute "$sink" 0; pactl set-sink-volume "$sink" -5% ;;
    mute) pactl set-sink-mute "$sink" toggle ;;
esac

muted=$(pactl get-sink-mute "$sink" 2>/dev/null | grep -o 'yes\|no')
if [ "$muted" = "yes" ]; then
    dunstify -h string:x-dunst-stack-tag:volume -u low "Volume" "Muted"
else
    vol=$(pactl get-sink-volume "$sink" 2>/dev/null | grep -oE '[0-9]+%' | head -1 | tr -d '%')
    dunstify -h int:value:"${vol:-0}" -h string:x-dunst-stack-tag:volume -u low "Volume" "${vol:-0}%"
fi
