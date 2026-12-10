# herdr-app: Claude usage in the sidebar

A `claude-usage` block at the bottom of the `my-main-tree` sidebar (above Settings) shows:

- **Plan use**: `5h` and `7d` bars with the percentage used and the time to reset (`2h 13m`, `6d 0h`). Green under
  60 %, yellow from 60 %, red from 85 % (theme colours `ansi2`/`ansi3`/`ansi1`). A window whose reset time has passed
  shows `0%`/`reset` until the next report. If no session reported for 15 minutes the bars dim and the header says
  how old the numbers are.
- **Sessions**: one row per live Claude Code agent in a local herdr terminal: session name (Claude's own, else the
  pane/tab/space name), model, context window %, session cost. The focused terminal's row is highlighted; a click
  focuses that agent. The header sums the live sessions: `7 live · $550`. The list scrolls past about 7 rows.
- When the sidebar is collapsed to its rail, just the 5 h and 7 d percentages.
- In the header, `▶ N` tells the N idle Claude agents on every machine to continue, and `auto` does it once when the
  plan limit resets. See [herdr-resume.md](herdr-resume.md).

Tested 2026-12-10 on herdr-app 0.1.21, Claude Code 2.1.341, Linux.

## How it works

Claude Code pipes a JSON blob to the status line command on every refresh. It carries `session_id`, `session_name`,
`model`, `context_window.used_percentage`, `cost.total_cost_usd`, and on a subscription
`rate_limits.five_hour` / `rate_limits.seven_day` (`used_percentage`, `resets_at` in epoch seconds).

`config/claude/statusline-command.sh` (installed to `~/.claude/statusline-command.sh`) prints the same status line as
before, then writes atomically to `~/.local/state/claude-usage/`:

| File | What |
|---|---|
| `<session_id>.json` | model, effort, context %, cost, duration, lines changed, cwd, herdr terminal (`HC_TERMINAL_ID`) |
| `terminal-<HC_TERMINAL_ID>.json` | the same record, for the terminal it runs in (what the mod reads) |
| `plan.json` | latest `rate_limits`. Per window the later reset wins, then the higher use, so an idle session's refresh cannot roll the numbers back |

The mod (`config/dot_config/herdr-app/mods/claude-usage/`, live in `~/.config/herdr-app/mods/claude-usage` through
the dotfiles symlink) reads `plan.json` and `terminal-<tN>.json` for each local agent whose app is `claude-code`,
every 5 s while the window is visible. Unlike the spaces-tree mods it is tracked in this repo (our own code), via
`.gitignore` exceptions for `main.js` and `mod.json`.

## Install

```bash
cd ~/dotfiles
bash install_scripts/install_claude_hooks.sh      # installs statusline-command.sh with the hooks
H=~/.config/herdr-app
node install_scripts/herdr-tree-layout.mjs $H/layouts/my-main.json $H/layouts/my-main-tree.json \
     $H/layouts/.state/my-main.json             # adds the claude-usage block (see herdr-spaces-tree.md)
herdr-app check $H/mods/claude-usage
```

The installer backs an older `~/.claude/statusline-command.sh` up once to `statusline-command.sh.pre-usage`. It sets
`statusLine` in `~/.claude/settings.json` only when none is configured; an existing one is left alone (here it
already pointed at `~/.claude/statusline-command.sh`). The settings file is rewritten only when something was added.
Running sessions pick the new script up at their next refresh; no restart needed.

## Limits

- Only local terminals: a Claude on another machine (`hc run --on`) writes its records there.
- A terminal shows its last Claude session until the new one's first status line.
- `rate_limits` is absent with API-key billing; the bars then read `n/a`.
- `<session_id>.json` files accumulate; prune `~/.local/state/claude-usage` occasionally.

## Revert

Remove the block from the layout by regenerating with an older `herdr-tree-layout.mjs`, or by hand, and restore
`~/.claude/statusline-command.sh.pre-usage` over `~/.claude/statusline-command.sh`.
