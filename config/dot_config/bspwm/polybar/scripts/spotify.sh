#!/bin/sh
# Now-playing for polybar (interval-driven, one-shot).
# Prints "artist - title" (truncated) when Spotify is playing/paused,
# nothing otherwise so the module collapses.

player=spotify
status=$(playerctl -p "$player" status 2>/dev/null)
[ -z "$status" ] && exit 0

meta=$(playerctl -p "$player" metadata --format '{{artist}} - {{title}}' 2>/dev/null)
[ -z "$meta" ] && exit 0

# truncate to keep the bar tidy
printf '%s' "$meta" | cut -c1-40
