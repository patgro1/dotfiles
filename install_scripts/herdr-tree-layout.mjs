// Derive a spaces-tree variant of a herdr-app layout (e.g. mikedepo/herdr-setup's my-main).
// Two edits, nothing else: the sidebar block "spaces" shows the spaces-tree mod instead of the
// shipped "spaces", and the "panel-body" stack gains a "tree-changes" child (spaces-tree opens it
// with layout.select {stack:"panel-body", child:"tree-changes"} + layout.show {id:"panel"}).
// If the source layout's saved clicks (layouts/.state/<name>.json) hold a theme pick, it is put
// on the new layout's root, so the variant starts with the same theme (Herdr's .state files are
// not to be edited by hand). Requires the spaces-tree and tree-changes mods to be installed.
// See docs/herdr-spaces-tree.md.
//
//   H=~/.config/herdr-app
//   node herdr-tree-layout.mjs $H/layouts/my-main.json $H/layouts/my-main-tree.json \
//        $H/layouts/.state/my-main.json
//   herdr-app do layout.switch '{"name":"my-main-tree"}'
import { existsSync, readFileSync, writeFileSync } from "node:fs";

const [src, out, state] = process.argv.slice(2);
if (!src || !out) {
  process.stderr.write("usage: node herdr-tree-layout.mjs <layout.json> <out.json> [<.state/layout.json>]\n");
  process.exit(2);
}
const read = (f) => JSON.parse(readFileSync(f, "utf8").replace(/^﻿/, ""));
const root = read(src);
const find = (n, id) => (n.id === id ? n : (n.children ?? []).map((c) => find(c, id)).find(Boolean));

const spaces = find(root, "spaces");
const stack = find(root, "panel-body");
if (spaces?.content?.mod !== "spaces" || stack?.type !== "stack" || !find(root, "panel")) {
  process.stderr.write(`${src}: no "spaces" block with mod spaces, "panel-body" stack or "panel": not patched\n`);
  process.exit(1);
}
spaces.content = { mod: "spaces-tree" };
if (!find(root, "tree-changes")) {
  stack.children.push({ id: "tree-changes", type: "block", content: { mod: "tree-changes" } });
}
if (state && existsSync(state) && root.theme === undefined) {
  const pick = read(state).theme;
  if (pick) root.theme = pick;
}
writeFileSync(out, JSON.stringify(root, null, 2) + "\n");
