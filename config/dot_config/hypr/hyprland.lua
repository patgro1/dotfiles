-- Hyprland Lua config (Hyprland >= 0.57; 0.57 reads only this file).
-- https://wiki.hypr.land/configuring/
--
-- hyprland.conf next to this file is kept as the fallback for machines still
-- on 0.56 (hyprlang). Keep the two in step when changing behaviour.
--
-- Shared between the laptop (eDP-1 panel + work/home docks) and the home
-- desktop (DP-1 / DP-2). The machine-specific parts are gated on IS_LAPTOP.
--
-- Check this file without touching the running session:
--     Hyprland --verify-config -c ~/.config/hypr/hyprland.lua

-- The laptop is the only machine with an internal (eDP) panel connector.
local function has_internal_panel()
    local p = io.popen("ls /sys/class/drm 2>/dev/null")
    if not p then return false end
    local out = p:read("a") or ""
    p:close()
    return out:find("eDP") ~= nil
end

local IS_LAPTOP = has_internal_panel()

------------------
---- MONITORS ----
------------------

-- See https://wiki.hypr.land/configuring/core/monitors/
--
-- Docked monitors are matched by "desc:" (EDID vendor+model+serial), not port
-- name: port names (DP-1, DP-8...) are handed out per GPU/dock in enumeration
-- order and collide between docks and machines. Read the exact string with
-- `hyprctl monitors | grep description` while connected. Matching is
-- PREFIX-ONLY: always start at the vendor; the trailing serial may be dropped.
-- Never copy a description from another compositor (sway named the Gigabyte
-- "Unknown Gigabyte M32U ...", which never matches here).
--
-- Rules for absent monitors never fire, so the work and home blocks coexist.
-- Anything unmatched falls through to the catch-all at the bottom.

-- --- Work dock: laptop | Acer (middle) | Acer (rightmost) -----------------
-- Both Acers are the SAME MODEL (MGB270U P2), so only the serial tells them
-- apart. Positions confirmed by eye 2026-08-24 (Hyprland's auto order had them
-- backwards). The middle unit tops out at 59.95 Hz at 1440p; both are left on
-- `preferred`, because forcing an unsupported mode hard-froze the machine once.
-- The rightmost one advertises 2560x1440@144 if you want to try it.
-- Harmless on the desktop: these monitors are never connected there.
--
-- Layout (logical px):
--   laptop     x =    0 .. 2880   y =    0 .. 1800
--   Acer mid   x = 2880 .. 5440   y =    0 .. 1440
--   Acer right x = 5440 .. 6880   y = -760 .. 1800   (PORTRAIT, 1440 x 2560)
-- Started from an estimate: the middle Acer's bottom edge sits ~20% of the
-- portrait height (0.2 * 2560 = 512) above the portrait's bottom, giving
-- portrait top = 1440 - (2560 - 512) = -608. Tuned by feel to -760 so the
-- cursor crosses from the middle Acer at the same physical height (the cursor
-- lands at y - portraitY from the portrait's top; -608 landed too high).
-- eDP-1 and the middle Acer stay at y = 0 (eDP's rule is shared with home).

-- MIDDLE screen (immediately right of the laptop)
hl.monitor({ output = "desc:Acer Technologies MGB270U P2 16210309F4B00", mode = "preferred", position = "2880x0", scale = 1 })
-- Same desk position, different Acer unit seen 2026-12-01.
hl.monitor({ output = "desc:Acer Technologies MGB270U P2 1625008B04B00", mode = "preferred", position = "2880x0", scale = 1 })
-- RIGHTMOST screen, PORTRAIT (rotated on the desk 2026-12-10).
-- transform 3 = 270 degrees (the home Samsung uses 1; this one is turned the other way).
hl.monitor({ output = "desc:Acer Technologies MGB270U P2 1621030A04B00", mode = "preferred", position = "5440x-760", scale = 1, transform = 3 })

if IS_LAPTOP then
    -- Laptop's own panel: far LEFT when docked, the only screen when not.
    hl.monitor({ output = "eDP-1", mode = "preferred", position = "0x0", scale = 1 }) -- 2880x1800@120

    -- --- Home dock (Dell WD22TB4): laptop | Samsung (PORTRAIT) | Gigabyte ---
    -- The same two monitors are driven by the desktop (DP-1/DP-2 below) with a
    -- different layout, which is why these rules are laptop-only.
    --
    --   eDP-1     x =    0 ..  2880    y =    0 .. 1800
    --   Samsung   x = 2880 ..  5040    y =    0 .. 3840   (rotated, 2160 x 3840)
    --   Gigabyte  x = 5040 .. 8880    y = 1680 .. 3840   (3840 x 2160)
    --
    -- y = 1680 bottom-aligns the 3840x2160 mode below with the Samsung
    -- (3840 - 2160). If the mode is changed to 2560x1440@60, use y = 2400
    -- (3840 - 1440).
    --
    -- The Gigabyte hangs off the dock's HDMI port: the dock converts DP->HDMI
    -- internally (Linux still names it DP-*), and that converter caps out around
    -- HDMI 1.4 pixel clocks. 4K60 was black there on 2026-08-24 while 1440p60
    -- came up instantly; 3840x2160@30 also fits. If it goes dark again, set
    -- mode = "2560x1440@60". Changing its height means y = 3840 - <height>.
    hl.monitor({ output = "desc:GIGA-BYTE TECHNOLOGY CO. LTD. Gigabyte M32U", mode = "3840x2160@60", position = "5040x1680", scale = 1, transform = 0 })

    -- Samsung LS27A70, PORTRAIT, on a real DP leg (full 4K60 is fine).
    -- transform 1 = 90 degrees.
    hl.monitor({ output = "desc:Samsung Electric Company LS27A70", mode = "3840x2160@60", position = "2880x0", scale = 1, transform = 1 })
else
    -- Home desktop: Samsung portrait on the left (DP-2), Gigabyte on DP-1.
    hl.monitor({ output = "DP-1", mode = "3840x2160@144", position = "2160x1000", scale = 1, transform = 0 })
    hl.monitor({ output = "DP-2", mode = "3840x2160@60",  position = "0x0",       scale = 1, transform = 1 })
end

-- Catch-all: an unmatched monitor (unknown dock, hotel TV) gets its preferred
-- mode instead of being forced into one it may not support.
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1 })

