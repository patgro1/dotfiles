#!/usr/bin/env python3
"""spaces-tree bridge: agent hooks -> ~/.local/state/spaces-tree/<terminal>.json

Called by Claude Code, Codex and Antigravity (agy) hooks as
    python3 tree-hook.py <agent> [event]
with the hook's JSON on stdin. Records, per Herdr terminal (HC_TERMINAL_ID):
  - subagents the agent started (running / done)
  - git worktrees the agent created or moved into
The spaces-tree mod reads these files and nests them under the agent's row.
Never fails the agent: every error exits 0 quietly.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

STATE_DIR = os.path.expanduser("~/.local/state/spaces-tree")
SUBAGENT_TOOLS = {"Agent", "Task"}  # Claude Code
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}  # Claude Code: files a subagent changed
AGY_EDIT_TOOLS = {"edit_file", "write_file", "write_to_file", "create_file", "delete_file",
                  "replace_file_content", "multi_replace_file_content"}
PATCH_FILE = re.compile(r"^\*\*\* (?:Update File|Add File|Delete File|Move to): (.+)$", re.M)  # Codex apply_patch
KEEP_FILES = 300
KEEP_DONE = 15 * 60  # forget finished subagents after this many seconds
KEEP_RUNNING = 6 * 3600  # and "running" ones that never reported an end
LIVE_TRANSCRIPT = 10 * 60  # Claude: an unfinished subagent whose transcript grew this recently is running
QUIET = 2 * 60  # Claude: a row missing from the session's running tasks ends once its transcript is this old
OVER = {"completed", "failed", "killed", "stopped"}  # background task statuses
# How a transcript records the id of a background shell, monitor or subagent that its agent started.
STARTED = rb'(?:backgroundTaskId\\?"\s*:\s*\\?"|with ID: |Monitor started \(task |agentId: |"agentId"\s*:\s*")%s(?![A-Za-z0-9])'


def reply(agent, event):
    # Antigravity expects JSON on stdout from every hook.
    if agent == "agy":
        sys.stdout.write('{"decision":""}\n' if event == "Stop" else "{}\n")
        sys.stdout.flush()


def git(path, *args):
    try:
        r = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True, timeout=3)
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:
        return None


def linked_worktree(path):
    """(top, branch, repo) when path is inside a linked (non-main) worktree."""
    if not path or not os.path.isdir(path):
        return None
    out = git(path, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir")
    if not out:
        return None
    lines = out.splitlines()
    if len(lines) < 2:
        return None
    top, common = lines[0], lines[1]
    if os.path.realpath(common) == os.path.realpath(os.path.join(top, ".git")):
        return None  # the main checkout
    repo = os.path.basename(common[:-5]) if common.endswith("/.git") else os.path.basename(common)
    return top, git(top, "branch", "--show-current") or "(detached)", repo


def candidate_dirs(text, cwd):
    """Folders a command may have run git in: cwd, `cd X`, `git -C X`."""
    dirs = [cwd] if cwd else []
    for m in re.finditer(r"(?:\bcd|-C)\s+(\"[^\"]+\"|'[^']+'|[^\s;&|)]+)", text):
        d = os.path.expanduser(m.group(1).strip("\"'"))
        if cwd and not os.path.isabs(d):
            d = os.path.join(cwd, d)
        dirs.append(os.path.normpath(d))
    return dirs


def new_worktrees(text, cwd):
    """Linked worktrees of the repos the command touched, made in the last 3 minutes."""
    found, seen = [], set()
    for d in candidate_dirs(text, cwd):
        if not os.path.isdir(d):
            continue
        listing = git(d, "worktree", "list", "--porcelain")
        if not listing:
            continue
        for block in listing.split("\n\n"):
            path = next((l[9:] for l in block.splitlines() if l.startswith("worktree ")), None)
            if not path or path in seen:
                continue
            seen.add(path)
            marker = os.path.join(path, ".git")
            try:
                fresh = os.path.isfile(marker) and time.time() - os.stat(marker).st_mtime < 180
            except OSError:
                fresh = False
            if fresh:
                info = linked_worktree(path)
                if info:
                    found.append(info)
    return found


def text_of(value):
    try:
        return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    except Exception:
        return str(value)


def decoded(value):
    # Antigravity passes some tool arguments JSON-encoded ("\"kill\"", "[\"id\"]").
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return value
    return value


def hc_json(*args):
    exe = shutil.which("hc") or os.path.expanduser("~/.local/bin/hc")
    if not os.path.isfile(exe):
        return None
    try:
        r = subprocess.run([exe, *args, "--json"], capture_output=True, text=True, timeout=3)
        return json.loads(r.stdout) if r.returncode == 0 else None
    except Exception:
        return None


def seconds_running(pid):
    try:
        out = subprocess.run(["ps", "-o", "etime=", "-p", str(pid)], capture_output=True, text=True, timeout=2).stdout
    except Exception:
        return None
    parts = out.strip().replace("-", ":").split(":")
    if not out.strip() or not all(p.isdigit() for p in parts):
        return None
    total = 0
    for p, unit in zip(reversed(parts), (1, 60, 3600, 86400)):
        total += int(p) * unit
    return total


def newest_codex_terminal():
    listing = hc_json("ls") or {}
    best = None
    for t in listing.get("terminals", []):
        addr = t.get("address") or ""
        if t.get("agent") != "codex" or "/" in addr:
            continue
        pid = ((hc_json("get", addr) or {}).get("foreground") or {}).get("pid")
        age = seconds_running(pid) if pid else None
        if age is not None and (best is None or age < best[0]):
            best = (age, addr)
    return best[1] if best else None


def codex_terminal(event, data, term):
    # Codex runs hooks from a shared app-server daemon, so HC_TERMINAL_ID is the terminal
    # that started the daemon. Pair each session with the codex terminal started last.
    session = data.get("session_id")
    if not session:
        return term
    path = os.path.join(STATE_DIR, "codex-sessions.json")
    try:
        with open(path, encoding="utf-8") as f:
            sessions = json.load(f)
    except Exception:
        sessions = {}
    if event == "SessionStart" and session not in sessions:
        found = newest_codex_terminal()
        if found:
            sessions[session] = found
            sessions = dict(list(sessions.items())[-200:])
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(sessions, f)
            os.replace(tmp, path)
    return sessions.get(session) or term


def main():
    agent = sys.argv[1] if len(sys.argv) > 1 else "agent"
    arg_event = sys.argv[2] if len(sys.argv) > 2 else ""
    raw = sys.stdin.read() if not sys.stdin.isatty() else ""
    try:
        data = json.loads(raw) if raw.strip() else {}
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    event = str(data.get("hook_event_name") or data.get("hookEventName") or data.get("event") or arg_event)
    reply(agent, event)

    term = os.environ.get("HC_TERMINAL_ID")
    if not term:
        return  # not inside a Herdr terminal
    os.makedirs(STATE_DIR, exist_ok=True)
    if agent == "codex":
        term = codex_terminal(event, data, term)
    path = os.path.join(STATE_DIR, re.sub(r"[^A-Za-z0-9_.-]", "_", term) + ".json")

    import fcntl
    with open(path + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with open(path, encoding="utf-8") as f:
                state = json.load(f)
        except Exception:
            state = {}
        before = json.dumps(state, sort_keys=True)
        update(state, agent, event, data)
        if json.dumps(state, sort_keys=True) != before:
            state["updated"] = time.time()
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False)
            os.replace(tmp, path)


def add_file(entry, path, cwd):
    if not entry or not path:
        return
    path = os.path.normpath(path if os.path.isabs(path) or not cwd else os.path.join(cwd, path))
    files = entry.setdefault("files", [])
    if path not in files:
        files.append(path)
        del files[:-KEEP_FILES]


def claude_meta(transcript, sid):
    """<session>/subagents/agent-<sid>.meta.json when the subagent was launched by an Agent call."""
    if not isinstance(transcript, str) or not transcript.endswith(".jsonl") or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", sid):
        return None
    try:
        with open(os.path.join(transcript[:-6], "subagents", f"agent-{sid}.meta.json"), encoding="utf-8") as f:
            meta = json.load(f)
    except Exception:
        return None
    return meta if isinstance(meta, dict) and meta.get("toolUseId") else None


def live_tasks(data):
    """Ids in a Stop/SubagentStop's background_tasks: everything of the session still in flight."""
    tasks = data.get("background_tasks")
    return {str(t.get("id")) for t in tasks if isinstance(t, dict) and t.get("id") and t.get("status") not in OVER}


