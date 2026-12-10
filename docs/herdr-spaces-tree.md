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

Files: `config/claude/hooks/tree-hook.py`, `config/claude/hooks/claude-subagent-view.py` (the click-to-view helper, see
the local patch below), `install_scripts/install_claude_hooks.sh`.

```bash
cd ~/dotfiles   # wherever this repo lives
sha256sum config/claude/hooks/tree-hook.py
# must be 86bf9acf40df678bd50b6f01d7d1bc9754d37e3a01ead6254311d28628fd02b6 (pinned 1f75a0d + local patch, below)
bash install_scripts/install_claude_hooks.sh
```

The script verifies that sha256 (aborts on mismatch), installs the file to `~/.claude/hooks/tree-hook.py` and the viewer to
`~/.claude/hooks/claude-subagent-view.py` (both mode 755), backs up `~/.claude/settings.json` once to `settings.json.pre-tree-hook` (creates `{}` if missing), and merges ten
entries running `python3 "$HOME/.claude/hooks/tree-hook.py" claude` (timeout 5): `SessionStart`,
`PreToolUse`, `PostToolUse`, `PostToolUseFailure` (matcher `Agent|Task`), `PostToolUse`, `PostToolUseFailure`
(matcher `TaskStop`), `SubagentStart`, `SubagentStop`, `Stop` and `StopFailure`. Idempotent;
reruns normalise existing entries. Restart Claude sessions afterwards. A remote machine's operator runs the same two
steps there after pulling dotfiles (and again after any viewer change): the viewer must exist on every machine that
runs Claude subagents.

`$HOME` expansion in hook commands is verified on Linux (2026-12-09, herdr-app 0.1.21, layout `main-tree`): a
subagent showed up nested under its parent after a session restart. Contingency only: if rows never appear, use `~` or
an `sh -c` wrapper in the command.

## Local patch: resumed subagents and self-healing rows

`install_scripts/patches/tree-hook-resumed-subagents.patch`, against `1f75a0d`'s `mods/spaces-tree/hooks/tree-hook.py`
(already applied to `config/claude/hooks/tree-hook.py`; the installer's sha256 is the patched file's).

Bug (found 2026-12-10): a subagent that hands back and is then resumed with `SendMessage` keeps running, but its row
showed done and vanished 15 minutes later. Claude Code (probed on 2.1.341) fires `SubagentStop` at the hand-back, then
on resume a second `SubagentStart` with the same `agent_id` and no Agent call behind it. Upstream treats such a start
as an internal helper and ignores it. It was not a hook race: the `flock` covers the whole read-modify-write, and 24
concurrent launches lose no row.

A second case (same day): a subagent that ends its turn while its own background work (a `Monitor`, a background
shell) still runs is "waiting", and resumes on its own when that work reports. Its row showed done between turns, was
pruned after 15 minutes, and the later resume's `SubagentStart` was ignored because the id was no longer in the state.

The patch:

- A `SubagentStart` for an agent id already in the state turns its row back to running. One for an id the state no
  longer has is still listed if `<session>/subagents/agent-<id>.meta.json` exists (internal helpers have none).
- A `SubagentStop` whose `background_tasks` still has running tasks named in the subagent's own transcript
  (`agent_transcript_path`) keeps the row running (`waiting` set). The list is session-wide (the parent's shells,
  sibling subagents), hence the transcript check.
- On every Claude hook event, rows are reconciled with `<session>/subagents/agent-<id>.meta.json` (only agents with a
  `toolUseId`, so internal helpers stay hidden). An unfinished agent whose transcript grew in the last 10 minutes gets
  a running row if it has none. A done row whose unfinished meta was rewritten after the row ended comes back. A
  running row whose meta says `finished` (written after the row started) ends. Missed or dropped events heal on the
  next event in that session.

### Rows that stayed "running" after the subagent was gone

Found 2026-12-10 from the state files and transcripts of a machine running many agents. Each of these ends a
subagent without a `SubagentStop`:

| Cause | What now ends the row |
|-------|-----------------------|
| `TaskStop` (meta never says `finished`) | `PostToolUse`/`PostToolUseFailure` for `TaskStop` |
| Login or usage-limit error, then the session is forked or resumed; the new session has no files for them | `SessionStart` with source `fork` or `resume` |
| Same error, session kept | the meta says `finished`, read at the next `Stop`/`StopFailure` |
| Agent call rejected by the user (only `PreToolUse` fires) | the next `Stop` drops call-id rows |
| Parallel launches start out of order: wrong name, and a call-id row nobody ends | `PostToolUse` ties call id to agent id |
| "Waiting" on a background shell that is gone | a `Stop`/`SubagentStop` whose `background_tasks` no longer has it |

