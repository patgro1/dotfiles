// Resume buttons for spaces-tree: tell an idle Claude Code agent to carry on. Two kinds: the ▶ on an
// agent's row (that one, at once) and the ▶ N on a machine's header (all of that machine's, asks first
// through the confirm mod). ~/.local/scripts/claude-resume does the work and decides who is safe to type
// into; this only calls it and says what happened.
//
// Ours, not upstream's: main.js gets the buttons from install_scripts/patches/spaces-tree-resume-button.patch.
// See docs/herdr-resume.md.
import { exec, home, notify, openOverlay, nextCommand, checking } from "herdr";

const HOST = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/;
const running = new Set(); // sends under way: { host, address }, address null for a whole machine

export const hostOf = (address) => (address.includes("/") ? address.slice(0, address.indexOf("/")) : "local");

// Live Claude Code terminals that are idle (or done: finished, not looked at yet). The script looks
// closer (prompt on screen, no unsent text) before it types.
export const resumable = (x) => x.state === "live" && (x.agent ?? x.report?.app) === "claude-code"
  && (x.status === "idle" || x.status === "done");

const hostName = (h) => (h === "local" ? "this computer" : h);
const plural = (n) => `${n} Claude agent${n === 1 ? "" : "s"}`;
const label = (x) => x.where || x.address;

async function script(args) {
  const r = await exec(`${home()}/.local/scripts/claude-resume`, ["--json", ...args], { timeout: 200000 });
  try {
    return JSON.parse(r.stdout);
  } catch {
    throw new Error((r.stderr || r.stdout || `exit ${r.code}`).trim());
  }
}

const failure = (e) => notify({ title: "Resume failed", body: String(e?.message ?? e), level: "error" });

// One send at a time per terminal, and none beside a send to its whole machine.
async function alone(host, address, work) {
  if ([...running].some((r) => r.host === host && (!r.address || !address || r.address === address))) {
    notify({ title: "Already resuming", body: "A send there is still running.", level: "info" });
    return;
  }
  const mine = { host, address };
  running.add(mine);
  try {
    await work();
  } catch (e) {
    failure(e);
  } finally {
    running.delete(mine);
  }
}

// One row's ▶. No dialog: the click named the agent. When it is left alone, the toast says why.
export function resumeOne(address) {
  const host = hostOf(address);
  return alone(host, address, async () => {
    const d = await script(["--host", host, "--only", address]);
    const [sent] = d.targets, [failed] = d.failed, [skipped] = d.skipped;
    if (sent) {
      notify({ title: `Sent "${d.text}" to ${label(sent)}`, level: "success" });
    } else if (failed) {
      notify({ title: `Resume failed: ${label(failed)}`, body: failed.reason, level: "error" });
    } else {
      const why = skipped?.reason
        ?? (d.unreachable.includes(host) ? `${host} is not connected` : "no live Claude agent in that terminal");
      notify({ title: `Not resumed: ${skipped ? label(skipped) : address}`, body: `Left alone: ${why}`, level: "warning" });
    }
  });
}

// A machine header's ▶ N: lists who would get the text and asks. Confirm runs spaces-tree.resume-send@<host>.
export async function askHost(host) {
  try {
    const d = await script(["--dry-run", "--host", host]);
    const n = d.targets.length;
    const left = d.skipped.length ? ` ${d.skipped.length} left alone (${[...new Set(d.skipped.map((x) => x.reason))].join(", ")}).` : "";
    const off = d.unreachable.length ? ` Not connected: ${d.unreachable.join(", ")}.` : "";
    if (!n) {
      notify({ title: `No idle Claude agent on ${hostName(host)}`, body: (left + off).trim() || undefined, level: "info" });
      return;
    }
    openOverlay({
      mod: "confirm", kind: "dialog", width: 460, height: 184,
      props: {
        title: `Resume ${plural(n)} on ${hostName(host)}?`,
        detail: `Sends "${d.text}" and Enter to: ${d.targets.map(label).join(", ")}.${left}${off}`,
        command: { name: `spaces-tree.resume-send@${host}` },
      },
    });
  } catch (e) {
    failure(e);
  }
}

function sendHost(host) {
  return alone(host, null, async () => {
    const d = await script(["--host", host]);
    const n = d.targets.length, bad = d.failed.length;
    notify({
      title: n || !bad ? `Sent "${d.text}" to ${plural(n)}` : "Resume failed",
      body: [d.targets.map(label).join(", "),
        bad ? `${bad} failed: ${d.failed[0].reason}` : "",
        d.skipped.length ? `${d.skipped.length} left alone` : ""].filter(Boolean).join(" · ") || `on ${hostName(host)}`,
      level: bad ? "warning" : n ? "success" : "info",
    });
  });
}

// Waits for the confirm dialog's command. One machine only: "all" is refused, there is no button for it.
export function listen(cx) {
  if (checking()) return;
  cx.spawn(async () => {
    for (;;) {
      const [verb, host = ""] = (await nextCommand()).split("@");
      if (verb === "resume-send" && host !== "all" && HOST.test(host)) sendHost(host); // not awaited: hc may hold a send
    }
  });
}
