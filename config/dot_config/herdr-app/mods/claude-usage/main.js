// claude-usage: Claude Code plan limits and per-session usage, for the sidebar.
//
// Reads what ~/.claude/statusline-command.sh records (dotfiles: config/claude/statusline-command.sh):
//   ~/.local/state/claude-usage/plan.json               { updated, rate_limits: { five_hour, seven_day } }
//   ~/.local/state/claude-usage/terminal-<tN>.json      the Claude session last seen in herdr terminal tN
// Shows the 5 h and 7 day plan use with time to reset, then one row per live local Claude agent
// (name, model, context %, cost); the focused one is highlighted, a click focuses it.
// The files change on each status line refresh, so a gentle poll is enough. See docs/herdr-claude-usage.md.
import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { agents, focused, home, run, theme, checking, window } from "herdr";
import * as fs from "fs/promises";

const POLL_MS = 5000;
const STALE_PLAN_S = 15 * 60; // older than this: drawn dimmed, with its age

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
    if (checking()) return;
    this.refresh(cx);
    cx.timer.every(POLL_MS, (cx) => {
      if (window()?.visible === false) return;
      this.refresh(cx);
    });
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

    return root.px(10).pt(6).pb(6).gap(2).text_size(11.5)
      .child(h_flex().items_center().h(16).text_size(10.5).text_color(t.dim)
        .child(div().flex_1().font_semibold().child("CLAUDE USAGE"))
        .child(div().child(stale && this.plan ? `plan ${ago(this.plan.updated, now)}` : live.length ? `${live.length} live · ${money(total)}` : "")))
      .child(this.limitRow(t, "5h", rl?.five_hour, now, stale))
      .child(this.limitRow(t, "7d", rl?.seven_day, now, stale))
      .child(v_flex().id("cu-sessions").flex_1().mt(4).overflow_y_scrollbar()
        .when(live.length === 0, (el) => el.child(div().px(6).text_color(t.dim).child("No Claude sessions")))
        .children(live.map((a) => this.sessionRow(t, a, this.byTerminal[a.address], a.address === focusedTerm))));
  }
}