As a catch-all, a `Stop` also ends any row that is not in `background_tasks` and whose transcript has been quiet for
2 minutes. A waiting row only counts tasks the transcript shows the subagent starting, not any id it mentions.

These need the main agent to fire an event: a ghost in an idle session stays until its next turn ends. Hide it by
hand with the row's x (below) if that is too long.

Re-pin: copy upstream's `hooks/tree-hook.py` over `config/claude/hooks/tree-hook.py`, then
`(cd config/claude/hooks && patch -p1 < ../../../install_scripts/patches/tree-hook-resumed-subagents.patch)`, update
`EXPECTED_SHA`, and run the reproduction:

```bash
python3 install_scripts/tests/test_tree_hook.py   # fires the hook against a scratch HOME
```

## Caveats

- Only subagents spawned after the hook is live and after the Claude session restarted are tracked.
- A ghost "running" row can persist until its agent's next turn ends, at most 6 hours. Hover it and click x to hide
  it (see the dismiss patch below).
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

Then remove the `tree-hook.py` entries from `~/.claude/settings.json`, or restore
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

  It makes three changes: the `spaces` block shows `spaces-tree`, the `panel-body` stack gets a `tree-changes` child,
  and the sidebar gets a `claude-usage` block above its footer (see [herdr-claude-usage.md](herdr-claude-usage.md)).
  spaces-tree opens that child by these ids. It also copies `my-main`'s theme pick from `.state` onto the new
  layout's root, `{light: paper, dark: gruvbox-material}`, so gruvbox stays. The `agents-drag-n-drop` agents list,
  pane header and terminal menu, the Resume sessions button and the Changes/Files panels are all kept. Re-run it
  after `my-main` changes. Layouts are gitignored here, so both layouts live only in `~/.config/herdr-app`.
- Keys: `ctrl-shift-j` opens `tree-jump`. It is set in the tracked `keys.json` and was unbound in herdr-setup's keys.
- Back to Mike's layout: `herdr-app do layout.switch '{"name":"my-main"}'`, or `ctrl-shift-l`.

## Local patch: Agents panel names agents by their session title

