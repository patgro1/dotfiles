#!/bin/bash

# Name of the VPN connection that is currently active (empty if none).
active_vpn() {
    nmcli -t -g NAME,TYPE connection show --active |
        awk -F: '$2 == "vpn" || $2 == "wireguard" { print $1; exit }'
}

# Profile to bring up on click; falls back to the most recently used VPN.
PREFERRED_VPN="${PREFERRED_VPN:-kynze-office}"

# Target profile when nothing is up.
last_vpn() {
    if nmcli -t -g NAME connection show | grep -qxF "$PREFERRED_VPN"; then
        echo "$PREFERRED_VPN"
        return
    fi
    nmcli -t -g NAME,TYPE,TIMESTAMP connection show |
        awk -F: '$2 == "vpn" || $2 == "wireguard" { print $3":"$1 }' |
        sort -t: -k1,1nr |
        head -n1 |
        cut -d: -f2-
}

# Toggle VPN connection
toggle_vpn() {
    vpn=$(active_vpn)
    if [ -n "$vpn" ]; then
        nmcli connection down "$vpn"
    else
        vpn=$(last_vpn)
        [ -n "$vpn" ] && nmcli connection up "$vpn"
    fi

    # Force waybar update
    pkill -SIGRTMIN+8 waybar
}

# Handle command line arguments
case "$1" in
    "toggle")
        toggle_vpn
        ;;
    *)
        vpn=$(active_vpn)
        if [ -n "$vpn" ]; then
            printf '{"text": "\U000F0498", "tooltip": "VPN Connected: %s", "class": "connected"}\n' "$vpn"
        else
            vpn=$(last_vpn)
            printf '{"text": "\U000F099E", "tooltip": "VPN Disconnected%s", "class": "disconnected"}\n' "${vpn:+ (click to connect: $vpn)}"
        fi
        ;;
esac