def started_by(log_path, ids):
    """Those of ids that the transcript at log_path shows its agent starting."""
    try:
        with open(log_path, "rb") as f:
            log = f.read()
    except (OSError, TypeError):
        return []
    return sorted(i for i in ids if re.search(STARTED % re.escape(i.encode()), log))


def waits_on_own_work(sid, data):
    """The running tasks this subagent started itself. SubagentStop's background_tasks lists
    those of the whole session (the parent's shells, sibling subagents...)."""
    if not isinstance(data.get("background_tasks"), list):
        return []
    return started_by(data.get("agent_transcript_path"), live_tasks(data) - {sid})


def end_row(row, now):
    row.update(status="done", end=now)
    row.pop("waiting", None)
    row.pop("waiting_on", None)


def sweep_claude(subs, event, data, now):
    """End rows whose stop never came, using the session's list of tasks in flight. TaskStop,
    an API error (usage limit, login) or a rejected Agent call end a subagent without a
    SubagentStop, and a forked or restarted session leaves rows behind with no files to check."""
    if not isinstance(data.get("background_tasks"), list):
        return
    live = live_tasks(data)
    transcript = data.get("transcript_path")
    if not isinstance(transcript, str) or not transcript.endswith(".jsonl"):
        return
    for sid, row in list(subs.items()):
        if row.get("status") != "running" or sid in live:
            continue
        log = os.path.join(transcript[:-6], "subagents", f"agent-{sid}.jsonl")
        if row.get("waiting"):
            # Over once nothing it waits for is in flight. (If that work just reported, the
            # SubagentStart that follows turns the row back to running.)
            own = row.get("waiting_on")
            if own is None:
                own = started_by(log, live)
            if not live.intersection(own):
                end_row(row, now)
        elif event == "Stop":
            # Only at the end of the main agent's turn: no foreground subagent of its own can
            # be running then, and those are not listed as background tasks.
            if sid.startswith("toolu_"):
                # Every launch that happened has its agent id by now: this one never did.
                if not row.get("parent"):
                    del subs[sid]
                continue
            if now - max(row.get("start") or 0, row.get("resumed") or 0) < QUIET:
                continue
            try:
                if now - os.stat(log).st_mtime < QUIET:
                    continue
            except OSError:
                pass  # no transcript in this session at all
            if (claude_meta(transcript, sid) or {}).get("parentAgentId") in live:
                continue  # possibly a foreground child of a subagent that still runs
            end_row(row, now)