The Agents panel in `my-main`/`my-main-tree` is the `agents-drag-n-drop` mod, from
[mikedepo/herdr-agents-drag-n-drop](https://github.com/mikedepo/herdr-agents-drag-n-drop) @ `9d14eb5` (herdr-setup's
installer downloads it; Herdr itself doesn't ship or overwrite it, but re-installing it does). Upstream, each row shows
the raw tab name (`a.tab_name || label`), so restored tabs called `main` and unnamed tabs, which go by their number `1`,
all read "main" or "1". Its `title()` also only used the agent's live title when the tab was called after the program.

`install_scripts/patches/agents-panel-session-titles.patch` makes a row (and its task card) use `title()`, and makes
`title()` count a tab name as automatic when it isn't `named`, is the program's name, is a bare number, or is `main`.
An automatic name gives way to the terminal title Claude sets ("Lattice remote readiness"). A tab someone really
renamed still wins, and the tab name stays the fallback when the title is a path, the program name or empty. Grouping,
priority sections, status and clicks are unchanged; "Grouped by prefix" now reads the prefix from that same label.

Apply it after (re-)installing the mod:

```bash
H=~/.config/herdr-app; D=~/dotfiles
(cd $H && patch -p1 --dry-run < $D/install_scripts/patches/agents-panel-session-titles.patch \
       && patch -p1 < $D/install_scripts/patches/agents-panel-session-titles.patch)
(cd $H && herdr-app check mods/agents-drag-n-drop)
```

Undo with `patch -p1 -R` and the same file. Herdr's shipped `agents` mod (not used by these layouts) has the same
`title()` without the `main`/number rule; it isn't patched, since Herdr restores its own mods at every start.

## Local patch: click a subagent to view its transcript

Claude Code runs subagents inside its own process, so they have no terminal. With this patch, clicking a Claude
subagent row in the tree opens a peek over the tab with the subagent's transcript, rendered like a terminal: the task,
assistant text, tool calls, the first 8 lines of each tool result, and the final report. A running subagent streams
live. A finished one shows the whole log, then "press Enter to close". A second click on the same row reuses the same
viewer, an `hc` terminal named `sa-<agent id>`. When the subagent changed files, the row gets a "Files it changed"
hover button that opens the tree-changes panel. Codex and Antigravity rows behave as before. It works for rows from
this machine and from remote machines (`hc run --on <machine>`): the transcript lives on the machine of the agent.

- Viewer: `config/claude/hooks/claude-subagent-view.py`, installed by `install_claude_hooks.sh` to
  `~/.claude/hooks/claude-subagent-view.py` on every machine. The mod's own `hooks/claude-subagent-view.py` copy is no
  longer needed. It finds `~/.claude/projects/*/*/subagents/agent-<id>.jsonl` from the row's agent id and needs no hook
  change. By hand: `python3 claude-subagent-view.py <agent-id> [--no-follow] [--full]`.
- Patch: `install_scripts/patches/spaces-tree-subagent-view.patch`, against `1f75a0d`'s `main.js`. The mod runs
  `hc run --bg --json --no-parent --no-notify --rm --name sa-<id> [--on <machine>] -- sh -c <fixed script> sh <id>`.
  The id is validated (`[A-Za-z0-9_-]{1,64}`) and passed as `$1`, never spliced into the script. If the viewer is
  missing the terminal prints how to install it, waits 8 s and closes; the click then falls back to focusing the pane.

Apply it to a pristine pinned `main.js` (Part 1, step 3), and again after every re-pin (re-copy `mods/spaces-tree` from
the pin first, then drop its `hooks/`):

```bash
H=~/.config/herdr-app; D=~/dotfiles
(cd $H && patch -p1 --dry-run < $D/install_scripts/patches/spaces-tree-subagent-view.patch \
       && patch -p1 < $D/install_scripts/patches/spaces-tree-subagent-view.patch)
bash $D/install_scripts/install_claude_hooks.sh   # puts the viewer in ~/.claude/hooks
herdr-app check mods/spaces-tree
```

A second patch, `install_scripts/patches/spaces-tree-resume-button.patch`, adds the resume buttons (see
[herdr-resume.md](herdr-resume.md)). Apply it after the one above; it also applies to a pristine pinned `main.js` on its
own. The patched `main.js` imports `resume.js`, our file, so copy that in first.

```bash
cp $D/config/dot_config/herdr-app/mods/spaces-tree/resume.js $H/mods/spaces-tree/
(cd $H && patch -p1 --dry-run < $D/install_scripts/patches/spaces-tree-resume-button.patch \
       && patch -p1 < $D/install_scripts/patches/spaces-tree-resume-button.patch)
herdr-app check mods/spaces-tree
```

The patch paths are `mods/spaces-tree/main.js`, relative to `~/.config/herdr-app`. Mods hot-reload, so no restart is
needed. To undo, restore the pristine `main.js` (re-copy from the pin, or `patch -p1 -R` with the same file).

Status: the local path is tested; the remote path is untested until the first live click. Live test checklist:

1. Remote: pull dotfiles, run `bash install_scripts/install_claude_hooks.sh`, check
   `ls -l ~/.claude/hooks/claude-subagent-view.py` and `python3 --version`.
2. From here, smoke test with a real agent id from the remote `~/.claude/projects/*/*/subagents/`:

   ```bash
   hc run --on pgrogan-kinze-laptop --bg --json --name sa-test --no-parent --no-notify --rm -- \
     sh -c 'exec python3 "$HOME/.claude/hooks/claude-subagent-view.py" "$1"' sh <agent-id>
   ```

   Check the `address` form in the output (`machine/tN` or bare `tN`; the mod prefixes `machine/` when bare).
3. `hc get` / `hc read` that terminal, then `terminal.peek` it.
4. Click a remote subagent row: the peek opens, follows a running subagent live, and ends on a finished one.
5. Click the same row twice: the second click reuses the terminal, no second `sa-<id>` appears.
6. Failure cases: viewer absent (message shows, then the pane gets focused), machine asleep (click falls back to
   pane focus, no hang).
7. Re-check a local click.

## Local patch: hide a running subagent row

`install_scripts/patches/spaces-tree-dismiss-running.patch` puts the hover x on "running" subagent rows too, for a
ghost whose end never got reported. It only hides the row ("does not stop the subagent"), and the row stays hidden
when it updates or finishes. Apply on top of the two patches above (app reloads the mod by itself):

```bash
cd ~/.config/herdr-app && patch -p1 < ~/dotfiles/install_scripts/patches/spaces-tree-dismiss-running.patch
node --test ~/dotfiles/install_scripts/tests/spaces_tree_dismiss.test.mjs
```
