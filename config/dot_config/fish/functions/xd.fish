function xd --description "Point this shell's X DISPLAY at an attached tmux client, or at the laptop's own screen"
    switch "$argv[1]"
        case '' auto
            _xd_from_clients current
        case pick
            _xd_from_clients all
        case list
            _xd_list
        case local
            _xd_local
        case -h --help help
            _xd_help
        case '*'
            # Anything else is treated as a literal display spec, but validate it
            # first so a typo'd subcommand doesn't silently set a garbage DISPLAY.
            if string match -qr '^[^ :]*:[0-9]+(\.[0-9]+)?$' -- $argv[1]
                _xd_apply $argv[1] "$XAUTHORITY" explicit
            else
                echo "xd: '$argv[1]' is not a display spec or a known subcommand" >&2
                _xd_help >&2
                return 2
            end
    end
end

function _xd_help
    echo "usage: xd [auto|pick|local|list|<display>]"
    echo "  auto (default)  adopt the display of this session's attached client"
    echo "  pick            choose from every client attached to the tmux server"
    echo "  local           the laptop's own screen, wherever you're ssh'd in from"
    echo "  list            show the candidates, change nothing"
    echo "  <display>       set it verbatim, e.g. :1 or box:0"
end

# Pull a single variable out of a process's environment. Every tmux client is a
# real `tmux attach` process that inherited the right DISPLAY from wherever it
# was launched, so /proc is the live truth -- unlike `tmux show-environment`,
# which is session-scoped and only refreshed at attach time.
function _xd_environ_var --argument-names pid var
    test -r /proc/$pid/environ; or return 1
    string split0 </proc/$pid/environ | string replace --filter -r "^$var=" ''
end

# Emit one tab-separated candidate per attached client:
#   DISPLAY  XAUTHORITY  session  tty  pid
# Clients with no DISPLAY at all (a plain console attach) are skipped, and
# duplicates of a display we've already emitted are collapsed.
function _xd_candidates --argument-names scope
    set -l opts
    if test "$scope" = current
        set opts -t (tmux display-message -p '#{session_name}')
    end

    set -l seen
    for line in (tmux list-clients $opts -F '#{client_pid}'\t'#{client_tty}'\t'#{session_name}' 2>/dev/null)
        set -l parts (string split \t -- $line)
        set -l disp (_xd_environ_var $parts[1] DISPLAY)
        test -n "$disp"; or continue
        contains -- "$disp" $seen; and continue
        set -a seen "$disp"

        set -l xauth (_xd_environ_var $parts[1] XAUTHORITY)
        echo "$disp"\t"$xauth"\t"$parts[3]"\t"$parts[2]"\t"$parts[1]"
    end
end

function _xd_from_clients --argument-names scope
    if test -z "$TMUX"
        echo "xd: not in tmux; DISPLAY is currently '$DISPLAY'" >&2
        echo "    use 'xd local' or 'xd <display>' to set it anyway" >&2
        return 1
    end

    set -l rows (_xd_candidates $scope)

    switch (count $rows)
        case 0
            echo "xd: no attached client exposes a DISPLAY" >&2
            return 1
        case 1
            set -l f (string split \t -- $rows[1])
            _xd_apply "$f[1]" "$f[2]" "client on $f[4]" "$f[5]"
        case '*'
            # Genuinely ambiguous: this pane is mirrored to several clients and
            # can only hold one DISPLAY, so nothing can infer which keyboard
            # you're actually at. Ask.
            set -l choice (printf '%s\n' $rows | fzf --border=sharp --height=~40% \
                --delimiter=\t --with-nth=1,3,4 \
                --header='display  session  tty')
            test -n "$choice"; or return 1
            set -l f (string split \t -- $choice)
            _xd_apply "$f[1]" "$f[2]" "client on $f[4]" "$f[5]"
    end
end

function _xd_local
    set -l pid
    for wm in bspwm awesome i3 xmonad openbox
        set pid (pgrep -u $USER -x $wm | head -1)
        test -n "$pid"; and break
    end

    if test -z "$pid"
        _xd_apply :0 "$HOME/.Xauthority" "fallback -- no window manager found"
        return
    end

    set -l disp (_xd_environ_var $pid DISPLAY)
    if test -z "$disp"
        _xd_apply :0 "$HOME/.Xauthority" "fallback -- $wm exposes no DISPLAY"
        return
    end

    set -l xauth (_xd_environ_var $pid XAUTHORITY)
    _xd_apply "$disp" "$xauth" "local $wm" $pid
end

function _xd_list
    if test -n "$TMUX"
        for line in (_xd_candidates all)
            set -l f (string split \t -- $line)
            printf '%-16s %-16s %s\n' "$f[1]" "$f[3]" "$f[4]"
        end
    end
    echo "current: DISPLAY=$DISPLAY XAUTHORITY=$XAUTHORITY"
end

function _xd_apply --argument-names disp xauth source pid
    set -gx DISPLAY $disp

    # DISPLAY and XAUTHORITY have to move together -- the cookie for :0 won't
    # authorize localhost:10.0 and vice versa. An empty XAUTHORITY is erased
    # rather than set blank so X falls back to ~/.Xauthority.
    if test -n "$xauth"
        set -gx XAUTHORITY $xauth
    else
        set -e XAUTHORITY
    end

    # The agent socket goes stale in an old pane for exactly the same reason
    # DISPLAY does, so carry it along whenever we know which process to ask.
    if test -n "$pid"
        set -l sock (_xd_environ_var $pid SSH_AUTH_SOCK)
        test -n "$sock"; and set -gx SSH_AUTH_SOCK $sock
    end

    echo "DISPLAY=$disp ($source)"

    if command -q xdpyinfo; and not xdpyinfo >/dev/null 2>&1
        echo "xd: $disp is not responding -- X11 forwarding off, or wrong auth cookie?" >&2
    end
end
