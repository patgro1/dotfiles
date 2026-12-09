#!/bin/bash

# Toggle power-profiles-daemon between "balanced" and "performance"

check_profile() {
    powerprofilesctl get
}

toggle_profile() {
    profile=$(check_profile)
    if [ "$profile" = "performance" ]; then
        powerprofilesctl set balanced
    else
        powerprofilesctl set performance
    fi

    # Force waybar update
    pkill -SIGRTMIN+10 waybar
}

case "$1" in
    "toggle")
        toggle_profile
        ;;
    *)
        profile=$(check_profile)
        if [ "$profile" = "performance" ]; then
            echo '{"text": " Perf", "tooltip": "Power profile: performance (click for balanced)", "class": "performance"}'
        else
            echo '{"text": " Bal", "tooltip": "Power profile: '"$profile"' (click for performance)", "class": "normal"}'
        fi
        ;;
esac
