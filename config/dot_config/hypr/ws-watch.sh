#!/bin/sh
# Watch Hyprland's event socket and consolidate orphaned workspaces on unplug.
#
# Started from hyprland.conf via exec-once. Hyprland publishes events on
# .socket2.sock; we only care about monitors appearing/disappearing.
#
# The short sleep matters: at the instant `monitorremoved` fires, Hyprland has
# not yet finished reparenting the dead monitor's workspaces, so querying
# straight away would read a half-migrated state and move the wrong windows.
#
# monitoradded is handled too, but is normally a no-op -- gaining a monitor
# creates no orphans. It is there so that re-docking re-validates the layout.

set -eu

SOCK="${XDG_RUNTIME_DIR}/hypr/${HYPRLAND_INSTANCE_SIGNATURE}/.socket2.sock"
CONSOLIDATE="$(dirname "$0")/ws-consolidate.sh"

[ -S "$SOCK" ] || exit 0
command -v socat >/dev/null 2>&1 || exit 0

socat -U - "UNIX-CONNECT:$SOCK" 2>/dev/null | while IFS= read -r line; do
  case "$line" in
    monitorremoved*|monitoradded*)
      sleep 1
      "$CONSOLIDATE" || true
      ;;
  esac
done