-----------------------------------------
---- DEFAULT WORKSPACE PER MONITOR -------
-----------------------------------------

-- ws.sh gives every monitor its own 10 desktops by left-to-right position:
--     leftmost -> 1..10     middle -> 11..20     rightmost -> 21..30
-- Without these rules Hyprland hands each new monitor the lowest free id
-- (ws 3, ws 4...), which belongs to no group and that mod+<N> cannot return to.
-- Rules for absent monitors never fire.
--
-- LIMITATION: Hyprland keeps ONE rule per workspace id -- a later rule for the
-- same id replaces the earlier one (0.56 behaved the same; `hyprctl
-- workspacerules` showed only the last ws 11/21 rules). So ws 11/21 can only
-- be pinned for one dock: the home-dock rules come last and win on the laptop;
-- at the work dock the Acers fall back to Hyprland's own pick. mod+<N> still
-- works there (ws.sh reclaims the workspace onto the monitor you are on).

local function default_ws(ws, monitor)
    hl.workspace_rule({ workspace = tostring(ws), monitor = monitor, default = true })
end

-- Work dock
default_ws(11, "desc:Acer Technologies MGB270U P2 16210309F4B00")
default_ws(11, "desc:Acer Technologies MGB270U P2 1625008B04B00")
default_ws(21, "desc:Acer Technologies MGB270U P2 1621030A04B00")

if IS_LAPTOP then
    default_ws(1,  "eDP-1")
    default_ws(11, "desc:Samsung Electric Company LS27A70")
    default_ws(21, "desc:GIGA-BYTE TECHNOLOGY CO. LTD. Gigabyte M32U")
else
    default_ws(1,  "DP-2") -- Samsung, leftmost
    default_ws(11, "DP-1") -- Gigabyte
end

---------------------
---- MY PROGRAMS ----
---------------------

