#!/bin/sh
# Caffeine toggle — same behaviour as the Awesome caffeine widget.
# "on" disables the X screensaver + DPMS so xss-lock's idle auto-lock
# never fires (manual ctrl+alt+l still works). State in a flag file.

STATE="${XDG_RUNTIME_DIR:-/tmp}/caffeine.on"

if [ "$1" = "toggle" ]; then
    if [ -f "$STATE" ]; then
        # restore the same 5-min idle timeout set in bspwmrc (plain
        # "xset s on" would revert to the X default, not ours)
        xset s 300 300 +dpms
        rm -f "$STATE"
    else
        xset s off -dpms
        touch "$STATE"
    fi
fi

if [ -f "$STATE" ]; then
    echo "Caffeine: on"
else
    echo "Caffeine: off"
fi
