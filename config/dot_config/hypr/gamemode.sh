#!/usr/bin/env sh
# Toggle "game mode": kill animations/blur/shadows/gaps. Turning it off reloads the config.
# Hyprland >= 0.57 dropped `hyprctl keyword`; runtime overrides go through `hyprctl eval` (Lua).
if hyprctl -j getoption animations:enabled | grep -q '"bool": true'; then
    hyprctl eval '
        hl.config({
            animations = { enabled = false },
            decoration = {
                shadow = { enabled = false },
                blur = { enabled = false },
                fullscreen_opacity = 1,
                rounding = 0,
            },
            general = { gaps_in = 0, gaps_out = 0, border_size = 1 },
        })
        hl.animation({ leaf = "borderangle", enabled = false })
    '
    hyprctl notify 1 5000 "rgb(40a02b)" "Gamemode [ON]"
else
    hyprctl notify 1 5000 "rgb(d20f39)" "Gamemode [OFF]"
    hyprctl reload
fi