-- Bare `wezterm` does NOT start a new process: it hands the request to an
-- existing GUI instance keyed on $WAYLAND_DISPLAY, and a new session finds the
-- PREVIOUS (dead) session's socket, so the window silently never appears.
local terminal    = "wezterm start --always-new-process"
local fileManager = "dolphin"
local menu        = "wofi"

-------------------
---- AUTOSTART ----
-------------------

hl.on("hyprland.start", function()
    hl.exec_cmd("dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP")
    hl.exec_cmd("hyprpaper")
    -- Notification daemon (native Wayland, layer-shell). Without one, Chrome
    -- draws its own notification toplevels, which Hyprland then tiles.
    hl.exec_cmd("mako")
    hl.exec_cmd("waybar")
    -- Rescues workspaces orphaned by unplugging a monitor (see ws-consolidate.sh).
    hl.exec_cmd("~/.config/hypr/ws-watch.sh")
    hl.exec_cmd("blueman-applet")

    if IS_LAPTOP then
        -- dim -> lock (hyprlock) -> blank; also locks before suspend (lid close).
        hl.exec_cmd("hypridle")
    else
        hl.exec_cmd("openrgb -p white")
        hl.exec_cmd("steam")
    end
end)

-------------------------------
---- ENVIRONMENT VARIABLES ----
-------------------------------

hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_SIZE", "24")

-----------------------
---- LOOK AND FEEL ----
-----------------------

hl.config({
    general = {
        gaps_in  = 5,
        gaps_out = 20,

        border_size = 2,

        col = {
            active_border   = { colors = { "rgba(33ccffee)", "rgba(00ff99ee)" }, angle = 45 },
            inactive_border = "rgba(595959aa)",
        },

        resize_on_border = true,
        allow_tearing    = false,
        layout           = "dwindle",
    },

    decoration = {
        rounding       = 10,
        rounding_power = 2,

        active_opacity   = 1.0,
        inactive_opacity = 1.0,

        shadow = {
            enabled      = true,
            range        = 4,
            render_power = 3,
            color        = "rgba(1a1a1aee)",
        },

        blur = {
            enabled  = true,
            size     = 3,
            passes   = 1,
            vibrancy = 0.1696,
        },
    },

    animations = {
        enabled = true,
    },

    dwindle = {
        preserve_split = true,
    },

    master = {
        new_status = "master",
    },

    misc = {
        force_default_wallpaper  = 0, -- no anime mascot fallback if hyprpaper fails
        disable_hyprland_logo    = true,
        disable_splash_rendering = true,
    },

    input = {
        kb_layout  = "us",
        kb_variant = "",
        kb_model   = "",
        kb_options = "",
        kb_rules   = "",

        follow_mouse = 1,
        sensitivity  = 0, -- -1.0 - 1.0, 0 means no modification.

        touchpad = {
            natural_scroll = false,
        },
    },
})

hl.curve("easeOutQuint",   { type = "bezier", points = { { 0.23, 1 },    { 0.32, 1 } } })
hl.curve("easeInOutCubic", { type = "bezier", points = { { 0.65, 0.05 }, { 0.36, 1 } } })
hl.curve("linear",         { type = "bezier", points = { { 0, 0 },       { 1, 1 } } })
hl.curve("almostLinear",   { type = "bezier", points = { { 0.5, 0.5 },   { 0.75, 1 } } })
hl.curve("quick",          { type = "bezier", points = { { 0.15, 0 },    { 0.1, 1 } } })

