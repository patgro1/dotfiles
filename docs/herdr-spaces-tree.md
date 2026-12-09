# herdr-app spaces-tree setup

Spaces tree sidebar for herdr-app (mods `spaces-tree`, `tree-jump`, `tree-changes`, layout `main-tree`) plus a
Claude Code hook that tracks subagents. No `docs/` existed before; this is the first file in it. README.org is a stub
and was left alone.

- Upstream: https://github.com/treemiddle/herdr-spaces-tree
- Pinned commit: `1f75a0d77c5845ea98c7555e7a78f85665d44901`
- Reviewed 2026-12-09: single author, 24 commits, no network except `gh` run as the user, no telemetry, all
  subprocess args are argv lists.
- Tested on herdr-app 0.1.21 (core 0.1.23), Linux.
- Needs: `herdr-app`, `gh`, `git`, `python3`, `xdg-open`.

If anything below differs from what you see (hash, sha256, a `check` failure, an existing name), stop and report.
Do not improvise.

## Do not use upstream install.sh

It always switches your layout, reformats `~/.claude/settings.json`, creates `~/.gemini/config/hooks.json` and binds
`cmd-j` (Mac-minded). herdr-app has no install command for community mods, so the install is a manual copy, per
"Layouts and mods other people made" in `~/.config/herdr-app/AGENTS.md`. Never run anything from the upstream clone.

## Part 1: mods and layout

Rules: never overwrite an existing name, and read the files before copying. If `mods/spaces-tree`, `mods/tree-jump`,
`mods/tree-changes` or `layouts/main-tree.json` already exist under `~/.config/herdr-app`, stop.

1. Clone into a fresh temp dir and pin the commit.

   ```bash
   T=$(mktemp -d) && git clone https://github.com/treemiddle/herdr-spaces-tree "$T/repo" && cd "$T/repo"
   git checkout 1f75a0d77c5845ea98c7555e7a78f85665d44901
   test "$(git rev-parse HEAD)" = 1f75a0d77c5845ea98c7555e7a78f85665d44901 && echo pinned
   ```

2. Read `layouts/main-tree.json` and every file under `mods/` before continuing. Expected: `gh` calls, `git`
   subprocesses, no other network.

3. Back up settings, then copy. `hooks/` is removed from `spaces-tree` (the dotfiles hook in Part 2 replaces it).

   ```bash
   H=~/.config/herdr-app
   cp -p $H/keys.json $H/keys.json.pre-tree; cp -p $H/settings.json $H/settings.json.pre-tree
   cp -R mods/spaces-tree mods/tree-jump mods/tree-changes $H/mods/
   rm -r $H/mods/spaces-tree/hooks
   cp layouts/main-tree.json $H/layouts/
   ```

   `rm -r` is only safe here because the path is the fresh copy. Mind your own approval rules.

4. Check each mod. All three must pass.

   ```bash
   for m in spaces-tree tree-jump tree-changes; do herdr-app check "$m"; done
   ```

5. Switch layout.

   ```bash
   herdr-app do layout.switch '{"name":"main-tree"}'
   ```

6. Keys: none are added. Optional, by hand: bind `ctrl-shift-j` to `mod.open:tree-jump` in
   `~/.config/herdr-app/keys.json`, following the format already in that file.

## Part 2: Claude Code subagent hook (from this repo)

Files: `config/claude/hooks/tree-hook.py`, `install_scripts/install_claude_hooks.sh`.

```bash
cd ~/dotfiles   # wherever this repo lives
sha256sum config/claude/hooks/tree-hook.py
# must be 90e299552b8288e57d6dfeefbfa9173a8baa4388cbaf28b2a79c643aa59a9950
bash install_scripts/install_claude_hooks.sh
```

The script verifies that sha256 (aborts on mismatch), installs the file to `~/.claude/hooks/tree-hook.py` (mode 755),
backs up `~/.claude/settings.json` once to `settings.json.pre-tree-hook` (creates `{}` if missing), and merges six
entries running `python3 "$HOME/.claude/hooks/tree-hook.py" claude` (timeout 5): `SessionStart`, and
`PreToolUse`, `PostToolUse`, `PostToolUseFailure` (matcher `Agent|Task`), `SubagentStart`, `SubagentStop`. Idempotent;
reruns normalise existing entries. Restart Claude sessions afterwards.

