// The Moves page: how each game moves, its tuning (spriteboard/mario/games.py) side by side, what
// each value is for, where each game's number comes from, and what reads it. A change
// waits while it's run through everything it reaches, as things are and with it
// (impact.js: what gets worse, what gets better, what only moves); Save puts it in
// yours (tuning.json) or the repo's (mario.json), and Live is rebuilt with it.
(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  let G = null, active = false, group = localStorage.getItem("gamesGroup") || "Mario", open = new Set();
  let pending = null;                     // a change not saved yet: {game, name, value, save, was}
  const saveTo = () => $("gm-to").value;
  const fmt = (v) => v === null || v === undefined ? "—" : Array.isArray(v) ? v.join(", ") : String(v);
  const overridden = (v) => Object.values(v.per).some((p) => p.mine != null || p.repo != null);

  async function load() {
    const r = await fetch("api/games");
    G = await r.json();
    render();
  }

  function render() {
    if (!G) return;
    const q = ($("gm-filter").value || "").trim().toLowerCase();
    const view = $("gm-view").value;
    const match = (v) => {
      if (view === "differences" && !Object.values(v.per).some((p) => p.game != null)) return false;
      if (view === "overrides" && !overridden(v)) return false;
      return !q || [v.name, v.meaning, ...Object.values(v.per).map((p) => p.why)].some((s) => s.toLowerCase().includes(q));
    };
    const counts = Object.fromEntries(G.groups.map((g) => [g, G.values.filter((v) => v.group === g && match(v)).length]));
    const changed = (g) => G.values.filter((v) => v.group === g && overridden(v)).length;
    $("gm-groups").hidden = view !== "group";
    $("gm-groups").innerHTML = G.groups.map((g) => `<button class="side-item ${g === group && !q ? "on" : ""}" data-group="${esc(g)}">
        <span>${esc(g)}</span><span class="muted">${changed(g) ? `<span class="gm-dot" title="${changed(g)} changed">●</span> ` : ""}${counts[g]}</span></button>`).join("");
    const shown = G.values.filter((v) => (q || view !== "group" ? match(v) : v.group === group));
    const title = view === "group" ? (q ? `Matching “${q}”` : group) : $("gm-view").selectedOptions[0].text;
    $("gm-title").textContent = `${title} · ${shown.length}`;
    $("gm-to").disabled = !!pending;
    const empty = view === "overrides" && !q ? "No saved overrides in tuning.json or mario.json." : "Nothing matches.";
    $("gm-main").innerHTML = `
      <table class="gm-table">
        <colgroup><col class="gm-c-name">${G.games.map(() => "<col>").join("")}</colgroup>
        <thead><tr><th></th>${G.games.map((g) => `<th>${g}</th>`).join("")}</tr></thead>
        <tbody>${shown.map(row).join("") || `<tr><td colspan="4" class="muted">${empty}</td></tr>`}</tbody>
      </table>
      ${pending ? pendingHtml() : ""}`;
  }

  function pendingHtml() {
    const { game, name, value, save, was, to } = pending;
    const result = save === null ? `back to ${esc(fmt(value))}` : esc(fmt(value));
    return `<div class="gm-pending" id="gm-pending">
        <div class="gm-pend-head"><span class="grow"><b>${game}'s ${name}</b>: ${esc(fmt(was))} → ${result}
          <span class="muted">· not saved yet</span></span>
          <button data-act="save" class="primary">Save to ${esc(G.files[to])}</button>
          <button data-act="cancel">Cancel</button></div>
        <div id="gm-impact" class="gm-impact">${window.studioImpact.html()}</div>
      </div>`;
  }

  // a change to try: it's run through everything it reaches (impact.js) till it's saved or dropped
  function propose(game, name, value, save) {
    const v = G.values.find((x) => x.name === name), p = v.per[game];
    const to = saveTo();
    pending = { game, name, value, save, was: p.value, to };
    $("gm-status").textContent = "";
    render();
    if (fmt(value) === fmt(p.value)) { window.studioImpact.clear(); $("gm-impact").innerHTML = '<div class="muted small">That\'s what it is now.</div>'; return; }
    window.studioImpact.start({ tune: { game, name, value: save, to } }, () => $("gm-impact"));
  }

  function row(v) {
    const used = Object.values(v.used_by || {}).reduce((n, l) => n + l.length, 0);
    const isOpen = open.has(v.name);
    return `<tr class="gm-row ${isOpen ? "open" : ""}" data-name="${v.name}">
        <td class="gm-name"><button class="gm-toggle" data-toggle="${v.name}" aria-expanded="${isOpen}">
          <span class="gm-caret">${isOpen ? "▾" : "▸"}</span> ${esc(v.meaning)}</button>
          <div class="small muted"><code>${v.name}</code>${v.unit && v.unit !== "moves" ? ` · ${esc(v.unit)}` : ""}${used ? ` · ${used} enem${used > 1 ? "ies" : "y"}` : ""}</div></td>
        ${G.games.map((g) => cell(v, g)).join("")}
      </tr>${isOpen ? detail(v) : ""}`;
  }

  function cell(v, game) {
    const real = v.per[game];
    if (!real) return `<td class="gm-cell muted" title="${game} has nothing like it">—</td>`;
    const pend = pending && pending.game === game && pending.name === v.name;
    const p = pend ? { ...real, value: pending.value } : real;
    const whose = p.mine != null ? "mine" : p.repo != null ? "repo" : p.own ? "code" : "smw";
    const badge = whose === "mine" ? `<span class="gm-badge mine" title="Yours (${esc(G.files.mine)}); the code has ${esc(fmt(p.code))}">yours</span>`
      : whose === "repo" ? `<span class="gm-badge repo" title="The repo's (${esc(G.files.repo)}); the code has ${esc(fmt(p.code))}">repo's</span>`
      : whose === "smw" ? `<span class="gm-badge smw" title="${game} doesn't set its own: it's SMW's">SMW's</span>` : "";
    const reset = whose === saveTo()
      ? `<button class="gm-reset" data-reset="${game}" data-n="${v.name}" aria-label="Reset ${game} ${v.name}" title="Remove from ${esc(G.files[whose])}; back to ${esc(fmt(p.reset))}">↺</button>` : "";
    const locked = saveTo() === "repo" && p.mine != null;
    const attr = `data-g="${game}" data-n="${v.name}" ${locked ? "disabled" : ""}`;
    let input;
    if (v.unit === "moves") {
      input = `<div class="gm-moves">${G.moves.map((m) => `<label class="gm-move ${p.value.includes(m) ? "on" : ""}">
          <input type="checkbox" ${attr} data-move="${m}" ${p.value.includes(m) ? "checked" : ""}>${m.replace("_", " ")}</label>`).join("")}</div>`;
    } else if (Array.isArray(p.value)) {
      input = `<div class="gm-pair">${p.value.map((x, i) =>
        `<input type="number" step="any" ${attr} aria-label="${game} ${v.name} ${i+1}" data-i="${i}" value="${x}">`).join("<span>–</span>")}</div>`;
    } else {
      input = `<input type="number" step="any" ${attr} aria-label="${game} ${v.name}" value="${p.value}">`;
    }
    const game_ = p.game == null ? "" : p.game === "panel"
      ? `<div class="gm-game" title="${esc(p.why)}">Panel choice</div>`
      : `<div class="gm-game" title="${esc(p.why)}">${esc(p.reference_game)} reference: ${esc(fmt(p.game))}</div>`;
    const hint = locked ? `<div class="small muted">Reset your override first.</div>` : "";
    return `<td class="gm-cell ${whose} ${pend ? "pending" : ""}"><div class="gm-val">${input}${reset}</div><div class="gm-tags">${badge}</div>${game_}${hint}</td>`;
  }

  function detail(v) {
    return `<tr class="gm-detail"><td></td>${G.games.map((g) => {
      const p = v.per[g];
      if (!p) return "<td></td>";
      const used = (v.used_by || {})[g] || [];
      return `<td><div class="muted small">${p.own ? "Code" : "Inherited from SMW"}: ${esc(fmt(p.code))}</div>
        ${p.note ? `<div class="gm-note">${esc(p.note)}</div>` : ""}
        ${p.why ? `<div class="gm-why">${esc(p.why)}</div>` : ""}
        ${used.length ? `<div class="small muted gm-used">Read by: ${used.map(([e, k]) =>
          `<a href="#sprites" data-sprite="${esc(e)}" title="Its ${esc(k)}">${esc(e.split("_").slice(1).join("_"))}</a>`).join(", ")}</div>` : ""}</td>`;
    }).join("")}</tr>`;
  }

  async function save({ game, name, save: value, to }) {
    const st = $("gm-status");
    try {
      const r = await fetch("api/games/save", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ game, name, value, to }),
      });
      const res = await r.json();
      if (!r.ok || !res.ok) throw new Error(res.error || r.statusText);
    } catch (e) {
      if (st) { st.textContent = e.message; st.className = "status err"; }
      return;
    }
    const y = $("gm-main").scrollTop;
    pending = null;
    window.studioImpact.clear();
    await load();
    $("gm-main").scrollTop = y;
    const st2 = $("gm-status");
    if (st2) { st2.textContent = `Saved ${game}'s ${name} to ${G.files[to]}`; st2.className = "status ok"; }
  }

  $("gm-groups").addEventListener("click", (ev) => {
    const el = ev.target.closest("[data-group]");
    if (!el) return;
    group = el.dataset.group; localStorage.setItem("gamesGroup", group);
    $("gm-filter").value = "";
    render();
  });
  $("gm-filter").addEventListener("input", render);
  $("gm-view").addEventListener("change", render);
  $("gm-to").value = localStorage.getItem("gamesSaveTo") === "repo" ? "repo" : "mine";
  $("gm-to").addEventListener("change", () => { localStorage.setItem("gamesSaveTo", saveTo()); render(); });

  $("gm-main").addEventListener("click", (ev) => {
    const t = ev.target;
    const sprite = t.closest("[data-sprite]");
    if (sprite) { ev.preventDefault(); window.studioSprites && window.studioSprites.open(sprite.dataset.sprite); return; }
    const reset = t.closest("[data-reset]");
    if (reset) {                                    // back to the repo's or the code's, once it's checked
      const v = G.values.find((x) => x.name === reset.dataset.n), p = v.per[reset.dataset.reset];
      propose(reset.dataset.reset, reset.dataset.n, p.reset, null);
      return;
    }
    const act = t.closest("[data-act]");
    if (act && pending) {
      if (act.dataset.act === "save") { save(pending); return; }
      pending = null;
      window.studioImpact.clear();
      render();
      return;
    }
    const tog = t.closest("[data-toggle]");
    if (tog) {
      const n = tog.dataset.toggle;
      if (open.has(n)) open.delete(n); else open.add(n);
      render();
      $("gm-main").querySelector(`[data-toggle="${n}"]`).focus({ preventScroll: true });
    }
  });
  $("gm-main").addEventListener("change", (ev) => {
    const t = ev.target;
    if (!t.dataset.g) return;
    const v = G.values.find((x) => x.name === t.dataset.n);
    const p = pending && pending.game === t.dataset.g && pending.name === t.dataset.n ? { value: pending.value } : v.per[t.dataset.g];
    let value;
    if (t.dataset.move) {
      const on = new Set(p.value);
      if (t.checked) on.add(t.dataset.move); else on.delete(t.dataset.move);
      value = [...on];
    } else if (t.dataset.i !== undefined) {
      value = p.value.slice(); value[+t.dataset.i] = +t.value;
    } else value = +t.value;
    if (t.type === "number" && (t.value === "" || Number.isNaN(+t.value))) { render(); return; }
    propose(t.dataset.g, t.dataset.n, value, value);
  });

  // another tab sends you to one value (a setting that's a game's: "SMW's ENEMY_SPEED")
  async function focus(name) {
    if (!G) await load();
    const v = G.values.find((x) => x.name === name);
    if (!v) return;
    group = v.group; $("gm-filter").value = ""; $("gm-view").value = "group"; open.add(name);
    render();
    const el = document.querySelector(`.gm-row[data-name="${name}"]`);
    if (el) { el.scrollIntoView({ block: "center" }); el.classList.add("flash"); setTimeout(() => el.classList.remove("flash"), 1500); }
  }
  window.studioGames = { focus };

  function onTab() {
    const was = active;
    active = location.hash === "#moves";
    if (active && !was) {
      const f = sessionStorage.getItem("gamesFocus");
      sessionStorage.removeItem("gamesFocus");
      if (f) focus(f); else load();
    }
  }
  window.addEventListener("hashchange", onTab);
  onTab();
})();