hl.animation({ leaf = "global",        enabled = true, speed = 10,   bezier = "default" })
hl.animation({ leaf = "border",        enabled = true, speed = 5.39, bezier = "easeOutQuint" })
hl.animation({ leaf = "windows",       enabled = true, speed = 4.79, bezier = "easeOutQuint" })
hl.animation({ leaf = "windowsIn",     enabled = true, speed = 4.1,  bezier = "easeOutQuint", style = "popin 87%" })
hl.animation({ leaf = "windowsOut",    enabled = true, speed = 1.49, bezier = "linear",       style = "popin 87%" })
hl.animation({ leaf = "fadeIn",        enabled = true, speed = 1.73, bezier = "almostLinear" })
hl.animation({ leaf = "fadeOut",       enabled = true, speed = 1.46, bezier = "almostLinear" })
hl.animation({ leaf = "fade",          enabled = true, speed = 3.03, bezier = "quick" })
hl.animation({ leaf = "layers",        enabled = true, speed = 3.81, bezier = "easeOutQuint" })
hl.animation({ leaf = "layersIn",      enabled = true, speed = 4,    bezier = "easeOutQuint", style = "fade" })
hl.animation({ leaf = "layersOut",     enabled = true, speed = 1.5,  bezier = "linear",       style = "fade" })
hl.animation({ leaf = "fadeLayersIn",  enabled = true, speed = 1.79, bezier = "almostLinear" })
hl.animation({ leaf = "fadeLayersOut", enabled = true, speed = 1.39, bezier = "almostLinear" })
hl.animation({ leaf = "workspaces",    enabled = true, speed = 1.94, bezier = "almostLinear", style = "fade" })
hl.animation({ leaf = "workspacesIn",  enabled = true, speed = 1.21, bezier = "almostLinear", style = "fade" })
hl.animation({ leaf = "workspacesOut", enabled = true, speed = 1.94, bezier = "almostLinear", style = "fade" })

hl.device({
    name        = "epic-mouse-v1",
    sensitivity = -0.5,
})

--------------------------------
---- WINDOWS AND WORKSPACES ----
--------------------------------

-- Smart gaps: no gaps/border/rounding with a single window
hl.workspace_rule({ workspace = "w[tv1]", gaps_out = 0, gaps_in = 0, no_border = true, no_rounding = true })
hl.workspace_rule({ workspace = "f[1]",   gaps_out = 0, gaps_in = 0, no_border = true, no_rounding = true })

-- Never dim fullscreen windows / YouTube
hl.window_rule({
    name    = "opaque-fullscreen",
    match   = { fullscreen = true },
    opacity = "1.0 override",
})
hl.window_rule({
    name    = "opaque-youtube",
    match   = { title = ".*YouTube.*" },
    opacity = "1.0 override 1.0 override",
})

-- Steam games: monitor 0, workspace 0, fullscreen, inhibit idle
hl.window_rule({
    name         = "steam-games",
    match        = { class = "steam_app_\\d+" },
    monitor      = "0",
    workspace    = "0",
    fullscreen   = true,
    idle_inhibit = "always",
})

-- Ignore maximize requests from apps.
hl.window_rule({
    name           = "suppress-maximize-events",
    match          = { class = ".*" },
    suppress_event = "maximize",
})

---------------------
---- KEYBINDINGS ----
---------------------

local mainMod = "SUPER"

hl.bind(mainMod .. " + SHIFT + Q",  hl.dsp.window.close())
hl.bind(mainMod .. " + Return",     hl.dsp.exec_cmd(terminal))
hl.bind(mainMod .. " + SHIFT + E",  hl.dsp.exit())
hl.bind(mainMod .. " + S",          hl.dsp.window.float({ action = "toggle" }))
hl.bind(mainMod .. " + F",          hl.dsp.window.fullscreen({ mode = "fullscreen", action = "toggle" }))
hl.bind(mainMod .. " + D",          hl.dsp.exec_cmd(menu))
hl.bind(mainMod .. " + SHIFT + P",  hl.dsp.exec_cmd("wlogout"))
hl.bind("SUPER + F1",               hl.dsp.exec_cmd("~/.config/hypr/gamemode.sh"))
hl.bind(mainMod .. " + ALT + L",    hl.dsp.exec_cmd("hyprlock"))
hl.bind(mainMod .. " + grave",         hl.dsp.workspace.toggle_special("magic"))
hl.bind(mainMod .. " + SHIFT + grave", hl.dsp.window.move({ workspace = "special:magic" }))
hl.bind(mainMod .. " + G",          hl.dsp.group.toggle())
hl.bind(mainMod .. " + Tab",        hl.dsp.group.next())
if not IS_LAPTOP then
    hl.bind(mainMod .. " + E",      hl.dsp.exec_cmd(fileManager))
