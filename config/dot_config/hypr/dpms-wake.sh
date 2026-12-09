#!/bin/sh
# Plain `hyprctl dispatch dpms on` only flips a software flag -- it does not
# retrain the DP link. Monitors behind a dock can drop their link while
# blanked (idle dpms-off, or real suspend) and then ignore the "on" signal,
# leaving Hyprland reporting them as on while they stay physically dark.
# Disabling and re-enabling each monitor forces a fresh link negotiation.
hyprctl dispatch dpms on

for m in $(hyprctl monitors -j | jq -r '.[].name'); do
    hyprctl keyword monitor "$m,disable"
    hyprctl keyword monitor "$m,preferred,auto,1"
done
