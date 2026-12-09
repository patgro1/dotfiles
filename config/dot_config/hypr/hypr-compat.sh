# shellcheck shell=sh
# Sourced by the hypr helper scripts so they work on both config backends.
#
# Hyprland 0.57 replaced hyprlang with a Lua config, which changed hyprctl:
#   - `hyprctl keyword ...` is gone ("unknown request");
#   - `hyprctl dispatch X` is now run as `return hl.dispatch(X)`, so the old
#     `dispatch workspace 3` is a Lua syntax error and the dispatcher must be
#     written as Lua: `dispatch 'hl.dsp.focus({ workspace = 3 })'`.
# hyprland.conf is still the config on 0.56 machines, so pick the syntax at
# run time. `hyprctl eval` only answers "ok" under the Lua config manager.

hypr_is_lua() {
  if [ -z "${HYPR_LUA:-}" ]; then
    if [ "$(hyprctl eval 'local _ = 0' 2>/dev/null)" = ok ]; then
      HYPR_LUA=1
    else
      HYPR_LUA=0
    fi
  fi
  [ "$HYPR_LUA" = 1 ]
}

# hypr_dispatch <lua dispatcher> <legacy dispatcher + args>
hypr_dispatch() {
  if hypr_is_lua; then
    hyprctl dispatch "$1"
  else
    # shellcheck disable=SC2086 # legacy form is "<dispatcher> <args>"
    hyprctl dispatch $2
  fi
}
