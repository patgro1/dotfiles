-------------------------------------------------
-- Caffeine widget for Awesome Window Manager
-- Toggles the X screensaver + DPMS, which is what
-- drives xss-lock's idle auto-lock. Left click toggles.
-- When "on", the screen stays awake and won't auto-lock.
-- Manual locking (Ctrl+Alt+L) is unaffected.
-------------------------------------------------

local awful = require("awful")
local wibox = require("wibox")

local function worker(user_args)
    local args = user_args or {}
    local font = args.font
    local label = args.label or " Caffeine: "
    local gray = args.gray or "#94928F"
    local on_text = args.on_text or "on"
    local off_text = args.off_text or "off"

    local caffeine_widget = wibox.widget.textbox()
    caffeine_widget.font = font

    -- false = normal (auto-lock enabled) ; true = inhibited (stay awake)
    local inhibited = false

    local function render()
        caffeine_widget:set_markup(
            '<span font="' .. font .. '"><span foreground="' .. gray .. '">' .. label .. '</span>' ..
            (inhibited and on_text or off_text) .. ' </span>'
        )
    end

    local function apply()
        if inhibited then
            -- keep awake: kill the screensaver timer + DPMS blanking
            awful.spawn.with_shell("xset s off -dpms")
        else
            -- restore normal idle screensaver / blanking (xss-lock re-armed)
            awful.spawn.with_shell("xset s on +dpms")
        end
        render()
    end

    caffeine_widget:connect_signal("button::press", function(_, _, _, button)
        if button ~= 1 then return end
        inhibited = not inhibited
        apply()
    end)

    local tooltip = awful.tooltip {
        mode = "outside",
        preferred_positions = { "bottom" },
    }
    tooltip:add_to_object(caffeine_widget)
    caffeine_widget:connect_signal("mouse::enter", function()
        tooltip.text = inhibited
            and "Staying awake — auto-lock disabled. Click to re-enable."
            or "Auto-lock active. Click to keep the screen awake."
    end)

    -- Only render at startup; do not force xset until the user toggles,
    -- so the displayed state matches the system's default (auto-lock on).
    render()
    return caffeine_widget
end

return setmetatable({}, {
    __call = function(_, ...)
        return worker(...)
    end
})
