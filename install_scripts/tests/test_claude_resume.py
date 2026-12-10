"""claude-resume --only: which terminal gets typed into, and which is left alone.

`hc` is a fake on a PATH that does not contain the real one, so no real terminal is read or typed into.

    python3 -m unittest discover -s install_scripts/tests
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "config/dot_local/scripts/claude-resume"

FAKE_HC = f"""#!{sys.executable}
import json, os, sys
from pathlib import Path

root = Path(os.environ["FAKE_HC_DIR"])
world = json.loads((root / "world.json").read_text())
args = sys.argv[1:]
with (root / "calls.jsonl").open("a") as log:
    log.write(json.dumps(args) + "\\n")
terms = {{t["address"]: t for t in world["terminals"]}}
if args[:2] == ["ls", "--json"]:
    print(json.dumps(world))
elif args[0] == "read":
    print(terms[args[1]]["screen"])
elif args[:2] == ["get", "--json"]:
    t = terms[args[2]]
    print(json.dumps({{"status": {{"state": t.get("status_at_send", t["status"])}}}}))
elif args[:2] == ["send", "--json"]:
    print("{{}}")
else:
    sys.exit(f"fake hc: unexpected {{args}}")
"""

RULE = "─" * 40
EMPTY = f"{RULE}\n❯ \n{RULE}"
DRAFT = f"{RULE}\n❯ half a thought\n{RULE}"
MENU = "Do you want to proceed?\n 1. Yes\n 2. No"


def term(address, status="idle", screen=EMPTY, agent="claude-code", **extra):
    return {"address": address, "state": "live", "agent": agent, "status": status, "screen": screen,
            "where": f"space of {address}", **extra}


class OnlyTargeting(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        fake = self.root / "bin/hc"
        fake.parent.mkdir()
        fake.write_text(FAKE_HC)
        fake.chmod(0o755)

    def resume(self, terminals, *args, machines=(("box", "connected"),)):
        world = {"machines": [{"name": n, "state": s} for n, s in machines], "terminals": terminals}
        (self.root / "world.json").write_text(json.dumps(world))
        env = {"PATH": str(self.root / "bin"), "HOME": str(self.root), "FAKE_HC_DIR": str(self.root),
               "HC_TERMINAL_ID": "t99"}
        r = subprocess.run([sys.executable, str(SCRIPT), "--json", *args], capture_output=True, text=True,
                           env=env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def calls(self, verb):
        log = (self.root / "calls.jsonl").read_text().splitlines()
        return [c for c in map(json.loads, log) if c[0] == verb]

    def sent_to(self):
        return [c[-2] for c in self.calls("send")]

    def test_local_address_sends_to_that_terminal_only(self):
        out = self.resume([term("t7"), term("t8"), term("box/t7")], "--only", "t7")
        self.assertEqual(self.sent_to(), ["t7"])
        self.assertEqual([t["address"] for t in out["targets"]], ["t7"])
        self.assertEqual(self.calls("send")[0], ["send", "--json", "--if", "idle", "t7", "continue"])

    def test_remote_address_sends_to_that_machine_only(self):
        out = self.resume([term("t7"), term("box/t7"), term("box/t8")], "--only", "box/t7")
        self.assertEqual(self.sent_to(), ["box/t7"])
        self.assertEqual(out["targets"][0]["host"], "box")

    def test_remote_address_with_matching_host(self):
        # What the herdr row button passes.
        self.resume([term("t7"), term("box/t7")], "--host", "box", "--only", "box/t7")
        self.assertEqual(self.sent_to(), ["box/t7"])

    def test_done_is_sent_without_the_idle_guard(self):
        self.resume([term("t7", status="done")], "--only", "t7")
        self.assertEqual(self.calls("send"), [["send", "--json", "t7", "continue"]])

    def test_never_forces(self):
        self.resume([term("t7")], "--only", "t7")
        self.assertNotIn("--force", self.calls("send")[0])

    def test_skipped_targets_say_why_and_are_not_typed_into(self):
        cases = {
            "working": (term("box/t7", status="working"), "working"),
            "blocked": (term("box/t7", status="blocked"), "blocked"),
            "draft": (term("box/t7", screen=DRAFT), "prompt holds unsent text"),
            "menu": (term("box/t7", screen=MENU), "no prompt on screen"),
            "busy by send time": (term("box/t7", status_at_send="working"), "working by the time of sending"),
        }
        for name, (target, reason) in cases.items():
            with self.subTest(name):
                (self.root / "calls.jsonl").unlink(missing_ok=True)
                out = self.resume([target, term("t1")], "--only", "box/t7")
                self.assertEqual(self.sent_to(), [])
                self.assertEqual(out["targets"], [])
                self.assertEqual([(t["address"], t["reason"]) for t in out["skipped"]], [("box/t7", reason)])

    def test_not_claude_or_gone_matches_nothing(self):
        for name, terminals in {"other agent": [term("t7", agent="codex"), term("t8")], "gone": [term("t8")]}.items():
            with self.subTest(name):
                (self.root / "calls.jsonl").unlink(missing_ok=True)
                out = self.resume(terminals, "--only", "t7")
                self.assertEqual((out["targets"], out["skipped"], out["failed"]), ([], [], []))
                self.assertEqual(self.sent_to(), [])

    def test_disconnected_machine_is_reported(self):
        out = self.resume([], "--host", "box", "--only", "box/t7", machines=[("box", "asleep")])
        self.assertEqual(out["unreachable"], ["box"])

    def test_dry_run_sends_nothing(self):
        out = self.resume([term("t7")], "--only", "t7", "--dry-run")
        self.assertEqual([t["address"] for t in out["targets"]], ["t7"])
        self.assertEqual(self.calls("send"), [])


if __name__ == "__main__":
    unittest.main()
