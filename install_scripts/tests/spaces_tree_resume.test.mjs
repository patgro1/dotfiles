// spaces-tree's resume.js (the ▶ on an agent row and the ▶ N on a machine header), with herdr stubbed:
// nothing is executed, exec() only records what would have run.
//
//   node --test install_scripts/tests/spaces_tree_resume.test.mjs
import { test, after } from "node:test";
import assert from "node:assert/strict";
import * as fs from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const SOURCE = new URL("../../config/dot_config/herdr-app/mods/spaces-tree/resume.js", import.meta.url);
const HERDR = ["home", "exec", "notify", "openOverlay", "nextCommand", "checking"];

const dir = await fs.mkdtemp(join(tmpdir(), "spaces-tree-resume-test-"));
const pkg = join(dir, "node_modules", "herdr");
await fs.mkdir(pkg, { recursive: true });
await fs.writeFile(join(pkg, "package.json"), JSON.stringify({ type: "module", exports: "./index.js" }));
await fs.writeFile(join(pkg, "index.js"),
  HERDR.map((n) => `export const ${n} = (...a) => globalThis.herdrStub.${n}?.(...a);`).join("\n"));
await fs.copyFile(SOURCE, join(dir, "resume.mjs"));
const { resumable, hostOf, resumeOne, askHost, listen } = await import(pathToFileURL(join(dir, "resume.mjs")));
after(() => fs.rm(dir, { recursive: true, force: true }));

const report = (over = {}) => ({ text: "continue", targets: [], skipped: [], failed: [], unreachable: [], ...over });
const settle = () => new Promise((r) => setTimeout(r, 20));

// A fresh herdr: what ran, what was shown. `result` may be a promise, to hold a send open.
function stub(result = report(), commands = []) {
  const seen = { ran: [], toasts: [], dialogs: [] };
  const queue = [...commands];
  globalThis.herdrStub = {
    home: () => "/nowhere",
    checking: () => false,
    nextCommand: () => (queue.length ? Promise.resolve(queue.shift()) : new Promise(() => {})),
    exec: async (program, args) => {
      assert.equal(program, "/nowhere/.local/scripts/claude-resume");
      seen.ran.push(args);
      return { code: 0, stdout: JSON.stringify(await result), stderr: "" };
    },
    notify: (n) => seen.toasts.push(n),
    openOverlay: (o) => seen.dialogs.push(o),
  };
  return seen;
}
const held = () => {
  let release;
  const promise = new Promise((r) => { release = r; });
  return { promise, release: () => release(report()) };
};
const cx = { spawn: (f) => void f(cx) };

test("a button is only for a live, idle or done Claude Code terminal", () => {
  const ok = { state: "live", agent: "claude-code", status: "idle" };
  assert.ok(resumable(ok));
  assert.ok(resumable({ ...ok, status: "done" }));
  assert.ok(resumable({ state: "live", report: { app: "claude-code" }, status: "idle" }));
  for (const over of [{ status: "working" }, { status: "blocked" }, { status: undefined }, { agent: "codex" }, { state: "exited" }]) {
    assert.ok(!resumable({ ...ok, ...over }), JSON.stringify(over));
  }
});

test("an address names its machine", () => {
  assert.equal(hostOf("t7"), "local");
  assert.equal(hostOf("my-box.lan/t12"), "my-box.lan");
});

test("row, local: sends to that terminal only, no dialog", async () => {
  const seen = stub(report({ targets: [{ address: "t7", where: "api" }] }));
  await resumeOne("t7");
  assert.deepEqual(seen.ran, [["--json", "--host", "local", "--only", "t7"]]);
  assert.equal(seen.dialogs.length, 0);
  assert.equal(seen.toasts[0].title, 'Sent "continue" to api');
  assert.equal(seen.toasts[0].level, "success");
});

test("row, remote: scoped to its machine", async () => {
  const seen = stub();
  await resumeOne("box/t12");
  assert.deepEqual(seen.ran, [["--json", "--host", "box", "--only", "box/t12"]]);
});

