# AwesomeWM → bspwm migration

Rebuilt to mirror your Awesome setup (steamburn colours, wezterm, rofi,
your `lock.sh`, per-monitor tags) on bspwm + sxhkd + Polybar. All X11,
so **screen sharing works**.

## How to try it (nothing is committed to your daily setup yet)

**0. Register the login session (one-time, needs sudo — I couldn't do this).**
The bspwm package doesn't ship a GDM session file, and GDM only reads
`/usr/share/xsessions/`. Run:

```fish
sudo cp ~/.config/bspwm/bspwm.desktop /usr/share/xsessions/bspwm.desktop
```

(I also placed a copy in `~/.local/share/xsessions/`, but GDM usually
ignores that dir — the sudo copy above is the reliable one.)

1. Log out of your current Awesome session.
2. At the **GDM login screen**, click the gear/cog and pick **bspwm**.
3. Log in. sxhkd + Polybar + picom + dunst start automatically.

To go back: log out, pick **Awesome** at the gear menu. Your Awesome
config is untouched. (This work lives on git branch `bspwm-migration`.)

## The headline feature: 10 independent desktops per monitor

Each monitor gets its own desktops `1..9,0`. `super+<N>` uses bspwm's
`^N` selector = "the Nth desktop of the monitor I'm looking at", so
switching on one monitor never disturbs the other — exactly like
Awesome's per-screen tags.

## Keybindings (ported from your Awesome config)

| Key | Action |
|-----|--------|
| `super+Return` | wezterm |
| `super+d` / `super+p` | rofi launcher / power menu |
| `super+b` / `super+w` | rofi bluetooth / wifi |
| `ctrl+alt+l` | lock (your `lock.sh`) |
| `super+1..9,0` | focus desktop N **on current monitor** |
| `super+shift+1..9,0` | send window to desktop N (this monitor) |
| `super+ctrl+1..9,0` | send + follow to desktop N |
| `super+bracketleft/right` | prev/next desktop on this monitor |
| `super+h/j/k/l` | focus window by direction |
| `super+shift+h/j/k/l` | move/swap window by direction |
| `super+ctrl+h/j/k/l` | focus monitor by direction |
| `super+o` | send window to next monitor |
| `super+Tab` / `super+grave` | last window / last desktop |
| `super+f` | fullscreen |
| `super+ctrl+space` | toggle floating |
| `super+space` | cycle tiled/monocle layout |
| `super+ctrl+Return` | send to biggest (master) slot |
| `super+ctrl+shift+h/j/k/l` | resize focused window |
| `super+alt+h/j/k/l` | preselect split (bspwm extra) |
| `super+shift+q` | close window |
| `super+shift+x` | xkill |
| `super+ctrl+r` / `super+shift+e` | restart / quit bspwm |
| `XF86Audio*` / `XF86MonBrightness*` | volume / brightness (+ dunst OSD) |
| `Print` / `shift+Print` / `XF86Launch2` | flameshot clip / clip+file / gui |

Full source: `~/.config/sxhkd/sxhkdrc` (reload with `super+shift+r`).

## Polybar

`~/.config/bspwm/polybar/config.ini`. Right side mirrors your Awesome
wibar: spotify · cpu · mem · volume · **power-profile** · **caffeine** ·
battery · clock · tray. The powerprofile and caffeine widgets are
click-to-toggle, same as the Awesome versions.

## Things you may want to tweak

- **Wallpaper**: `bspwmrc` uses `~/.config/images/wallhaven-3lyrvy_3840x2160.png`.
  Change the `feh --bg-fill` line to taste.
- **Gaps/border**: `bspwmrc` sets `window_gap 0`, `border_width 2` to match
  Awesome's tight look. Bump `window_gap` for breathing room.
- **Compositor**: picom is on (as in Awesome). To rule it out as a lag
  source, comment the picom lines in `launch.sh` and `super+ctrl+r`.

## Known caveats

- I could not live-test a running session from here (that needs an actual
  bspwm login). Configs are syntax-validated; the real smoke test is you
  logging in.
- `super+u` (Awesome "jump to urgent") has no clean bspwm one-liner; left
  out. Urgent desktops still highlight red in Polybar.
- Notifications now come from **dunst** (Awesome had naughty built in).
