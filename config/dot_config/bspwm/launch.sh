#!/bin/bash
# Autostart daemons for bspwm. run() only starts a process if it isn't
# already running, so re-running bspwmrc (super+alt+r) won't duplicate.

function run() {
    pgrep -x "$(basename "$1")" >/dev/null || "$@" &
}

# Compositor (Awesome autostarted picom)
killall picom 2>/dev/null
picom -b --config "$XDG_CONFIG_HOME/bspwm/picom.conf" &

# Notification daemon — replaces Awesome's built-in naughty; the
# volume/brightness OSD popups (sxhkdrc) render through this.
run dunst

# Lock on suspend/sleep (logind) via xss-lock. Its idle trigger is
# neutralised by "xset s off" in bspwmrc — that path froze the lock.
pgrep -x xss-lock >/dev/null || xss-lock -- "$HOME/.local/scripts/lock.sh" &

# Idle auto-lock via xautolock: runs lock.sh directly like the manual
# Ctrl+Alt+L bind, so no screensaver-activation freeze. -time is MINUTES.
pgrep -x xautolock >/dev/null || xautolock -time 5 -detectsleep \
    -locker "$HOME/.local/scripts/lock.sh" &

# Clipboard manager — persists clipboard contents after the source app
# closes (so flameshot "copy to clipboard" and normal copy/paste work)
# and keeps a clipboard history. Runs a tray icon too.
run copyq

# Tray applets
run nm-applet
run blueman-applet
run flameshot
