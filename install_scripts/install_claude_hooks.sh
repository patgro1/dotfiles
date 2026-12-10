#!/usr/bin/env bash
# Install the herdr spaces-tree Claude Code hook (narrow variant: subagent tracking only).
# Idempotent. Copies tree-hook.py and claude-subagent-view.py (the spaces-tree click-to-view helper) to ~/.claude/hooks,
# statusline-command.sh (status line + usage records for the herdr claude-usage mod) to ~/.claude,
# and merges hook entries (and a statusLine, only if none is set) into ~/.claude/settings.json.
# Commands use "$HOME" (expanded by the shell Claude Code runs hooks in), so no machine-specific paths are committed.
# tree-hook.py: https://github.com/treemiddle/herdr-spaces-tree @ 1f75a0d plus patches/tree-hook-resumed-subagents.patch, sha256 below.
set -euo pipefail

EXPECTED_SHA=86bf9acf40df678bd50b6f01d7d1bc9754d37e3a01ead6254311d28628fd02b6
CONFIG_DIR=$(dirname "$(dirname "$(readlink -f "$0")")")/config
SRC=$CONFIG_DIR/claude/hooks/tree-hook.py
VIEWER=$CONFIG_DIR/claude/hooks/claude-subagent-view.py
STATUSLINE=$CONFIG_DIR/claude/statusline-command.sh
DEST_DIR=$HOME/.claude/hooks
SETTINGS=$HOME/.claude/settings.json

echo "$EXPECTED_SHA  $SRC" | sha256sum -c --quiet -
[ -f "$VIEWER" ] || { echo "missing $VIEWER" >&2; exit 1; }
mkdir -p "$DEST_DIR"
install -m 755 "$SRC" "$DEST_DIR/tree-hook.py"
install -m 755 "$VIEWER" "$DEST_DIR/claude-subagent-view.py"
[ -f "$STATUSLINE" ] || { echo "missing $STATUSLINE" >&2; exit 1; }
if [ -f "$HOME/.claude/statusline-command.sh" ] && [ ! -e "$HOME/.claude/statusline-command.sh.pre-usage" ] \
   && ! cmp -s "$STATUSLINE" "$HOME/.claude/statusline-command.sh"; then
    cp -p "$HOME/.claude/statusline-command.sh" "$HOME/.claude/statusline-command.sh.pre-usage"
fi
install -m 755 "$STATUSLINE" "$HOME/.claude/statusline-command.sh"

[ -f "$SETTINGS" ] || echo '{}' > "$SETTINGS"
[ -e "$SETTINGS.pre-tree-hook" ] || cp -p "$SETTINGS" "$SETTINGS.pre-tree-hook"

python3 -I - "$SETTINGS" <<'PY'
import json, os, sys, tempfile

path = os.path.realpath(sys.argv[1])
cmd = {"type": "command", "command": 'python3 "$HOME/.claude/hooks/tree-hook.py" claude', "timeout": 5}
with open(path) as f:
    data = json.load(f)
before = json.dumps(data, sort_keys=True)
hooks = data.setdefault("hooks", {})

wanted = [("SessionStart", None), ("PreToolUse", "Agent|Task"), ("SubagentStart", None),
          ("SubagentStop", None), ("PostToolUse", "Agent|Task"), ("PostToolUseFailure", "Agent|Task"),
          # these end rows whose SubagentStop never comes
          ("PostToolUse", "TaskStop"), ("PostToolUseFailure", "TaskStop"), ("Stop", None), ("StopFailure", None)]
for event, matcher in wanted:
    entries = hooks.setdefault(event, [])
    existing = [h for e in entries if e.get("matcher") == matcher
                for h in e.get("hooks", []) if "tree-hook.py" in h.get("command", "")]
    if existing:
        for h in existing:  # normalise to the portable form
            h.update(cmd)
        continue
    entry = {"hooks": [dict(cmd)]}
    entries.append({"matcher": matcher, **entry} if matcher else entry)

# Status line: only when none is configured, so an existing one (any path) is left alone.
data.setdefault("statusLine", {"type": "command", "command": 'bash "$HOME/.claude/statusline-command.sh"'})

if json.dumps(data, sort_keys=True) == before:
    sys.exit(0)  # nothing to add: leave the file byte-for-byte alone
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
with os.fdopen(fd, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)
    f.write("\n")
os.chmod(tmp, os.stat(path).st_mode & 0o777)
os.replace(tmp, path)
PY
echo "tree-hook, claude-subagent-view and statusline-command.sh installed; restart Claude sessions to pick up hooks."
