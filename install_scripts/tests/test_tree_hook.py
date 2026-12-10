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


def stop(env, *running):
    """The main agent's turn ends; Claude Code lists what is still in flight."""
    tasks = [{"id": i, "type": "subagent", "status": "running"} for i in running]
    env.fire("Stop", background_tasks=tasks)


def old_rows(env):
    """Age every row past the grace period a sweep gives a fresh one."""
    with open(env.state) as f:
        state = json.load(f)
    for s in state["subagents"].values():
        s["start"] -= 3600
        if s.get("resumed"):
            s["resumed"] -= 3600
    with open(env.state, "w") as f:
        json.dump(state, f)


def test_task_stop_ends_row():
    """Seen live: TaskStop answered "Successfully stopped task", no SubagentStop followed and
    the meta never got "finished". The row ran for hours."""
    env = Env()
    env.fire("SessionStart", source="startup")
    env.meta("ab10", "Resume button", "toolu_r", finished=False)
    launch(env, "toolu_r", "ab10", "Resume button")
    env.fire("PostToolUse", tool_name="TaskStop", tool_input={"task_id": "ab10"},
             tool_response={"task_id": "ab10", "task_type": "local_agent"})
    assert env.subs()["ab10"]["status"] == "done", env.subs()["ab10"]


def test_failed_task_stop_ends_row():
    """"No task found with ID": the agent says it is gone, so is the row."""
    env = Env()
    env.fire("SessionStart", source="startup")
    launch(env, "toolu_r", "ac39", "axil2reg")
    env.fire("PostToolUseFailure", tool_name="TaskStop", tool_input={"task_id": "ac39"}, error="No task found")
    assert env.subs()["ac39"]["status"] == "done", env.subs()["ac39"]


def test_forked_or_resumed_session_ends_rows():
    """Seen live: subagents died on a login error, the session was forked, and their rows came
    along. The new session has no files for them and SendMessage says "No transcript found"."""
    for source in ("fork", "resume"):
        env = Env()
        env.fire("SessionStart", source="startup")
        launch(env, "toolu_11", "a75b", "Area cut #11")
        env.fire("SessionStart", source=source, session_id="99999999-0000-0000-0000-000000000000")
        assert env.subs()["a75b"]["status"] == "done", (source, env.subs()["a75b"])


def test_compaction_keeps_rows_running():
    env = Env()
    env.fire("SessionStart", source="startup")
    launch(env, "toolu_11", "a75b", "Area cut #11")
    env.fire("SessionStart", source="compact")
    assert env.subs()["a75b"]["status"] == "running"


def test_turn_end_ends_rows_claude_no_longer_lists():
    """Whatever swallowed the stop: a row that is not in the Stop event's background_tasks and
    whose transcript is quiet (or missing) is over. A listed or still writing one is not."""
    env = Env()
    env.fire("SessionStart", source="startup")
    for aid, age in (("dead", 600), ("busy", 600), ("writing", 0)):
        env.meta(aid, aid, f"toolu_{aid}", finished=False, age=age)
        launch(env, f"toolu_{aid}", aid, aid)
    launch(env, "toolu_gone", "gone", "no files")
    old_rows(env)
    stop(env, "busy")
    got = {k: s["status"] for k, s in env.subs().items()}
    assert got == {"dead": "done", "busy": "running", "writing": "running", "gone": "done"}, got


def test_turn_end_spares_a_just_launched_row():
    env = Env()
    env.fire("SessionStart", source="startup")
    launch(env, "toolu_1", "new1", "just launched")
    stop(env)
    assert env.subs()["new1"]["status"] == "running"


def test_rejected_launch_is_dropped_at_turn_end():
    """Seen live: the user rejected an Agent call. PreToolUse fired, nothing else ever did."""
    env = Env()
    env.fire("SessionStart", source="startup")
    env.fire("PreToolUse", tool_name="Agent", tool_use_id="toolu_01WH",
             tool_input={"description": "R-011 fix", "subagent_type": "general-purpose"})
    assert "toolu_01WH" in env.subs()
    stop(env)
    assert env.subs() == {}, env.subs()


