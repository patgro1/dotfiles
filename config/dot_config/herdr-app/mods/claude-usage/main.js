// claude-usage: Claude Code plan limits and per-session usage, for the sidebar.
//
// Reads what ~/.claude/statusline-command.sh records (dotfiles: config/claude/statusline-command.sh):
//   ~/.local/state/claude-usage/plan.json               { updated, rate_limits: { five_hour, seven_day } }
//   ~/.local/state/claude-usage/terminal-<tN>.json      the Claude session last seen in herdr terminal tN
// Shows the 5 h and 7 day plan use with time to reset, then one row per live local Claude agent
// (name, model, context %, cost); the focused one is highlighted, a click focuses it.
// The files change on each status line refresh, so a gentle poll is enough. See docs/herdr-claude-usage.md.
//
// It also owns "resume": telling idle Claude agents to carry on (docs/herdr-resume.md). The work is
// done by ~/.local/scripts/claude-resume (dotfiles: config/dot_local/scripts/claude-resume); this mod
// asks first through the confirm mod and reports with a toast. Commands (keys.json, other mods' run()):
//   claude-usage.resume          every machine      claude-usage.resume@<machine>   one ("local": this one)
//   claude-usage.send@<host>     what the confirm dialog runs: sends without asking
//   claude-usage.at-reset        the "auto" switch
// The header's play button is the all-machines one; its "auto" switch sends once, unasked, when the
// plan limit next resets, then turns itself off.
import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { agents, terminals, focused, home, run, exec, notify, openOverlay, nextCommand, shared, setShared, theme, checking, window } from "herdr";
import * as fs from "fs/promises";

const POLL_MS = 5000;
const STALE_PLAN_S = 15 * 60; // older than this: drawn dimmed, with its age
const RESUME_AT = "claude-usage.resume_at"; // shared: epoch seconds of the armed reset, or null
const RESET_GRACE_S = 60; // after the reset time, before the armed resume fires
const HOST = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/;

const hostName = (h) => (h === "all" ? "all machines" : h === "local" ? "this computer" : h);
const plural = (n) => `${n} Claude agent${n === 1 ? "" : "s"}`;
const clock = (epoch) => {
  const d = new Date(epoch * 1000);
  return `${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}`;
};

// Live Claude Code terminals that are idle (or done: finished, not looked at yet). The script
// looks closer (prompt on screen, no unsent text) before it types.
export function idleClaude() {
  return terminals().filter((x) => x.state === "live" && (x.agent ?? x.report?.app) === "claude-code"
    && (x.status === "idle" || x.status === "done"));
}

const pctColor = (t, p) => (p >= 85 ? t.ansi1 : p >= 60 ? t.ansi3 : t.ansi2);

function until(epoch, now) {
  const s = Math.max(0, Math.round(epoch - now));
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  return d ? `${d}d ${h}h` : h ? `${h}h ${String(m).padStart(2, "0")}m` : m ? `${m}m` : "<1m";
}

function ago(epoch, now) {
  const s = Math.max(0, now - epoch);
  return s < 3600 ? `${Math.round(s / 60)}m ago` : `${Math.round(s / 3600)}h ago`;
}

const money = (v) => (typeof v === "number" ? (v >= 100 ? `$${v.toFixed(0)}` : `$${v.toFixed(2)}`) : "");

async function readJson(path) {
  try {
    return JSON.parse(await fs.readFile(path, "utf8"));
  } catch {
    return null;
  }
}

export default class ClaudeUsage extends View {
  init(_props, cx) {
    this.dir = `${home()}/.local/state/claude-usage`;
    this.plan = null;
    this.byTerminal = {};
    this.width = 268;
    this.busy = false;
    if (checking()) return;
    this.refresh(cx);
    cx.timer.every(POLL_MS, (cx) => {
      this.resumeAtReset();
      if (window()?.visible === false) return;
      this.refresh(cx);
    });
    cx.spawn(async (cx) => {
      for (;;) {
        const c = await nextCommand();
        const [verb, host = "all"] = c.split("@");
        if (!HOST.test(host)) continue;
        if (verb === "resume") await this.ask(host);
        else if (verb === "send") await this.send(host);
        else if (verb === "at-reset") this.toggleAtReset();
        cx.notify();
      }
    });
  }

  script(args) {
    return exec(`${home()}/.local/scripts/claude-resume`, ["--json", ...args], { timeout: 200000 })
      .then((r) => {
        try { return JSON.parse(r.stdout); } catch { throw new Error((r.stderr || r.stdout || `exit ${r.code}`).trim()); }
      });
  }

