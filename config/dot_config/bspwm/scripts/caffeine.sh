#!/bin/sh
# Caffeine toggle — same behaviour as the Awesome caffeine widget.
# "on" = stay awake: pause xautolock's idle auto-lock (see launch.sh)
# and stop DPMS blanking. Manual ctrl+alt+l still works either way.
# State in a flag file.

STATE="${XDG_RUNTIME_DIR:-/tmp}/caffeine.on"

if [ "$1" = "toggle" ]; then
    if [ -f "$STATE" ]; then
        # back to normal: resume idle-lock + screen power management
        command -v xautolock >/dev/null && xautolock -enable
        xset +dpms
        rm -f "$STATE"
    else
        # stay awake: pause idle-lock + prevent screen blanking
        command -v xautolock >/dev/null && xautolock -disable
        xset -dpms
        touch "$STATE"
    fi
fi

if [ -f "$STATE" ]; then
    echo "Caffeine: on"
else
    echo "Caffeine: off"
fi
