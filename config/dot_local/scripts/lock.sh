#!/bin/sh

BLANK='#00000000'
CLEAR='#ffffff22'
DEFAULT='#a89984'
TEXT='#1d2021'
WRONG='#cc241d'
VERIFYING='#d79921'

# --nofork keeps i3lock in the foreground so xss-lock tracks its lifetime
# correctly. The blurred lock needs a running compositor (picom) to paint
# promptly; without one it stays frozen until an input event.
i3lock \
--nofork \
--insidever-color=$CLEAR \
--ringver-color=$VERIFYING \
--insidewrong-color=$CLEAR \
--ringwrong-color=$WRONG \
--inside-color=$BLANK \
--ring-color=$DEFAULT \
--line-color=$BLANK \
--separator-color=$DEFAULT \
--verif-color=$TEXT \
--wrong-color=$TEXT \
--time-color=$TEXT \
--date-color=$TEXT \
--layout-color=$TEXT \
--keyhl-color=$WRONG \
--bshl-color=$WRONG \
--screen 1 \
--blur 15 \
--clock \
--indicator \
--time-str="%H:%M:%S" \
--date-str="%A, %Y-%m-%d" \
--keylayout 1
