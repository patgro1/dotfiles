#!/bin/bash
# Claude Code statusLine
# Shows: 1) repo/directory  2) context window usage %  3) session cost  4) model
# Also records the session's usage for the herdr-app claude-usage mod (see docs/herdr-claude-usage.md):
#   ~/.local/state/claude-usage/<session_id>.json   model, context %, cost, cwd, herdr terminal (HC_TERMINAL_ID)
#   ~/.local/state/claude-usage/terminal-<HC_TERMINAL_ID>.json   the same record, for the herdr terminal it runs in
#   ~/.local/state/claude-usage/plan.json           latest plan rate limits (5h / 7d), when Claude Code sends them
# Installed to ~/.claude/statusline-command.sh by install_scripts/install_claude_hooks.sh.

input=$(cat)

# --- 1) Repo / directory ---
cwd=$(echo "$input" | jq -r '.workspace.current_dir // .cwd // empty')
repo_name=$(echo "$input" | jq -r '.workspace.repo.name // empty')
git_root=$(git -C "$cwd" --no-optional-locks rev-parse --show-toplevel 2>/dev/null)

if [ -z "$repo_name" ]; then
    if [ -n "$git_root" ]; then
        repo_name=$(basename "$git_root")
    else
        repo_name=$(basename "$cwd")
    fi
fi

if [ -n "$git_root" ] && [ "$cwd" != "$git_root" ]; then
    rel_path=${cwd#"$git_root"/}
    location="${repo_name}/${rel_path}"
else
    location="$repo_name"
fi

# --- 2) Context window usage ---
used_pct=$(echo "$input" | jq -r '.context_window.used_percentage // empty')
if [ -n "$used_pct" ]; then
    ctx_label=$(printf "ctx %.0f%%" "$used_pct")
else
    ctx_label="ctx n/a"
fi

# --- 3) Session cost ---
# NOTE: total_cost_usd is not part of the documented statusLine JSON schema
# on all Claude Code versions; fall back gracefully if it's absent.
cost=$(echo "$input" | jq -r '.cost.total_cost_usd // empty')
if [ -n "$cost" ]; then
    cost_label=$(printf '$%.2f' "$cost")
else
    cost_label="cost n/a"
fi

# --- 4) Model ---
model_label=$(echo "$input" | jq -r '.model.display_name // .model.id // empty')
[ -z "$model_label" ] && model_label="model n/a"

printf '\033[2;36m%s\033[0m \033[2;90m|\033[0m \033[2;33m%s\033[0m \033[2;90m|\033[0m \033[2;32m%s\033[0m \033[2;90m|\033[0m \033[2;35m%s\033[0m\n' "$location" "$ctx_label" "$cost_label" "$model_label"

# --- Usage record for herdr (silent, never changes the line above) ---
record_usage() {
    local dir=$HOME/.local/state/claude-usage sid rec tmp
    sid=$(echo "$input" | jq -r '.session_id // empty')
    case $sid in ''|*[!A-Za-z0-9_-]*) return ;; esac
    mkdir -p "$dir" || return
    rec=$(echo "$input" | jq -c --arg term "${HC_TERMINAL_ID:-}" --arg loc "$location" \
        --argjson now "$(date +%s)" '{
            session_id, updated: $now, terminal: (if $term == "" then null else $term end),
            name: .session_name, location: $loc, cwd: (.workspace.current_dir // .cwd),
            model: (.model.display_name // .model.id), model_id: .model.id, effort: .effort.level,
            context_pct: .context_window.used_percentage,
            context_size: .context_window.context_window_size,
            cost_usd: .cost.total_cost_usd,
            duration_ms: .cost.total_duration_ms,
            lines_added: .cost.total_lines_added, lines_removed: .cost.total_lines_removed,
            exceeds_200k: .exceeds_200k_tokens,
            rate_limits
        }') || return
    tmp=$(mktemp "$dir/.$sid.XXXXXX") || return
    printf '%s\n' "$rec" > "$tmp" && mv -f "$tmp" "$dir/$sid.json" || rm -f "$tmp"
    case ${HC_TERMINAL_ID:-} in
        ''|*[!A-Za-z0-9_-]*) ;;
        *) tmp=$(mktemp "$dir/.t.XXXXXX") && { printf '%s\n' "$rec" > "$tmp" \
               && mv -f "$tmp" "$dir/terminal-$HC_TERMINAL_ID.json" || rm -f "$tmp"; } ;;
    esac
    if [ "$(echo "$rec" | jq -r '.rate_limits | type')" = object ]; then
        tmp=$(mktemp "$dir/.plan.XXXXXX") || return
        # Sessions report the limits as of their own last API call, so an idle session must not roll the
        # numbers back: per window, the later reset wins, then the higher use (use only grows within a window).
        local old='{}'
        [ -f "$dir/plan.json" ] && jq -e "type == \"object\"" "$dir/plan.json" >/dev/null && old=$(cat "$dir/plan.json")
        echo "$rec" | jq -c --argjson old "$old" '
            def pick(a; b): if a == null then b elif b == null then a
                elif [b.resets_at, b.used_percentage] > [a.resets_at, a.used_percentage] then b else a end;
            {updated, session_id, rate_limits: ((.rate_limits // {}) as $n | ($old.rate_limits // {}) as $o
                | reduce ([$n, $o] | map(keys) | add | unique[]) as $w ({}; .[$w] = pick($o[$w]; $n[$w])))}' \
            > "$tmp" && mv -f "$tmp" "$dir/plan.json" || rm -f "$tmp"
    fi
}
record_usage 2>/dev/null
exit 0
