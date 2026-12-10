// The x on a "running" subagent row (patches/spaces-tree-dismiss-running.patch). spaces-tree is third party and
// not in this repo, so this patches a copy of the installed main.js and runs its subsOf/hideSub with the UI stubbed.
//
//   node --test install_scripts/tests/spaces_tree_dismiss.test.mjs
//   SPACES_TREE_MAIN=/path/to/mods/spaces-tree/main.js node --test ...   # another copy, patched or not
import { test, after } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import * as fs from "node:fs/promises";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const MAIN = process.env.SPACES_TREE_MAIN ?? join(homedir(), ".config/herdr-app/mods/spaces-tree/main.js");
const PATCH = fileURLToPath(new URL("../patches/spaces-tree-dismiss-running.patch", import.meta.url));
const TIP = "Hide this row (does not stop the subagent)";
const skip = existsSync(MAIN) ? false : `no spaces-tree at ${MAIN}`;

let source = "";
if (!skip) {
  const dir = await fs.mkdtemp(join(tmpdir(), "spaces-tree-dismiss-test-"));
  after(() => fs.rm(dir, { recursive: true, force: true }));
  const copy = join(dir, "mods/spaces-tree/main.js");
  await fs.mkdir(join(dir, "mods/spaces-tree"), { recursive: true });
  await fs.copyFile(MAIN, copy);
  if (!(await fs.readFile(copy, "utf8")).includes(TIP)) execFileSync("patch", ["-p1", "-s", "-d", dir, "-i", PATCH]);
  source = await fs.readFile(copy, "utf8");
}

// A class method's text: from its signature to the closing brace at method indentation.
function method(name) {
  const from = source.search(new RegExp(`^  ${name}\\(.*\\{$`, "m"));
  assert.ok(from >= 0, `no ${name}() in main.js`);
  return source.slice(from, source.indexOf("\n  }\n", from) + 4);
}

const storage = new Map();
const element = new Proxy({}, { get: () => () => element });
function view() {
  const globals = {
    div: () => element, svg: () => element, run: () => {}, spaces: () => [],
    localStorage: { getItem: (k) => storage.get(k) ?? null, setItem: (k, v) => storage.set(k, v) },
    HIDDEN_KEY: "spaces-tree.hidden", SHOW_DONE_MS: 10 * 60 * 1000,
  };
  const methods = new Function(...Object.keys(globals), `return { ${method("subsOf")}, ${method("hideSub")} };`)(...Object.values(globals));
  return {
    ...methods,
    terms: [],
    bridge: {},
    hidden: new Set(JSON.parse(storage.get("spaces-tree.hidden") ?? "[]")),
    subRow: (_t, row) => row,
    kidButton: (_t, id, icon, tip, action) => ({ id, icon, tip, action }),
    resumeButton: () => [],
  };
}

const pane = { terminal: "t5", pane: "p1" };
const sub = (over = {}) => ({ name: "ghost", type: "general-purpose", status: "running", start: Date.now() / 1000, end: null, ...over });
const rows = (v) => v.subsOf(pane, {}, 0, new Set());
const hide = (row) => row.buttons.find((b) => b.icon === "x");
const cx = { notify: () => {} };

test("a running row has an x that says it stops nothing", { skip }, () => {
  storage.clear();
  const v = view();
  v.bridge.t5 = { agent: "claude", subagents: { a1: sub() } };
  const [row] = rows(v);
  assert.equal(row.right, "running");
  assert.equal(hide(row).tip, TIP);
});

test("a done row keeps its plain Hide", { skip }, () => {
  storage.clear();
  const v = view();
  v.bridge.t5 = { agent: "claude", subagents: { a1: sub({ status: "done", end: Date.now() / 1000 }) } };
  assert.equal(hide(rows(v)[0]).tip, "Hide");
});

test("a hidden running row stays hidden: next hook update, when it finishes, after a restart", { skip }, () => {
  storage.clear();
  const v = view();
  v.bridge.t5 = { agent: "claude", subagents: { a1: sub(), a2: sub({ name: "alive" }) } };
  hide(rows(v).find((r) => r.label === "ghost")).action(cx);
  assert.deepEqual(rows(v).map((r) => r.label), ["alive"]);
  v.bridge.t5 = { agent: "claude", subagents: { a1: sub({ resumed: Date.now() / 1000 }) } };
  assert.deepEqual(rows(v), []);
  v.bridge.t5.subagents.a1 = sub({ status: "done", end: Date.now() / 1000 });
  assert.deepEqual(rows(v), []);
  const restarted = view();
  restarted.bridge.t5 = { agent: "claude", subagents: { a1: sub() } };
  assert.deepEqual(rows(restarted), []);
});
