#!/bin/sh
# Plain `dpms on` only flips a software flag -- it does not retrain the DP
# link. Monitors behind a dock can drop their link while blanked (idle
# dpms-off, or real suspend) and then ignore the "on" signal, leaving Hyprland
# reporting them as on while they stay physically dark. Disabling and
# re-enabling each monitor forces a fresh link negotiation.
#
# Usage: dpms-wake.sh        wake + retrain (hypridle on-resume / after_sleep)
#        dpms-wake.sh off    blank all displays (hypridle timeout)

. "$(dirname "$0")/hypr-compat.sh"

if [ "${1:-}" = off ]; then
    hypr_dispatch 'hl.dsp.dpms({ action = "off" })' "dpms off"
    exit
fi

hypr_dispatch 'hl.dsp.dpms({ action = "on" })' "dpms on"

for m in $(hyprctl monitors -j | jq -r '.[].name'); do
    if hypr_is_lua; then
        # The internal panel has no dock link to retrain, and disabling the
        # only output of an undocked laptop is not worth the risk.
        case "$m" in eDP*) continue ;; esac
        # 0.57 has no `keyword monitor`. Add a runtime rule that disables the
        # output, then reload: the reload drops runtime rules and re-applies the
        # config's own (desc:-matched) rule, re-enabling it at its real
        # position and mode instead of the generic preferred/auto below.
        hyprctl eval "hl.monitor({ output = \"$m\", disabled = true })"
        hyprctl reload
    else
        hyprctl keyword monitor "$m,disable"
        hyprctl keyword monitor "$m,preferred,auto,1"
    fi
done
