#!/usr/bin/env python3
"""Show a Claude Code subagent's transcript like a terminal, live while it runs.

    claude-subagent-view.py <agent-id | toolu_id | path/to/agent-<id>.jsonl> [--no-follow] [--full]

Claude Code runs subagents in-process (no PTY); it writes each one's transcript to
    ~/.claude/projects/<cwd-slug>/<session-id>/subagents/agent-<agentId>.jsonl
next to agent-<agentId>.meta.json ({description, agentType, model, toolUseId, finished}).
The agent id alone finds it (ids are unique), so the spaces-tree row's key is enough.
"""
import glob
import json
import os
import shutil
import sys
import time

PROJECTS = os.path.expanduser("~/.claude/projects")
DIM, BOLD, RST = "\033[2m", "\033[1m", "\033[0m"
CYAN, YEL, GRN, RED, MAG = "\033[36m", "\033[33m", "\033[32m", "\033[31m", "\033[35m"
RESULT_LINES = 8  # tool output lines shown (--full: all)


def resolve(arg):
    if os.path.isfile(arg):
        return arg
    if arg.startswith("toolu_"):  # a row still keyed by its Agent tool call
        for meta in glob.glob(f"{PROJECTS}/*/*/subagents/agent-*.meta.json"):
            try:
                if json.load(open(meta)).get("toolUseId") == arg:
                    return meta[: -len(".meta.json")] + ".jsonl"
            except Exception:
                pass
        return None
    hits = glob.glob(f"{PROJECTS}/*/*/subagents/agent-{glob.escape(arg)}.jsonl")
    return max(hits, key=os.path.getmtime) if hits else None


def meta_of(path):
    try:
        return json.load(open(path[: -len(".jsonl")] + ".meta.json"))
    except Exception:
        return {}


def short(value, width):
    s = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    s = " ".join(s.split())
    return s if len(s) <= width else s[: width - 1] + "…"


def tool_summary(name, inp):
    if not isinstance(inp, dict):
        return short(inp, 200)
    for key in ("command", "file_path", "pattern", "url", "query", "description", "prompt", "skill"):
        if key in inp:
            extra = f"  {DIM}# {short(inp['description'], 60)}{RST}" if key == "command" and inp.get("description") else ""
            return short(inp[key], 200) + extra
    return short(inp, 200)


def result_text(content):
    if isinstance(content, list):
        return "\n".join(c.get("text", "") if c.get("type") == "text" else f"[{c.get('type')}]"
                         for c in content if isinstance(c, dict))
    return content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)


def render(rec, full, width, out):
    kind = rec.get("type")
    msg = rec.get("message") or {}
    content = msg.get("content")
    ts = (rec.get("timestamp") or "")[11:19]
    stamp = f"{DIM}{ts}{RST} " if ts else ""
    if rec.get("isMeta"):
        return  # harness reminders, not the task
    if kind == "user" and isinstance(content, str):
        text = content if full else short(content, 600)
        out.append(f"{stamp}{BOLD}{MAG}▶ task{RST}\n{text}\n")
        return
    if not isinstance(content, list):
        return
    for block in content:
        t = block.get("type")
        if kind == "assistant" and t == "text" and block.get("text", "").strip():
            out.append(f"{stamp}{BOLD}{GRN}● {RST}{block['text'].strip()}\n")
        elif kind == "assistant" and t == "thinking":
            out.append(f"{stamp}{DIM}∴ thinking…{RST}")
        elif kind == "assistant" and t == "tool_use" and block.get("name") == "SubagentHandback":
            report = (block.get("input") or {}).get("message", "")
            out.append(f"{stamp}{BOLD}{GRN}● report{RST}\n{report.strip()}\n")
        elif kind == "assistant" and t == "tool_use":
            out.append(f"{stamp}{CYAN}{BOLD}⏺ {block.get('name')}{RST}{CYAN}({tool_summary(block.get('name'), block.get('input'))}){RST}")
        elif kind == "user" and t == "tool_result":
            lines = result_text(block.get("content")).rstrip().splitlines() or ["(no output)"]
            color = RED if block.get("is_error") else DIM
            shown = lines if full else lines[:RESULT_LINES]
            for i, line in enumerate(shown):
                out.append(f"  {color}{'⎿ ' if i == 0 else '  '}{line[: width - 6]}{RST}")
            if len(lines) > len(shown):
                out.append(f"  {DIM}  … +{len(lines) - len(shown)} lines{RST}")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    follow, full = "--no-follow" not in sys.argv, "--full" in sys.argv
    if not args:
        sys.exit(__doc__)
    path = resolve(args[0])
    if not path:
        sys.exit(f"no transcript for subagent {args[0]} under {PROJECTS}/*/*/subagents/")
    width = shutil.get_terminal_size((120, 40)).columns
    meta = meta_of(path)
    sys.stdout.write(f"\033]0;{meta.get('description') or 'subagent'}\007")  # terminal title
    print(f"{BOLD}{meta.get('description') or 'subagent'}{RST}  {DIM}{meta.get('agentType', '')} · "
          f"{meta.get('model', '')} · {os.path.basename(path)}{RST}\n{DIM}{'─' * min(width, 100)}{RST}")
    pos, buf, idle = 0, "", 0
    while True:
        with open(path, encoding="utf-8", errors="replace") as f:
            f.seek(pos)
            chunk = f.read()
            pos = f.tell()
        buf += chunk
        *lines, buf = buf.split("\n")  # keep a half-written last line for next time
        out = []
        for line in lines:
            try:
                render(json.loads(line), full, width, out)
            except Exception:
                pass
        if out:
            print("\n".join(out), flush=True)
        if not follow:
            break
        idle = 0 if chunk else idle + 1
        # Done: meta says finished and nothing new came for a second.
        if idle >= 2 and meta_of(path).get("finished"):
            break
        time.sleep(0.5)
    print(f"\n{DIM}{'─' * min(width, 100)}\n✓ subagent finished{RST}", flush=True)
    if follow and sys.stdin.isatty():
        print(f"{DIM}press Enter to close{RST}", flush=True)
        try:
            input()
        except (EOFError, KeyboardInterrupt):
            pass


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
