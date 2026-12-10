# herdr-app: tell idle Claude agents to resume

A click sends `continue` plus Enter to idle Claude Code agents. For after a move (re-docked, network back) and after a
plan limit reset, when sessions sit idle at "limit reached".

## The two buttons

Both are in the spaces-tree sidebar.

| Button | Where | Acts on | Asks first |
|---|---|---|---|
| `▶` | each Claude agent's row: under its space, `hc run` sub-agent rows, "Needs you" | that session only | no |
| `▶ N` | each machine's header ("This computer" and each added machine) | that machine's N idle Claude agents | yes |

A button shows only for a live Claude Code terminal that is `idle` or `done`. Clicking a row's `▶` does not also focus
the row. A toast says what happened; when the agent was left alone, it says why (for example "prompt holds unsent
text"). The machine button opens the `confirm` dialog with the count, the text and who gets it: Enter sends, Esc cancels.

There is no all-machines button, key or automatic send.

## What is sent, and to whom

The script `config/dot_local/scripts/claude-resume` (at `~/.local/scripts/claude-resume` through the dotfiles links)
does the work; the buttons only call it.

```bash
claude-resume --dry-run                  # who would get it, on every machine
claude-resume --host local               # this computer only
claude-resume --host my-desktop   # one machine from `hc machine ls`
claude-resume --only t7 --dry-run        # just one terminal (repeatable), also machine/t7
claude-resume --text "carry on"          # another text
claude-resume --json                     # machine output, what the buttons read
```

The text is `--text`, else `$CLAUDE_RESUME_TEXT`, else the first line of `~/.config/claude-resume/text`, else
`continue`. The buttons use the same order without `--text`, so the file is the place to change it for them.

It takes `hc ls`, keeps the live terminals whose agent is `claude-code`, and sends only to those that pass all of:

- status `idle` or `done` (done: finished and not looked at yet). `working` and `blocked` agents and terminals with
  another program (shells, other agents) are never typed into.
- the Claude prompt box is on screen: the last two horizontal rules with the `❯` line between them. A menu or dialog
  in its place means no send.
- the prompt box is empty. A prompt that holds unsent text is skipped.

Just before typing it reads the status again. An `idle` agent is sent to with `hc send --if idle`, which the core
checks at delivery. The core has no such check for `done`, so there the second read is the guard. `hc send` itself
refuses a blocked agent and holds the text while a person is typing in that terminal (up to 60 s). `--force` is never
used.

The text arrives as if typed. Run from inside a herdr terminal, plain `hc send` wraps it in `<hc from="tN">` tags and
the agent takes it for another agent's message, so the script drops `HC_TERMINAL_ID` for the send.

Exit code 1 when a send failed or the machine name is unknown. A machine that is not connected is reported and its
agents are not listed.

## Other machines

Everything runs on this computer. herdr-core lists an added machine's terminals as `machine/tN`, and `hc read` and
`hc send` reach them over the machine's existing link. Nothing is installed on the other machine.

## Limits

- Unsent text is found by reading the screen, which has no colours. A greyed suggestion in the prompt therefore
  counts as text and that agent is skipped. The `Try "..."` example of a new session is recognised and does not count.
- A `done` agent that starts working in the few milliseconds between the status read and the send still gets the
  text; Claude queues it.
- The `N` on a machine header is the idle Claude agents. The dialog's count is the exact one, after the prompt checks.
- The tree draws machine headers only when at least one added machine is known, and hides their buttons when the
  sidebar is collapsed to its rail.

## Files and tests

- `config/dot_local/scripts/claude-resume`: the script.
- `config/dot_config/herdr-app/mods/spaces-tree/resume.js`: what the buttons do. Copied into the installed
  `spaces-tree` mod, so no other mod or layout block is needed.
- `install_scripts/patches/spaces-tree-resume-button.patch`: the buttons in the third-party `main.js`. See
  [herdr-spaces-tree.md](herdr-spaces-tree.md) for how to apply it.

```bash
python3 -m unittest discover -s install_scripts/tests            # claude-resume, against a fake hc
node --test install_scripts/tests/spaces_tree_resume.test.mjs    # resume.js, with herdr stubbed
```
