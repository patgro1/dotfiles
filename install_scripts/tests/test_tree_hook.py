#!/usr/bin/env python3
"""Reproduction tests for config/claude/hooks/tree-hook.py (spaces-tree subagent rows).

Runs the hook as Claude Code does (JSON on stdin, HC_TERMINAL_ID set) against a scratch
HOME, so ~/.local/state/spaces-tree is never touched.
    python3 install_scripts/tests/test_tree_hook.py [path/to/tree-hook.py]
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "../../config/claude/hooks/tree-hook.py")
SESSION = "11111111-2222-3333-4444-555555555555"


class Env:
    def __init__(self):
        self.home = tempfile.mkdtemp(prefix="tree-hook-test-")
        self.proj = os.path.join(self.home, ".claude/projects/-scratch")
        self.transcript = os.path.join(self.proj, SESSION + ".jsonl")
        self.subdir = os.path.join(self.proj, SESSION, "subagents")
        os.makedirs(self.subdir)
        open(self.transcript, "w").close()
        self.state = os.path.join(self.home, ".local/state/spaces-tree/tT.json")

    def fire(self, event, **kw):
        data = {"hook_event_name": event, "session_id": SESSION, "transcript_path": self.transcript,
                "cwd": self.home, **kw}
        env = dict(os.environ, HOME=self.home, HC_TERMINAL_ID="tT")
        subprocess.run([sys.executable, HOOK, "claude"], input=json.dumps(data), text=True,
                       env=env, check=True, timeout=10)

    def subs(self):
        with open(self.state) as f:
            return json.load(f)["subagents"]

    def meta(self, aid, desc, call, finished, age=0):
        """What Claude Code writes under <session>/subagents/ for a background agent."""
        m = {"agentType": "general-purpose", "description": desc, "toolUseId": call}
        if finished:
            m["finished"] = True
        for name, body in ((f"agent-{aid}.meta.json", json.dumps(m)), (f"agent-{aid}.jsonl", "{}\n")):
            p = os.path.join(self.subdir, name)
            with open(p, "w") as f:
                f.write(body)
            t = time.time() - age
            os.utime(p, (t, t))


def launch(env, call, aid, desc):
    tin = {"description": desc, "subagent_type": "general-purpose", "prompt": "x", "run_in_background": True}
    env.fire("PreToolUse", tool_name="Agent", tool_use_id=call, tool_input=tin)
    env.fire("PostToolUse", tool_name="Agent", tool_use_id=call, tool_input=tin,
             tool_response={"status": "async_launched", "agentId": aid})
    env.fire("SubagentStart", agent_id=aid, agent_type="general-purpose")


def test_concurrent_launches():
    """Many parallel Agent calls in one message: hook invocations overlap. No row may be lost."""
    env = Env()
    env.fire("SessionStart", source="startup")
    n = 24
    with ThreadPoolExecutor(n) as ex:
        list(ex.map(lambda i: launch(env, f"toolu_{i:02d}", f"a{i:02d}", f"job {i}"), range(n)))
    subs = env.subs()
    running = {k for k, s in subs.items() if s["status"] == "running"}
    assert len(running) == n, f"expected {n} running rows, got {len(running)}: {sorted(subs)}"


def test_resumed_subagent_shows_running():
    """The case found live: #7 handed back (SubagentStop), the lead SendMessage'd it, it ran on.
    Claude Code fires SubagentStart again with the same agent_id (probed on 2.1.341)."""
    env = Env()
    env.fire("SessionStart", source="startup")
    launch(env, "toolu_7", "abbf", "Area cut #7")
    env.fire("SubagentStop", agent_id="abbf", agent_type="general-purpose")
    assert env.subs()["abbf"]["status"] == "done"
    env.meta("abbf", "Area cut #7", "toolu_7", finished=True)  # meta not yet rewritten: guard the race
    env.fire("SubagentStart", agent_id="abbf", agent_type="general-purpose")
    s = env.subs().get("abbf")
    assert s and s["status"] == "running", f"resumed subagent not running: {s}"
    env.fire("SubagentStop", agent_id="abbf", agent_type="general-purpose")
    assert env.subs()["abbf"]["status"] == "done"


def test_missing_row_self_heals_from_transcripts():
    """A running subagent the state lost (e.g. pruned 15 min after its first stop) comes back on
    the next hook event, from <session>/subagents/*.meta.json + a still-growing jsonl."""
    env = Env()
    env.fire("SessionStart", source="startup")
    env.meta("abbf", "Area cut #7", "toolu_7", finished=False)
    env.meta("old1", "Long dead", "toolu_x", finished=False, age=3 * 3600)  # crashed, never finished
    env.meta("fin1", "Finished one", "toolu_y", finished=True)
    launch(env, "toolu_11", "a75b", "Area cut #11")
    subs = env.subs()
    assert subs.get("abbf", {}).get("status") == "running", f"#7 not healed: {subs}"
    assert subs["abbf"]["name"] == "Area cut #7"
    assert "old1" not in subs and "fin1" not in subs, sorted(subs)


def test_stop_before_finished_meta_stays_done():
    """Claude Code fires SubagentStop ~0.2 s before it rewrites the meta with "finished" (and
    the jsonl gets a last write then too). An event in that window must not revive the row."""
    env = Env()
    env.fire("SessionStart", source="startup")
    env.meta("a351", "Area cut #6", "toolu_6", finished=False, age=5)  # written at launch
    launch(env, "toolu_6", "a351", "Area cut #6")
    env.fire("SubagentStop", agent_id="a351", agent_type="general-purpose")
    time.sleep(1.2)
    with open(os.path.join(env.subdir, "agent-a351.jsonl"), "a") as f:
        f.write("{}\n")  # last transcript write after the stop
    launch(env, "toolu_11", "a75b", "Area cut #11")
    assert env.subs()["a351"]["status"] == "done", env.subs()["a351"]


def test_resume_after_prune_shows_running():
    """Second live case: a subagent ended its turn while its own background work ran, its done row
    was pruned 15 min later, then it resumed on its own. Claude Code fires SubagentStart for an id
    the state no longer has, with no Agent call behind it, and the meta still says finished."""
    env = Env()
    env.fire("SessionStart", source="startup")
    env.meta("a52b", "Bench stats", "toolu_v", finished=True, age=1800)
    env.fire("SubagentStart", agent_id="a52b", agent_type="general-purpose")
    s = env.subs().get("a52b")
    assert s and s["status"] == "running" and s["name"] == "Bench stats", f"resume after prune: {s}"


def test_waiting_on_own_background_work_stays_running():
    """SubagentStop while the agent's own background shell still runs (probed on 2.1.341): it will
    resume when that work reports, so its row stays running. background_tasks is session-wide, so
    only tasks named in the agent's own transcript count."""
    env = Env()
    env.fire("SessionStart", source="startup")
    env.meta("aA", "bg probe A", "toolu_A", finished=False)
    env.meta("aB", "plain probe B", "toolu_B", finished=False)
    launch(env, "toolu_A", "aA", "bg probe A")
    launch(env, "toolu_B", "aB", "plain probe B")
    with open(os.path.join(env.subdir, "agent-aA.jsonl"), "a") as f:
        f.write(json.dumps({"content": "Command running in background with ID: bwyd9mby1."}) + "\n")
    tasks = [{"id": "b004vms9s", "type": "shell", "status": "running"},  # the parent's own shell
             {"id": "aA", "type": "subagent", "status": "running"},
             {"id": "aB", "type": "subagent", "status": "running"},
             {"id": "bwyd9mby1", "type": "shell", "status": "running"}]  # A's shell
    for aid in ("aA", "aB"):
        env.fire("SubagentStop", agent_id=aid, agent_type="general-purpose", background_tasks=tasks,
                 agent_transcript_path=os.path.join(env.subdir, f"agent-{aid}.jsonl"))
    time.sleep(0.05)
    env.meta("aA", "bg probe A", "toolu_A", finished=True)  # Claude Code writes this after the stop
    env.meta("aB", "plain probe B", "toolu_B", finished=True)
    launch(env, "toolu_C", "aC", "another")
    subs = env.subs()
    assert subs["aA"]["status"] == "running", f"A waits on its shell: {subs['aA']}"
    assert subs["aB"]["status"] == "done", f"B finished: {subs['aB']}"
    env.fire("SubagentStart", agent_id="aA", agent_type="general-purpose")
    env.fire("SubagentStop", agent_id="aA", agent_type="general-purpose", background_tasks=tasks[:1],
             agent_transcript_path=os.path.join(env.subdir, "agent-aA.jsonl"))
    assert env.subs()["aA"]["status"] == "done", env.subs()["aA"]


def test_lost_stop_self_heals():
    """A running row whose SubagentStop was missed ends once its meta says finished."""
    env = Env()
    env.fire("SessionStart", source="startup")
    launch(env, "toolu_6", "a351", "Area cut #6")
    time.sleep(0.05)
    env.meta("a351", "Area cut #6", "toolu_6", finished=True)
    launch(env, "toolu_11", "a75b", "Area cut #11")
    assert env.subs()["a351"]["status"] == "done"
    assert env.subs()["a75b"]["status"] == "running"


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print(f"PASS {name}")
            except AssertionError as e:
                failed += 1
                print(f"FAIL {name}: {e}")
    sys.exit(1 if failed else 0)