def test_out_of_order_start_leaves_no_ghost():
    """Seen live: with two calls pending, SubagentStart took the other call's name and left its
    own call-id row running for ever."""
    for with_meta in (True, False):
        env = Env()
        env.fire("SessionStart", source="startup")
        first = {"description": "R-010 fix", "subagent_type": "general-purpose"}
        second = {"description": "Bump fdk", "subagent_type": "general-purpose"}
        env.fire("PreToolUse", tool_name="Agent", tool_use_id="toolu_A", tool_input=first)
        env.fire("PreToolUse", tool_name="Agent", tool_use_id="toolu_B", tool_input=second)
        if with_meta:
            env.meta("a6ab", "Bump fdk", "toolu_B", finished=False)
        env.fire("SubagentStart", agent_id="a6ab", agent_type="general-purpose")  # B's agent
        env.fire("PostToolUse", tool_name="Agent", tool_use_id="toolu_B", tool_input=second,
                 tool_response={"status": "async_launched", "agentId": "a6ab"})
        env.fire("SubagentStop", agent_id="a6ab", agent_type="general-purpose")
        subs = env.subs()
        assert subs["a6ab"]["name"] == "Bump fdk" and subs["a6ab"]["status"] == "done", (with_meta, subs)
        assert "toolu_B" not in subs, (with_meta, subs)
        stop(env)
        running = [k for k, s in env.subs().items() if s["status"] == "running"]
        assert not running, (with_meta, running)


def test_waiting_ends_when_its_background_work_is_gone():
    """A subagent waiting on its own shell stays running while the shell is listed. Once the
    shell is gone (killed, or its report never resumed the agent) the row ends."""
    for how in ("turn end", "TaskStop"):
        env = Env()
        env.fire("SessionStart", source="startup")
        env.meta("aA", "bg probe", "toolu_A", finished=True)
        launch(env, "toolu_A", "aA", "bg probe")
        log = os.path.join(env.subdir, "agent-aA.jsonl")
        with open(log, "a") as f:
            f.write(json.dumps({"toolUseResult": {"backgroundTaskId": "bshell1"}}) + "\n")
        shell = [{"id": "bshell1", "type": "shell", "status": "running"}]
        env.fire("SubagentStop", agent_id="aA", agent_type="general-purpose", background_tasks=shell,
                 agent_transcript_path=log)
        env.fire("Stop", background_tasks=shell)
        assert env.subs()["aA"]["status"] == "running", env.subs()["aA"]
        if how == "TaskStop":
            env.fire("PostToolUse", tool_name="TaskStop", tool_input={"task_id": "bshell1"}, tool_response={})
        else:
            env.fire("Stop", background_tasks=[])
        assert env.subs()["aA"]["status"] == "done", (how, env.subs()["aA"])


def test_waiting_row_from_the_previous_hook_ends():
    """State written before this change has "waiting" but no list of what it waits for."""
    env = Env()
    env.fire("SessionStart", source="startup")
    launch(env, "toolu_A", "a5ae", "Questa override")
    with open(env.state) as f:
        state = json.load(f)
    state["subagents"]["a5ae"]["waiting"] = time.time() - 3600
    with open(env.state, "w") as f:
        json.dump(state, f)
    stop(env)
    assert env.subs()["a5ae"]["status"] == "done", env.subs()["a5ae"]


def test_only_mentioning_a_task_is_not_waiting_on_it():
    """A transcript that merely names a sibling's shell (ps output, a message) did not start it."""
    env = Env()
    env.fire("SessionStart", source="startup")
    env.meta("aA", "reader", "toolu_A", finished=False)
    launch(env, "toolu_A", "aA", "reader")
    log = os.path.join(env.subdir, "agent-aA.jsonl")
    with open(log, "a") as f:
        f.write(json.dumps({"content": "the lead's shell bother1 is still going"}) + "\n")
    env.fire("SubagentStop", agent_id="aA", agent_type="general-purpose", agent_transcript_path=log,
             background_tasks=[{"id": "bother1", "type": "shell", "status": "running"}])
    assert env.subs()["aA"]["status"] == "done", env.subs()["aA"]


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print(f"PASS {name}")
            except Exception as e:
                failed += 1
                print(f"FAIL {name}: {e}")
    sys.exit(1 if failed else 0)
