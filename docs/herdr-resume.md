# herdr-app: tell idle Claude agents to resume

One click, key or command sends `continue` plus Enter to every idle Claude Code agent, on one machine or on all of
them. For after a move (re-docked, network back) and after a plan limit reset, when sessions sit idle at "limit
reached". Tested 2026-12-10 on herdr-app 0.1.21, core 0.1.23, Claude Code 2.1.341, Linux, layout `my-main-tree`.

## Where

| What | Where | Acts on |
|---|---|---|
| `▶ N` on a machine header | sidebar tree, next to the `+` of "This computer" and of each added machine | that machine's idle Claude agents |
| `▶ N` in the CLAUDE USAGE header | bottom of the sidebar | every machine |
| `ctrl-shift-r` | `keys.json`, `claude-usage.resume` | every machine |
| Command palette | "Resume idle Claude agents (all machines)" | every machine |
| `auto` in the CLAUDE USAGE header | also the palette's "Resume Claude agents at limit reset: on/off" | every machine, once, at the reset |
| `~/.local/scripts/claude-resume` | a shell | `--host <name>`, default all |

`N` is the number of idle Claude agents; a button is hidden when there are none. Every button, the key and the palette
entry first open the `confirm` dialog with the number of agents, the text and who gets it. Enter or Confirm sends, Esc
cancels. A toast then says how many received it. With nobody to send to, there is only a toast.

`auto` is off by default. Armed, it shows the time (`auto 18:40`) and, a minute after that time, sends to every
machine without asking, then turns itself off. It waits for the reset of the window that is used up (99 % or more;
the later one if both are), else for the 5 h reset. The time comes from `~/.local/state/claude-usage/plan.json` when
it is armed. Herdr must be running at that time; the armed time is kept in `shared.json`, so a restart keeps it.

## What is sent, and to whom

The script `config/dot_local/scripts/claude-resume` (at `~/.local/scripts/claude-resume` through the dotfiles links)
does the work; the mods only call it.

```bash
claude-resume --dry-run                  # who would get it, on every machine
claude-resume --host local               # this computer only
claude-resume --host my-desktop   # one machine from `hc machine ls`
claude-resume --text "carry on"          # another text
claude-resume --only t7 --dry-run        # just one terminal (repeatable)
claude-resume --json                     # machine output, what the mod reads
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
refuses a blocked agent and holds the text while a person is typing in that terminal (up to 60 s).

The text arrives as if typed. Run from inside a herdr terminal, plain `hc send` wraps it in `<hc from="tN">` tags and
the agent takes it for another agent's message, so the script drops `HC_TERMINAL_ID` for the send.

Exit code 1 when a send failed or the machine name is unknown. A machine that is not connected is reported and its
agents are not listed.

## Other machines

Everything runs on this computer. herdr-core lists an added machine's terminals as `machine/tN`, and `hc read` and
`hc send` reach them over the machine's existing link. Nothing is installed on the other machine, and the script does
not need to exist there. `--host` takes the name from `hc machine ls`; `local` is this computer.

## Limits

- Unsent text is found by reading the screen, which has no colours. A greyed suggestion in the prompt therefore
  counts as text and that agent is skipped (shown as "prompt holds unsent text"). The `Try "..."` example of a new
  session is recognised and does not count.
- A `done` agent that starts working in the few milliseconds between the status read and the send still gets the
  text; Claude queues it.
- The count on a button is the idle Claude agents. The dialog's count is the exact one, after the prompt checks.
- The key, the palette entries and the machine buttons are commands of the `claude-usage` mod, so they need a layout
  that shows it (`my-main-tree`).
- `auto` was tested for arming and disarming. Its send at the reset time runs the same code as the buttons but has
  not been watched through a real reset.

## Files

- `config/dot_local/scripts/claude-resume`: the script.
- `config/dot_config/herdr-app/mods/claude-usage/`: the commands (`resume`, `resume@<machine>`, `send@<host>`,
  `at-reset`), the all-machines button, `auto`, the palette entries.
- `install_scripts/patches/spaces-tree-resume-button.patch`: the machine-header button, a call to
  `claude-usage.resume@<machine>`. See [herdr-spaces-tree.md](herdr-spaces-tree.md) for how to apply it.
- `config/dot_config/herdr-app/keys.json`: `ctrl-shift-r`.

The machine header was chosen over a row in the Agents panel: the tree already has one header per machine, so the
`agents-drag-n-drop` mod needed no change.