end

-- Notifications (mako). Same keys as the dunstctl binds in sxhkdrc (bspwm).
hl.bind(mainMod .. " + N",          hl.dsp.exec_cmd("makoctl dismiss"))
hl.bind(mainMod .. " + SHIFT + N",  hl.dsp.exec_cmd("makoctl dismiss --all"))
hl.bind(mainMod .. " + CTRL + N",   hl.dsp.exec_cmd("makoctl restore"))
hl.bind(mainMod .. " + ALT + N",    hl.dsp.exec_cmd("makoctl mode -t do-not-disturb"))

-- Focus (vim keys)
hl.bind(mainMod .. " + H", hl.dsp.focus({ direction = "left" }))
hl.bind(mainMod .. " + L", hl.dsp.focus({ direction = "right" }))
hl.bind(mainMod .. " + K", hl.dsp.focus({ direction = "up" }))
hl.bind(mainMod .. " + J", hl.dsp.focus({ direction = "down" }))

-- Move windows
hl.bind(mainMod .. " + SHIFT + H", hl.dsp.window.move({ direction = "left" }))
hl.bind(mainMod .. " + SHIFT + L", hl.dsp.window.move({ direction = "right" }))
hl.bind(mainMod .. " + SHIFT + K", hl.dsp.window.move({ direction = "up" }))
hl.bind(mainMod .. " + SHIFT + J", hl.dsp.window.move({ direction = "down" }))

-- Per-monitor workspaces: mod+<N> = desktop N of the monitor you are ON,
-- mod+shift+<N> = send the focused window there. ws.sh maps N to
-- (monitor's left-to-right index * 10 + N) at press time, so it follows
-- dock/undock with no per-machine config. Key 0 = desktop 10.
for i = 1, 10 do
    local key = i % 10
    hl.bind(mainMod .. " + " .. key,         hl.dsp.exec_cmd("~/.config/hypr/ws.sh switch " .. i))
    hl.bind(mainMod .. " + SHIFT + " .. key, hl.dsp.exec_cmd("~/.config/hypr/ws.sh move " .. i))
end

-- Move the current workspace to the monitor on the left / right
hl.bind(mainMod .. " + SHIFT + comma",  hl.dsp.workspace.move({ monitor = "l" }))
hl.bind(mainMod .. " + SHIFT + period", hl.dsp.workspace.move({ monitor = "r" }))

-- Scroll through existing workspaces
hl.bind(mainMod .. " + mouse_down", hl.dsp.focus({ workspace = "e+1" }))
hl.bind(mainMod .. " + mouse_up",   hl.dsp.focus({ workspace = "e-1" }))

-- Move/resize with mouse
hl.bind(mainMod .. " + mouse:272", hl.dsp.window.drag(),   { mouse = true })
hl.bind(mainMod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })

-- Volume / brightness
hl.bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd("wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+"), { locked = true, repeating = true })
hl.bind("XF86AudioLowerVolume", hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"),      { locked = true, repeating = true })
hl.bind("XF86AudioMute",        hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"),     { locked = true, repeating = true })
hl.bind("XF86AudioMicMute",     hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle"),   { locked = true, repeating = true })
hl.bind("XF86MonBrightnessUp",  hl.dsp.exec_cmd("brightnessctl -e4 -n2 set 5%+"),                  { locked = true, repeating = true })
hl.bind("XF86MonBrightnessDown", hl.dsp.exec_cmd("brightnessctl -e4 -n2 set 5%-"),                 { locked = true, repeating = true })

-- Media keys (requires playerctl)
hl.bind("XF86AudioNext",  hl.dsp.exec_cmd("playerctl next"),       { locked = true })
hl.bind("XF86AudioPause", hl.dsp.exec_cmd("playerctl play-pause"), { locked = true })
hl.bind("XF86AudioPlay",  hl.dsp.exec_cmd("playerctl play-pause"), { locked = true })
hl.bind("XF86AudioPrev",  hl.dsp.exec_cmd("playerctl previous"),   { locked = true })
