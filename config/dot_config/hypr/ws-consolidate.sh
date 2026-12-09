#!/bin/sh
# Rescue workspaces orphaned by unplugging a monitor.
#
# ws.sh gives every monitor its own block of 10 desktops (group 0 = 1..10,
# group 1 = 11..20, group 2 = 21..30). When a monitor goes away, Hyprland keeps
# those workspaces alive and reparents them onto a surviving monitor -- but
# mod+<N> only ever reaches the groups that still have a monitor. So after
# undocking, anything left on ws 11/12/21 is still running, still on screen in
# the workspace list, and completely unreachable by keyboard.
#
# This walks every numbered workspace whose group no longer has a monitor and
# moves its windows to the SAME INDEX in the highest group that does still
# exist. Undocking to the laptop alone therefore folds:
#     ws 11 -> ws 1     ws 12 -> ws 2     ws 21 -> ws 1
# and a partial undock (3 screens -> 2) folds group 2 down into group 1
# rather than dumping everything on the laptop.
#
# Empty workspaces disappear on their own once their last window leaves, so
# there is nothing to clean up afterwards.
#
# Safe to run at any time: with no orphans it makes no changes at all.

set -eu

command -v hyprctl >/dev/null 2>&1 || exit 0
command -v jq      >/dev/null 2>&1 || exit 0

monitors=$(hyprctl -j monitors 2>/dev/null | jq 'length' 2>/dev/null) || exit 0
case "$monitors" in ''|*[!0-9]*) exit 0 ;; esac
[ "$monitors" -ge 1 ] || exit 0

maxgroup=$(( monitors - 1 ))

. "$(dirname "$0")/hypr-compat.sh"
if hypr_is_lua; then lua=1; else lua=0; fi

# Snapshot clients once rather than re-querying per workspace.
clients=$(hyprctl -j clients 2>/dev/null) || exit 0

batch=""
for ws in $(hyprctl -j workspaces 2>/dev/null | jq -r '.[].id' 2>/dev/null); do
  # Skip special/scratchpad workspaces (negative ids) and anything non-numeric.
  case "$ws" in ''|*[!0-9]*) continue ;; esac
  [ "$ws" -ge 1 ] || continue

  group=$(( (ws - 1) / 10 ))
  index=$(( (ws - 1) % 10 + 1 ))

  # Still has a monitor behind it -> reachable, leave alone.
  [ "$group" -le "$maxgroup" ] && continue

  target=$(( maxgroup * 10 + index ))
  [ "$target" -eq "$ws" ] && continue

  for addr in $(printf '%s' "$clients" \
                | jq -r --argjson w "$ws" '.[] | select(.workspace.id == $w) | .address' 2>/dev/null); do
    [ -n "$addr" ] || continue
    if [ "$lua" = 1 ]; then
      batch="${batch}dispatch hl.dsp.window.move({ workspace = ${target}, follow = false, window = \"address:${addr}\" });"
    else
      batch="${batch}dispatch movetoworkspacesilent ${target},address:${addr};"
    fi
  done
done

[ -n "$batch" ] || exit 0
hyprctl --batch "$batch" >/dev/null