`$HOME` expansion in hook commands is verified on Linux (2026-12-09, herdr-app 0.1.21, layout `main-tree`): a
subagent showed up nested under its parent after a session restart. Contingency only: if rows never appear, use `~` or
an `sh -c` wrapper in the command.

## Caveats

- Only subagents spawned after the hook is live and after the Claude session restarted are tracked.
- Ghost "running" rows can persist up to 6 hours. Running rows have no hide button. Clear one by starting a new Claude
  session in that terminal, or delete `~/.local/state/spaces-tree/<HC_TERMINAL_ID>.json`.
- State files accumulate in `~/.local/state/spaces-tree`. Prune occasionally.
- The layout is based on 0.1.18 code. It loses `main`'s Settings > Look options (pane_gaps etc.) but keeps the
  `settings.json` theme.
- `gh` calls reach GitHub as your login roughly every 3 minutes per worktree row.

## Verify

- [ ] All three `herdr-app check` pass.
- [ ] `herdr-app status` shows no errors and layout `main-tree`.
- [ ] No `*.error` files under `~/.config/herdr-app` or `~/.local/state/spaces-tree`.
- [ ] The first-run hint in the tree disappears.
- [ ] Start Claude, spawn a subagent, see its row appear and then finish.

## Revert

Instant, keeps everything installed:

```bash
herdr-app do layout.switch '{"name":"main"}'
```

Full removal, run by hand (`rm -r` needs manual approval):

```bash
H=~/.config/herdr-app
rm -r $H/mods/spaces-tree $H/mods/tree-jump $H/mods/tree-changes
rm $H/layouts/main-tree.json
rm -r ~/.local/state/spaces-tree
rm ~/.claude/hooks/tree-hook.py
```

Then remove the six `tree-hook.py` entries from `~/.claude/settings.json`, or restore
`~/.claude/settings.json.pre-tree-hook` if nothing else changed since. `keys.json.pre-tree` and
`settings.json.pre-tree` are the herdr-app backups.

## On top of mikedepo/herdr-setup my-main (current setup)

Since herdr was reset to [mikedepo/herdr-setup](https://github.com/mikedepo/herdr-setup) @ `7e0de58` (layout `my-main`
with the `agents-drag-n-drop` and `session-restore` mods), the tree runs as a variant of that layout, `my-main-tree`,
rather than upstream's `main-tree`. Done 2026-12-09 on herdr-app 0.1.21.

- Mods: same pinned `1f75a0d` copy as Part 1, step 3 (`spaces-tree` without `hooks/`, `tree-jump`, `tree-changes`).
  The Claude hook from Part 2 is unchanged.
- Layout: generated, not copied, so it follows whatever `my-main` holds:

  ```bash
  H=~/.config/herdr-app
  node install_scripts/herdr-tree-layout.mjs $H/layouts/my-main.json $H/layouts/my-main-tree.json \
       $H/layouts/.state/my-main.json
  herdr-app do layout.switch '{"name":"my-main-tree"}'
  ```

  It makes two changes: the `spaces` block shows `spaces-tree`, and the `panel-body` stack gets a `tree-changes` child.
  spaces-tree opens that child by these ids. It also copies `my-main`'s theme pick from `.state` onto the new
  layout's root, `{light: paper, dark: gruvbox-material}`, so gruvbox stays. The `agents-drag-n-drop` agents list,
  pane header and terminal menu, the Resume sessions button and the Changes/Files panels are all kept. Re-run it
  after `my-main` changes. Layouts are gitignored here, so both layouts live only in `~/.config/herdr-app`.
- Keys: `ctrl-shift-j` opens `tree-jump`. It is set in the tracked `keys.json` and was unbound in herdr-setup's keys.
- Back to Mike's layout: `herdr-app do layout.switch '{"name":"my-main"}'`, or `ctrl-shift-l`.
