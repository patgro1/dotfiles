#!/bin/sh
# Per-monitor workspaces for Hyprland -- 10 desktops on EVERY monitor.
#
# Hyprland's workspaces are global (workspace 3 lives on exactly one monitor),
# which is not how bspwm/awesome behave. This script restores the familiar
# model: each monitor gets its own independent set of 10 desktops, and
# mod+<N> always means "desktop N of the monitor I am looking at".
#
# Mapping: target = (screen position index * 10) + N
#   leftmost monitor  -> workspaces  1..10
#   middle monitor    -> workspaces 11..20
#   rightmost monitor -> workspaces 21..30
#
# The group is derived from the monitor's LEFT-TO-RIGHT POSITION, not from
# Hyprland's internal monitor id. That matters: Hyprland hands out a fresh,
# ever-increasing id each time a monitor is reconnected, so after a few
# dock/undock cycles an id-based scheme would start numbering workspaces 31+,
# 41+, ... and strand windows on desktops you can no longer reach with mod+N.
# Position-based grouping stays stable across dock cycles and reboots, and
# matches the physical layout (leftmost screen is always group 1).
#
# Usage:  ws.sh switch <1-10>     move viewport to that desktop
#         ws.sh move   <1-10>     send focused window there (and follow it)
#         ws.sh moveonly <1-10>   send focused window there (stay put)

set -eu

. "$(dirname "$0")/hypr-compat.sh"

action=${1:-}
index=${2:-}

case "$action" in
  switch|move|moveonly) ;;
  *) echo "usage: $0 {switch|move|moveonly} <1-10>" >&2; exit 2 ;;
esac

case "$index" in
  ''|*[!0-9]*) echo "index must be 1-10" >&2; exit 2 ;;
esac
[ "$index" -ge 1 ] && [ "$index" -le 10 ] || { echo "index must be 1-10" >&2; exit 2; }

# Index of the focused monitor among all monitors sorted left-to-right by x,
# plus its name. Falls back to group 0 if anything is unexpected, so a failure
# degrades to "normal single-monitor behaviour" rather than a random desktop.
info=$(hyprctl -j monitors 2>/dev/null \
       | jq -r 'sort_by(.x) | (to_entries | map(select(.value.focused)) | .[0])
                | "\(.key) \(.value.name)"' 2>/dev/null)

group=${info%% *}
monitor=${info#* }
case "$group" in ''|*[!0-9]*) group=0 ;; esac
[ -n "$monitor" ] && [ "$monitor" != "$info" ] || monitor=""

target=$(( group * 10 + index ))

# Reclaim the workspace if it is currently bound to a DIFFERENT monitor.
#
# Hyprland binds a workspace to whichever monitor it was created on, and on
# hotplug it auto-assigns each new monitor the lowest free id (so plugging in
# two screens can silently claim ws 3 and ws 4). Without this, mod+<N> would
# jump focus to whatever monitor happens to own that number instead of changing
# the desktop on the monitor you are actually looking at.
#
# Harmless when the workspace does not exist yet or is already here.
if [ -n "$monitor" ]; then
  current=$(hyprctl -j workspaces 2>/dev/null \
            | jq -r --argjson t "$target" '.[] | select(.id == $t) | .monitor' 2>/dev/null)
  if [ -n "$current" ] && [ "$current" != "$monitor" ]; then
    hypr_dispatch "hl.dsp.workspace.move({ workspace = $target, monitor = \"$monitor\" })" \
                  "moveworkspacetomonitor $target $monitor" >/dev/null 2>&1 || true
  fi
fi

case "$action" in
  switch)   hypr_dispatch "hl.dsp.focus({ workspace = $target })" "workspace $target" ;;
  move)     hypr_dispatch "hl.dsp.window.move({ workspace = $target })" "movetoworkspace $target" ;;
  moveonly) hypr_dispatch "hl.dsp.window.move({ workspace = $target, follow = false })" \
                          "movetoworkspacesilent $target" ;;
esac
