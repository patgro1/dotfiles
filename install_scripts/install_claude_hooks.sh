#!/usr/bin/env bash
# Install the herdr spaces-tree Claude Code hook (narrow variant: subagent tracking only).
# Idempotent. Copies tree-hook.py and claude-subagent-view.py (the spaces-tree click-to-view helper) to ~/.claude/hooks
# and merges hook entries into ~/.claude/settings.json.
# Commands use "$HOME" (expanded by the shell Claude Code runs hooks in), so no machine-specific paths are committed.
# tree-hook.py: https://github.com/treemiddle/herdr-spaces-tree @ 1f75a0d, sha256 below.
set -euo pipefail

EXPECTED_SHA=90e299552b8288e57d6dfeefbfa9173a8baa4388cbaf28b2a79c643aa59a9950
CONFIG_DIR=$(dirname "$(dirname "$(readlink -f "$0")")")/config
SRC=$CONFIG_DIR/claude/hooks/tree-hook.py
VIEWER=$CONFIG_DIR/claude/hooks/claude-subagent-view.py
DEST_DIR=$HOME/.claude/hooks
SETTINGS=$HOME/.claude/settings.json

echo "$EXPECTED_SHA  $SRC" | sha256sum -c --quiet -
[ -f "$VIEWER" ] || { echo "missing $VIEWER" >&2; exit 1; }
mkdir -p "$DEST_DIR"
install -m 755 "$SRC" "$DEST_DIR/tree-hook.py"
install -m 755 "$VIEWER" "$DEST_DIR/claude-subagent-view.py"

[ -f "$SETTINGS" ] || echo '{}' > "$SETTINGS"
[ -e "$SETTINGS.pre-tree-hook" ] || cp -p "$SETTINGS" "$SETTINGS.pre-tree-hook"

python3 -I - "$SETTINGS" <<'PY'
import json, os, sys, tempfile

path = os.path.realpath(sys.argv[1])
cmd = {"type": "command", "command": 'python3 "$HOME/.claude/hooks/tree-hook.py" claude', "timeout": 5}
with open(path) as f:
    data = json.load(f)
hooks = data.setdefault("hooks", {})

wanted = [("SessionStart", None), ("PreToolUse", "Agent|Task"), ("SubagentStart", None),
          ("SubagentStop", None), ("PostToolUse", "Agent|Task"), ("PostToolUseFailure", "Agent|Task")]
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

fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
with os.fdopen(fd, "w") as f:
    json.dump(data, f, indent=2)
    f.write("\n")
os.chmod(tmp, os.stat(path).st_mode & 0o777)
os.replace(tmp, path)
PY
echo "tree-hook and claude-subagent-view installed; restart Claude sessions to pick it up."
