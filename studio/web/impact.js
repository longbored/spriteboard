// "What would it change?": runs a change (a game's value, or an enemy's entry as
// edited) through every run it reaches, as things are and with it (tools/impact.py,
// studio/server.py's /api/impact), and shows what got worse, what got better and what only
// moves differently. The Moves and Sprites tabs use it.
(() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  let state = null, want = 0, where = null, timer = 0;

  // start one; `el` gives the element to show it in (looked up each time: tabs redraw)
  async function start(change, el) {
    clearTimeout(timer);
    where = el;
    state = { done: 0, of: 0, report: null, error: null, starting: true };
    show();
    try {
      const r = await fetch("api/impact", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(change) });
      const res = await r.json();
      if (!r.ok || !res.ok) throw new Error(res.error || r.statusText);
      want = res.id;
    } catch (e) {
      state = { error: e.message };
      show();
      return;
    }
    poll();
  }

  async function poll() {
    try {
      const r = await fetch("api/impact");
      const s = await r.json();
      if (s.id !== want) return;                     // (another's started since)
      state = s;
    } catch (e) {
      state = { error: e.message };
    }
    show();
    if (!state.report && !state.error) timer = setTimeout(poll, 400);
  }

  function clear() { clearTimeout(timer); state = null; want = -1; show(); }

  function show() {
    const el = where && where();
    if (el) el.innerHTML = html();
  }

  function html() {
    const s = state;
    if (!s) return "";
    if (s.error) return `<div class="im-err">Couldn't check it: ${esc(s.error)}</div>`;
    if (!s.report) {
      const pct = s.of ? Math.round(s.done / s.of * 100) : 0;
      return `<div class="im-run">Running it both ways${s.of ? `: ${s.done} of ${s.of} runs` : "…"}
        <div class="im-bar"><i style="width: ${pct}%"></i></div></div>`;
    }
    return report(s.report);
  }

  function report(r) {
    const worse = r.found.filter((f) => f.worse.length), better = r.found.filter((f) => !f.worse.length && f.better.length);
    const moved = r.found.filter((f) => !f.worse.length && !f.better.length);
    const head = `<div class="im-sum"><b>${r.runs}</b> runs in ${esc(r.games.join(", "))}: ${r.same} the same${
      r.found.length ? `, <b>${r.found.length}</b> differ` : " — it changes nothing"}.</div>`;
    return head + section("worse", "Worse", worse, (f) => f.worse.join("; "))
      + section("better", "Better", better, (f) => f.better.join("; "))
      + movedSection(moved);
  }

  const name = (kind) => {
    if (!kind) return "the minute's enemy";
    const m = kind.match(/^(smb1|smb3|smw)_(.*)$/);
    return m ? `${m[2].replace(/_/g, " ")} (${m[1].toUpperCase()})` : kind;
  };
  const open = (f) => f.kind ? `<a href="#sprites" class="im-open" data-open="${esc(f.kind)}" data-at="${f.at.join(",")}"
      data-seed="${f.seed ?? ""}" title="Replay it in the Sprites tab: this scene${f.seed != null ? ", this run" : ""}">${esc(name(f.kind))}</a>` : esc(name(f.kind));

  function section(cls, title, list, text) {
    if (!list.length) return "";
    return `<div class="im-sec ${cls}"><h4>${title} <span class="muted">(${list.length})</span></h4><ul>${list.map((f) =>
      `<li>${open(f)} <span class="muted">· ${esc(f.where)}</span><div>${esc(text(f))}${f.moved ? ` <span class="muted">(${esc(f.moved)})</span>` : ""}</div></li>`).join("")}</ul></div>`;
  }

  function movedSection(list) {
    if (!list.length) return "";
    const by = new Map();
    list.forEach((f) => { const k = f.kind || ""; if (!by.has(k)) by.set(k, []); by.get(k).push(f); });
    const groups = [...by.entries()].sort((a, b) => b[1].length - a[1].length);
    return `<div class="im-sec moved"><h4>Only moves differently <span class="muted">(${list.length} run${list.length > 1 ? "s" : ""}, ${groups.length} kind${groups.length > 1 ? "s" : ""})</span></h4>${
      groups.map(([kind, fs]) => {
        const shifts = fs.map((f) => f.shift).filter((x) => x !== null && x !== undefined && Math.abs(x) >= 0.05);
        const avg = shifts.length ? shifts.reduce((a, b) => a + b, 0) / shifts.length : 0;
        const gist = shifts.length ? `stomped ${Math.abs(avg).toFixed(1)} s ${avg < 0 ? "sooner" : "later"} on average`
          : "the same stomps, other paths";
        return `<details><summary>${open(fs[0])} <span class="muted">· ${fs.length} run${fs.length > 1 ? "s" : ""}: ${gist}</span></summary>
          <ul>${fs.map((f) => `<li><span class="muted">${esc(f.where)}:</span> ${esc(f.moved || "")}</li>`).join("")}</ul></details>`;
      }).join("")}</div>`;
  }

  // its enemies open in the Sprites tab, in the scene named
  document.addEventListener("click", (ev) => {
    const a = ev.target.closest(".im-open");
    if (!a) return;
    ev.preventDefault();
    window.studioSprites && window.studioSprites.open(a.dataset.open, a.dataset.at.split(",").map(Number),
      a.dataset.seed ? +a.dataset.seed : null);
  });

  window.studioImpact = { start, clear, html, busy: () => !!state && !state.report && !state.error };
})();