def reconcile_claude(subs, transcript, now):
    """Self-heal Claude rows from <session>/subagents/agent-<id>.meta.json, which Claude Code
    writes on launch, rewrites with "finished": true at the end and rewrites without it when
    the agent is resumed. Catches hook events that never came or were dropped: a missing
    running row comes back, a running row that finished ends."""
    if not isinstance(transcript, str) or not transcript.endswith(".jsonl"):
        return
    folder = os.path.join(transcript[:-6], "subagents")
    try:
        names = [n for n in os.listdir(folder) if n.startswith("agent-") and n.endswith(".meta.json")]
    except OSError:
        return
    for name in names:
        sid = name[6:-10]
        meta_path = os.path.join(folder, name)
        try:
            meta_mtime = os.stat(meta_path).st_mtime
            log_mtime = os.stat(meta_path[:-10] + ".jsonl").st_mtime
            if now - max(meta_mtime, log_mtime) > KEEP_RUNNING:
                continue
            with open(meta_path, encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            continue
        if not isinstance(meta, dict) or not meta.get("toolUseId"):
            continue  # internal helper, not launched by an Agent call
        row = subs.get(sid)
        if meta.get("finished"):
            # Only a finish written after the row (re)started counts: a resume restarts the
            # row a moment before Claude Code rewrites the meta.
            # A row waiting on its own background work has a finished meta too: leave it.
            if (row and row.get("status") == "running" and not row.get("waiting")
                    and meta_mtime > max(row.get("start") or 0, row.get("resumed") or 0)):
                row.update(status="done", end=meta_mtime)
        elif now - log_mtime < LIVE_TRANSCRIPT:
            if row is None and str(meta["toolUseId"]) not in subs:
                subs[sid] = {"name": str(meta.get("description") or meta.get("agentType") or "subagent"),
                             "type": str(meta.get("agentType") or ""), "status": "running",
                             "start": meta_mtime, "end": None}
            elif row and row.get("status") == "done" and meta_mtime > (row.get("end") or now):
                # Unfinished meta written after the row ended: the agent was resumed. (A normal
                # end fires SubagentStop a moment before the finished meta: that one stays done.)
                row.update(status="running", end=None, resumed=now)


def update(state, agent, event, data):
    now = time.time()
    state["agent"] = agent
    subs = state.setdefault("subagents", {})
    wts = state.setdefault("worktrees", {})
    pending = state.setdefault("pending", [])
    tool = str(data.get("tool_name") or data.get("tool") or "")
    tin = data.get("tool_input") if "tool_input" in data else data.get("input", {})
    call = data.get("toolCall")  # Antigravity: {"name": ..., "args": {...}}
    if isinstance(call, str):
        try:
            call = json.loads(call)
        except Exception:
            call = None
    if isinstance(call, dict) and not tool:
        tool = str(call.get("name") or "")
        tin = call.get("args") or {}
    cwd =data.get("cwd") or data.get("workspace") or None
    if isinstance(cwd, list):
        cwd = cwd[0] if cwd else None

    # Antigravity runs each subagent as a conversation of its own: bind it to its row.
    conv = str(data.get("conversationId") or "") if agent == "agy" else ""
    owner = next((s for s in subs.values() if conv and s.get("conv") == conv), None)
    if agent == "agy" and event == "PreInvocation" and conv and not owner and conv != state.get("session"):
        waiting = [s for s in subs.values() if s.get("type") == "invoke_subagent" and s.get("status") == "running"
                   and not s.get("conv") and now - (s.get("start") or 0) < 60]
        if waiting:
            owner = max(waiting, key=lambda s: s.get("start") or 0)
            owner["conv"] = conv
        else:
            seen = state.setdefault("convs", [])
            seen[:] = [c for c in seen if now - c["t"] < 60][-5:] + [{"id": conv, "t": now}]

    session = data.get("session_id") or data.get("conversation_id") or data.get("thread_id")
    if agent != "agy" and event in ("SessionStart", "PreInvocation") and session and session != state.get("session"):
        source = data.get("source")
        if event == "SessionStart" and source in (None, "startup", "clear"):
            subs.clear()
            pending.clear()
        state["session"] = session
    if agent == "claude" and event == "SessionStart" and data.get("source") in ("resume", "fork"):
        # Subagents don't outlive the session they ran in: none of these will report a stop.
        pending.clear()
        for s in subs.values():
            if s.get("status") == "running":
                end_row(s, now)

    # --- subagents ---------------------------------------------------------
    call_id = str(data.get("tool_use_id") or "")
    if event == "PreToolUse" and tool in SUBAGENT_TOOLS and isinstance(tin, dict):
        desc = tin.get("description") or tin.get("subagent_type") or "subagent"
        kind = tin.get("subagent_type") or ""
        pending.append({"desc": desc, "type": kind, "t": now, "call": call_id})
        # Shown from the call on: some subagents (web-fetch) never report SubagentStart/Stop.
        if call_id:
            subs[call_id] = {"name": desc, "type": kind, "status": "running", "start": now, "end": None}
            if agent == "claude" and data.get("agent_id"):
                subs[call_id]["parent"] = str(data["agent_id"])
    elif agent == "claude" and event in ("PostToolUse", "PostToolUseFailure") and tool in SUBAGENT_TOOLS:
        resp = data.get("tool_response")
        resp = resp if isinstance(resp, dict) else {}
        if resp.get("status") == "async_launched" and resp.get("agentId"):
            # The one event that ties the call to its agent id. Parallel launches can start
            # in any order, so SubagentStart may have given the row another call's name.
            pending[:] = [p for p in pending if p.get("call") != call_id]
            key = str(resp["agentId"])
            early = subs.pop(call_id, None)
            row = subs.get(key) or early or {"status": "running", "start": now, "end": None}
            if isinstance(tin, dict) and tin.get("description"):
                row.update(name=tin["description"], type=tin.get("subagent_type") or row.get("type") or "")
            if row.get("name"):
                subs[key] = row
        elif resp.get("status") != "async_launched":
            # Finished in the foreground, or refused: end its row, whether SubagentStart named it or not.
            pending[:] = [p for p in pending if p.get("call") != call_id]
            key = str(resp.get("agentId") or "")
            entry = subs.get(key) or subs.get(call_id)
            if entry and entry.get("status") == "running":
                entry.update(status="done", end=now)
            if event == "PostToolUseFailure" and call_id in subs and not key:
                del subs[call_id]
    elif agent == "claude" and event in ("PostToolUse", "PostToolUseFailure") and tool == "TaskStop" and isinstance(tin, dict):
        # A stopped task never reports its own end. A failed TaskStop ("no task found",
        # "not running") says just as much that it is not running.
        stopped = str(tin.get("task_id") or tin.get("shell_id") or "")
        for sid, s in subs.items():
            if s.get("status") != "running" or not stopped:
                continue
            if sid == stopped:
                end_row(s, now)
            elif stopped in (s.get("waiting_on") or []):
                s["waiting_on"] = [i for i in s["waiting_on"] if i != stopped]
                if not s["waiting_on"]:
                    end_row(s, now)
    elif event == "SubagentStart" and agent == "claude" and str(data.get("agent_id") or "") in subs:
        # A finished subagent resumed (SendMessage to it, or its own background work reported):
        # Claude Code starts it again under the same agent_id, with no Agent call behind it.
        subs[str(data["agent_id"])].update(status="running", end=None, resumed=now)
        subs[str(data["agent_id"])].pop("waiting", None)
        subs[str(data["agent_id"])].pop("waiting_on", None)
    elif event == "SubagentStart":
        sid = str(data.get("agent_id") or data.get("subagent_id") or data.get("id") or f"s{now}")
        kind = str(data.get("agent_type") or data.get("subagent_type") or "")
        meta = claude_meta(data.get("transcript_path"), sid) if agent == "claude" else None
        if meta:  # it names the call that launched this agent
            pick = next((p for p in pending if p.get("call") == meta["toolUseId"]), None)
        else:
            pick = next((p for p in pending if kind and p.get("type") == kind), None) or (pending[0] if pending else None)
        if pick:
            pending.remove(pick)
        early = subs.pop(pick.get("call"), None) if pick and pick.get("call") else None
        if meta and not pick:
            early = subs.pop(str(meta["toolUseId"]), None)
        elif agent == "claude" and not pick:
            early = next((subs.pop(k) for k, s in list(subs.items())
                          if k.startswith("toolu_") and s.get("status") == "running" and s.get("type") == kind), None)
        # Claude Code also runs internal helpers (recaps, summaries) as subagents with no
        # Agent tool call behind them: only list the ones the agent actually launched.
        if early:
            subs[sid] = early
        elif agent != "claude" or pick:
            subs[sid] = {"name": (pick or {}).get("desc") or kind or "subagent", "type": kind,
                         "status": "running", "start": now, "end": None}
        else:
            # A resume of a subagent whose row was already pruned: an Agent-launched one has a
            # meta file (internal helpers have none).
            if meta:
                subs[sid] = {"name": str(meta.get("description") or kind or "subagent"), "type": kind,
                             "status": "running", "start": now, "end": None, "resumed": now}
    elif event == "SubagentStop":
        sid = str(data.get("agent_id") or data.get("subagent_id") or data.get("id") or "")
        kind = str(data.get("agent_type") or data.get("subagent_type") or "")
        own = waits_on_own_work(sid, data) if sid in subs and agent == "claude" else []
        if own:
            # Turn ended with its own background work still running: it resumes when that
            # reports, so it is not done.
            subs[sid].update(status="running", end=None, waiting=now, waiting_on=own)
        elif sid in subs:
            end_row(subs[sid], now)
        # An end with no recorded start is an internal helper (see SubagentStart): skip it.
    elif agent == "codex" and event == "PostToolUse" and tool.endswith("spawn_agent") and isinstance(tin, dict):
        # Codex reports spawn_agent before SubagentStart: keep its task name for that start.
        pending.append({"desc": tin.get("task_name") or "subagent", "type": "", "t": now})
    elif agent != "claude" and re.search(r"sub_?agent", tool, re.I) and (agent != "agy" or tool == "invoke_subagent"):
        # Tool-shaped subagents: start on Pre, end on Post. Antigravity's invoke_subagent
        # (not manage_subagents, which only checks on the ones running)
        # hands the task off and reports Post at once: it runs until the turn's Stop.
        key = str(data.get("tool_use_id") or data.get("call_id") or (call or {}).get("id") or tool)
        desc = (tin.get("description") or tin.get("task") or tin.get("prompt")
                or tin.get("Role") or tin.get("Prompt")) if isinstance(tin, dict) else None
        if event == "PreToolUse" or (event == "PostToolUse" and agent == "agy"):
            subs[key] = {"name": str(desc or tool)[:80], "type": tool, "status": "running", "start": now, "end": None}
            if agent == "agy":
                state.setdefault("session", conv)
                seen = state.get("convs") or []
                bound = {s.get("conv") for s in subs.values()}
                early = next((c for c in reversed(seen) if c["id"] != conv and c["id"] not in bound and now - c["t"] < 60), None)
                if early:
                    subs[key]["conv"] = early["id"]
                    seen.remove(early)
        elif event == "PostToolUse":
            entry = subs.setdefault(key, {"name": str(desc or tool)[:80], "type": tool, "start": now})
            entry.update(status="done", end=now)
    elif agent == "agy" and event == "PostToolUse" and tool == "manage_subagents" and isinstance(tin, dict):
        # A killed subagent's conversation never reports its Stop: end its row here.
        if decoded(tin.get("Action")) == "kill":
            ids = decoded(tin.get("ConversationIds"))
            ids = {str(i) for i in ids} if isinstance(ids, list) else {str(ids)}
            for s in subs.values():
                if s.get("conv") in ids and s.get("status") == "running":
                    s.update(status="done", end=now)
    # Files a subagent changed. Claude and Codex tag a subagent's own tool calls with its
    # agent_id; Antigravity's come from the subagent's conversation.
    if event == "PostToolUse" and isinstance(tin, dict):
        if agent == "claude" and tool in EDIT_TOOLS:
            add_file(subs.get(str(data.get("agent_id") or "")), tin.get("file_path") or tin.get("notebook_path"), cwd)
        elif agent == "codex" and tool == "apply_patch":
            entry = subs.get(str(data.get("agent_id") or ""))
            patch = tin.get("command") or tin.get("patch") or tin.get("input") or ""
            for changed in PATCH_FILE.findall(patch if isinstance(patch, str) else text_of(patch)):
                add_file(entry, changed.strip(), cwd)
        elif agent == "agy" and tool in AGY_EDIT_TOOLS:
            add_file(owner, tin.get("Path") or tin.get("TargetFile") or tin.get("AbsolutePath") or tin.get("FilePath"), cwd)
    if event == "Stop" and agent != "claude":
        if owner:
            # An Antigravity subagent's own conversation ended: so has it.
            if owner.get("status") == "running":
                owner.update(status="done", end=now)
        else:
            # No reliable SubagentStop otherwise: a finished turn ends its subagents, except
            # Antigravity ones running in a conversation of their own, which end with it.
            for s in subs.values():
                if s.get("status") == "running" and not s.get("conv"):
                    s.update(status="done", end=now)

    if agent == "claude" and session and session == state.get("session"):
        reconcile_claude(subs, data.get("transcript_path"), now)
        if event in ("Stop", "SubagentStop"):
            sweep_claude(subs, event, data, now)

    pending[:] = [p for p in pending if now - p.get("t", 0) < 120]
    for sid in [k for k, s in subs.items()
                if (s.get("status") == "done" and now - (s.get("end") or now) > KEEP_DONE)
                or (s.get("status") == "running"
                    and now - max(s.get("start") or now, s.get("resumed") or 0) > KEEP_RUNNING)]:
        del subs[sid]

    # --- worktrees ---------------------------------------------------------
    text = text_of(tin) + " " + tool
    if event == "PostToolUse" and tool not in EDIT_TOOLS and re.search(r"worktree", text, re.I):
        for top, branch, repo in new_worktrees(text, cwd):
            wts.setdefault(top, {"since": now}).update(branch=branch, repo=repo)
    if cwd and cwd != state.get("cwd"):
        state["cwd"] = cwd
        info = linked_worktree(cwd)
        if info:
            top, branch, repo = info
            wts.setdefault(top, {"since": now}).update(branch=branch, repo=repo)
    if event == "PostToolUse" and tool not in EDIT_TOOLS and re.search(r"\bgit\b.*\b(checkout|switch|branch)\b", text):
        for top, w in wts.items():
            b = git(top, "branch", "--show-current")
            if b:
                w["branch"] = b
    for top in [t for t in wts if not os.path.isdir(t)]:
        del wts[top]


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