test("row: a skipped target says why", async () => {
  const seen = stub(report({ skipped: [{ address: "t7", where: "api", reason: "prompt holds unsent text" }] }));
  await resumeOne("t7");
  assert.equal(seen.toasts[0].title, "Not resumed: api");
  assert.match(seen.toasts[0].body, /prompt holds unsent text/);
});

test("row: a failed send says why", async () => {
  const seen = stub(report({ failed: [{ address: "t7", where: "api", reason: "hc timed out" }] }));
  await resumeOne("t7");
  assert.equal(seen.toasts[0].level, "error");
  assert.match(seen.toasts[0].body, /hc timed out/);
});

test("row: nothing matched, gone or its machine not connected", async () => {
  let seen = stub();
  await resumeOne("t7");
  assert.match(seen.toasts[0].body, /no live Claude agent/);
  seen = stub(report({ unreachable: ["box"] }));
  await resumeOne("box/t7");
  assert.match(seen.toasts[0].body, /box is not connected/);
});

test("row: a broken script is reported, and the row works again afterwards", async () => {
  const seen = stub();
  globalThis.herdrStub.exec = async () => ({ code: 1, stdout: "", stderr: "claude-resume: hc ls failed" });
  await resumeOne("t7");
  await resumeOne("t7");
  assert.deepEqual(seen.toasts.map((n) => n.body), ["claude-resume: hc ls failed", "claude-resume: hc ls failed"]);
});

test("row: a second click while sending does not send twice, another row is not held up", async () => {
  const slow = held();
  const seen = stub(slow.promise);
  const sends = [resumeOne("t7"), resumeOne("t7"), resumeOne("t8")];
  assert.equal(seen.ran.length, 2);
  assert.match(seen.toasts[0].title, /Already/);
  slow.release();
  await Promise.all(sends);
});

test("machine: asks first, and the dialog's command is that machine's send", async () => {
  const seen = stub(report({ targets: [{ address: "box/t1", where: "api" }, { address: "box/t2", where: "web" }],
    skipped: [{ address: "box/t3", reason: "blocked" }] }));
  await askHost("box");
  assert.deepEqual(seen.ran, [["--json", "--dry-run", "--host", "box"]]);
  const { props } = seen.dialogs[0];
  assert.equal(props.title, "Resume 2 Claude agents on box?");
  assert.match(props.detail, /api, web.*1 left alone \(blocked\)/);
  assert.equal(props.command.name, "spaces-tree.resume-send@box");
});

test("machine: nobody to send to is a toast, not a dialog", async () => {
  const seen = stub(report({ skipped: [{ address: "t3", reason: "prompt holds unsent text" }] }));
  await askHost("local");
  assert.equal(seen.dialogs.length, 0);
  assert.match(seen.toasts[0].body, /prompt holds unsent text/);
});

test("confirmed: sends to that machine", async () => {
  const seen = stub(report({ targets: [{ address: "box/t1", where: "api" }] }), ["resume-send@box"]);
  listen(cx);
  await settle();
  assert.deepEqual(seen.ran, [["--json", "--host", "box"]]);
  assert.equal(seen.toasts[0].title, 'Sent "continue" to 1 Claude agent');
});

test("confirmed: a row of that machine waits its turn, other machines do not", async () => {
  const slow = held();
  const seen = stub(slow.promise, ["resume-send@box"]);
  listen(cx);
  await settle();
  const sends = [resumeOne("box/t1"), resumeOne("t1")];
  assert.deepEqual(seen.ran.map((a) => a.at(-1)), ["box", "t1"]);
  slow.release();
  await Promise.all(sends);
});

test("there is no command that sends to every machine", async () => {
  const seen = stub(report(), ["resume-send@all", "resume-send", "resume-send@--force", "resume", "at-reset", "focus"]);
  listen(cx);
  await settle();
  assert.deepEqual(seen.ran, []);
});

test("a mod check does not wait for commands", () => {
  stub();
  globalThis.herdrStub.checking = () => true;
  listen({ spawn: () => assert.fail("spawned during check") });
});
