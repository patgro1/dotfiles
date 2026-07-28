#!/bin/sh
# Power-profile widget/toggle — mirrors the Awesome powerprofile widget.
# No arg: print current profile for polybar. "toggle": balanced<->performance.

if [ "$1" = "toggle" ]; then
    cur=$(powerprofilesctl get 2>/dev/null)
    if [ "$cur" = "performance" ]; then
        powerprofilesctl set balanced
    else
        powerprofilesctl set performance
    fi
fi

prof=$(powerprofilesctl get 2>/dev/null)
echo "Cpu Mode: ${prof}"