  // Lists who would get the text and asks; the confirm dialog then runs claude-usage.send@<host>.
  async ask(host) {
    if (this.busy) return;
    try {
      const d = await this.script(["--dry-run", "--host", host]);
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
          detail: `Sends "${d.text}" and Enter to: ${d.targets.map((x) => x.where || x.address).join(", ")}.${left}${off}`,
          command: { name: `claude-usage.send@${host}` },
        },
      });
    } catch (e) {
      notify({ title: "Resume failed", body: String(e?.message ?? e), level: "error" });
    }
  }

  async send(host, why = "") {
    if (this.busy) return;
    this.busy = true;
    try {
      const d = await this.script(["--host", host]);
      const n = d.targets.length, bad = d.failed.length;
      notify({
        title: n || !bad ? `Sent "${d.text}" to ${plural(n)}${why}` : `Resume failed${why}`,
        body: [d.targets.map((x) => x.where || x.address).join(", "),
          bad ? `${bad} failed: ${d.failed[0].reason}` : "",
          d.skipped.length ? `${d.skipped.length} left alone` : ""].filter(Boolean).join(" · ") || `on ${hostName(host)}`,
        level: bad ? "warning" : n ? "success" : "info",
      });
    } catch (e) {
      notify({ title: `Resume failed${why}`, body: String(e?.message ?? e), level: "error" });
    } finally {
      this.busy = false;
    }
  }

  // The reset to wait for: the window that is used up (the later one if both are), else the 5 h one.
  nextReset(now) {
    const rl = this.plan?.rate_limits ?? {};
    const ahead = [rl.five_hour, rl.seven_day].filter((w) => w && typeof w.resets_at === "number" && w.resets_at > now);
    const full = ahead.filter((w) => w.used_percentage >= 99);
    const pick = full.length ? full.reduce((a, b) => (b.resets_at > a.resets_at ? b : a)) : ahead[0];
    return pick ? pick.resets_at : null;
  }

  toggleAtReset() {
    if (typeof shared(RESUME_AT) === "number") { setShared(RESUME_AT, null); return; }
    const at = this.nextReset(Date.now() / 1000);
    if (at) setShared(RESUME_AT, at);
    else notify({ title: "No reset time known", body: "No Claude session has reported its plan limits yet.", level: "warning" });
  }

  // Armed and the reset has passed: one unasked send to every machine, then off again.
  resumeAtReset() {
    const at = shared(RESUME_AT);
    if (typeof at !== "number" || Date.now() / 1000 < at + RESET_GRACE_S) return;
    setShared(RESUME_AT, null);
    this.send("all", " after the limit reset");
  }

  liveClaude() {
    // Local terminals only: a remote agent's records are on its own machine.
    return agents().filter((a) => a.app === "claude-code" && !a.address.includes("/"));
  }

  refresh(cx) {
    cx.spawn(async (cx) => {
      const plan = await readJson(`${this.dir}/plan.json`);
      const byTerminal = {};
      for (const a of this.liveClaude()) {
        const rec = await readJson(`${this.dir}/terminal-${a.address}.json`);
        if (rec) byTerminal[a.address] = rec;
      }
      // The minute is in the key so the time-to-reset text moves on.
      const next = JSON.stringify([plan, byTerminal, Math.floor(Date.now() / 60000)]);
      if (next !== this.last) {
        this.last = next;
        this.plan = plan;
        this.byTerminal = byTerminal;
        cx.notify();
      }
    });
  }

  limitRow(t, label, w, now, stale) {
    const known = w && typeof w.used_percentage === "number";
    const reset = known && typeof w.resets_at === "number" && w.resets_at <= now;
    const pct = !known ? null : reset ? 0 : Math.max(0, Math.min(100, w.used_percentage));
    const right = !known ? "n/a" : reset ? "reset" : until(w.resets_at, now);
    return h_flex().gap(6).items_center().h(18).when(stale, (el) => el.opacity(0.55))
      .child(div().w(18).flex_none().text_color(t.muted).child(label))
      .child(div().flex_1().h(6).rounded(3).bg(t.raised).overflow_hidden()
        .child(div().h_full().rounded(3).w(`${pct ?? 0}%`).bg(pctColor(t, pct ?? 0))))
      .child(div().w(32).flex_none().text_right().text_color(pct == null ? t.dim : t.foreground)
        .child(pct == null ? "–" : `${Math.round(pct)}%`))
      .child(div().w(46).flex_none().text_right().text_color(t.dim).child(right));
  }

  sessionRow(t, a, rec, isFocused) {
    const ctx = rec && typeof rec.context_pct === "number" ? Math.round(rec.context_pct) : null;
    const name = rec?.name || a.pane_name || a.tab_name || a.space_name;
    const model = (rec?.model || "").replace(/^Claude\s+/, "");
    return h_flex().id(`cu-${a.address}`).gap(6).items_center().h(20).px(6).rounded(5)
      .cursor_pointer()
      .when(isFocused, (el) => el.bg(t.selected))
      .hover((s) => s.bg(t.hover))
      .on_click(() => run("agent.focus", { terminal: a.address }))
      .child(div().flex_1().min_w(0).truncate().text_color(isFocused ? t.foreground : t.muted).child(name))
      .child(div().flex_none().text_color(t.dim).child(model))
      .child(div().w(30).flex_none().text_right().text_color(ctx == null ? t.dim : pctColor(t, ctx))
        .child(ctx == null ? "–" : `${ctx}%`))
      .child(div().w(44).flex_none().text_right().text_color(t.foreground).child(money(rec?.cost_usd)));
  }

  render(cx) {
    const t = theme();
    const now = Date.now() / 1000;
    const rl = this.plan?.rate_limits;
    const stale = this.plan ? now - this.plan.updated > STALE_PLAN_S : false;
    const root = v_flex().id("root").size_full().bg(t.chrome).border_t(1).border_color(t.border)
      .on_size_change((size, cx) => { this.width = size.width; cx.notify(); });

    // The collapsed rail (44 px): just the two percentages.
    if (this.width < 120) {
      const p = (w) => (w && typeof w.used_percentage === "number" && !(w.resets_at <= now) ? Math.round(w.used_percentage) : null);
      const cell = (w) => div().text_center().text_color(p(w) == null ? t.dim : pctColor(t, p(w))).child(p(w) == null ? "–" : `${p(w)}`);
      return root.items_center().justify_center().gap(2).text_size(10.5).child(cell(rl?.five_hour)).child(cell(rl?.seven_day));
    }

    const live = this.liveClaude();
    const focusedTerm = focused()?.terminal;
    const total = live.reduce((s, a) => s + (this.byTerminal[a.address]?.cost_usd || 0), 0);
    const idle = idleClaude().length;
    const armed = typeof shared(RESUME_AT) === "number" ? shared(RESUME_AT) : null;
    const upcoming = armed ?? this.nextReset(now);
    const pill = (id) => h_flex().id(id).flex_none().h(15).px(5).gap(3).items_center().rounded(4).cursor_pointer();

    return root.px(10).pt(6).pb(6).gap(2).text_size(11.5)
      .child(h_flex().items_center().gap(5).h(16).text_size(10.5).text_color(t.dim)
        .child(div().flex_1().min_w(0).truncate().font_semibold().child("CLAUDE USAGE"))
        .when(idle > 0, (el) => el.child(pill("cu-resume").bg(t.raised).text_color(t.foreground)
          .hover((s) => s.bg(t.hover)).when(this.busy, (b) => b.opacity(0.5))
          .tooltip(`Tell the ${plural(idle)} that ${idle === 1 ? "is" : "are"} idle, on every machine, to continue (asks first)`)
          .on_click((_e, cx) => { cx.stop_propagation(); run("claude-usage.resume"); })
          .child(div().text_color(t.ansi2).child("▶")).child(`${idle}`)))
        .child(pill("cu-at-reset")
          .when(armed != null, (b) => b.bg(t.accent).text_color(t.accent_foreground))
          .when(armed == null, (b) => b.border_1().border_color(t.border).hover((s) => s.bg(t.hover).text_color(t.foreground)))
          .tooltip(armed != null
            ? `Armed: idle Claude agents on every machine get "continue" when the limit resets at ${clock(armed)}. Click to turn off.`
            : `Resume at reset: off. Click to send "continue" to idle Claude agents on every machine, once, when the plan limit resets${upcoming ? ` (${clock(upcoming)})` : ""}.`)
          .on_click((_e, cx) => { cx.stop_propagation(); this.toggleAtReset(); cx.notify(); })
          .child(armed != null ? `auto ${clock(armed)}` : "auto"))
        .child(div().flex_none().child(stale && this.plan ? `plan ${ago(this.plan.updated, now)}` : live.length ? `${live.length} live · ${money(total)}` : "")))
      .child(this.limitRow(t, "5h", rl?.five_hour, now, stale))
      .child(this.limitRow(t, "7d", rl?.seven_day, now, stale))
      .child(v_flex().id("cu-sessions").flex_1().mt(4).overflow_y_scrollbar()
        .when(live.length === 0, (el) => el.child(div().px(6).text_color(t.dim).child("No Claude sessions")))
        .children(live.map((a) => this.sessionRow(t, a, this.byTerminal[a.address], a.address === focusedTerm))));
  }
}
