// The Games tab: each game's tuning (spriteboard/mario/games.py) side by side, what
// each value is for, where each game's number comes from, and what reads it. A change
// is saved at once, to yours (tuning.json) or the repo's (mario.json), and Live is
// rebuilt with it.
(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  let G = null, active = false, group = localStorage.getItem("gamesGroup") || "Mario", open = new Set();
  const saveTo = () => localStorage.getItem("gamesSaveTo") || "mine";
  const fmt = (v) => v === null || v === undefined ? "—" : Array.isArray(v) ? v.join(", ") : String(v);

  async function load() {
    const r = await fetch("api/games");
    G = await r.json();
    render();
  }

  function render() {
    if (!G) return;
    const q = ($("gm-filter").value || "").trim().toLowerCase();
    const match = (v) => !q || v.name.toLowerCase().includes(q) || v.meaning.toLowerCase().includes(q);
    const counts = Object.fromEntries(G.groups.map((g) => [g, G.values.filter((v) => v.group === g && match(v)).length]));
    const changed = (g) => G.values.filter((v) => v.group === g && Object.values(v.per).some((p) => p.mine != null || p.repo != null)).length;
    $("gm-groups").innerHTML = G.groups.map((g) => `<div class="sp-item ${g === group && !q ? "on" : ""}" data-group="${esc(g)}">
        <span>${esc(g)}</span><span class="muted">${changed(g) ? `<span class="gm-dot" title="${changed(g)} changed">●</span> ` : ""}${counts[g]}</span></div>`).join("");
    const shown = G.values.filter((v) => (q ? match(v) : v.group === group));
    $("gm-main").innerHTML = `
      <div class="gm-head">
        <h3>${q ? `Matching “${esc(q)}”` : esc(group)}</h3>
        <span class="status" id="gm-status"></span>
      </div>
      <table class="gm-table">
        <colgroup><col class="gm-c-name">${G.games.map(() => "<col>").join("")}</colgroup>
        <thead><tr><th></th>${G.games.map((g) => `<th>${g}</th>`).join("")}</tr></thead>
        <tbody>${shown.map(row).join("") || `<tr><td colspan="4" class="muted">Nothing matches.</td></tr>`}</tbody>
      </table>`;
  }

  function row(v) {
    const used = Object.values(v.used_by || {}).reduce((n, l) => n + l.length, 0);
    const isOpen = open.has(v.name);
    return `<tr class="gm-row ${isOpen ? "open" : ""}" data-name="${v.name}">
        <td class="gm-name" data-toggle="${v.name}" title="Where each game's number comes from, and what reads it">
          <span class="gm-caret">${isOpen ? "▾" : "▸"}</span> ${esc(v.meaning)}
          <div class="small muted"><code>${v.name}</code>${v.unit && v.unit !== "moves" ? ` · ${esc(v.unit)}` : ""}${used ? ` · ${used} enem${used > 1 ? "ies" : "y"}` : ""}</div></td>
        ${G.games.map((g) => cell(v, g)).join("")}
      </tr>${isOpen ? detail(v) : ""}`;
  }

  function cell(v, game) {
    const p = v.per[game];
    if (!p) return `<td class="gm-cell muted" title="${game} has nothing like it">—</td>`;
    const whose = p.mine != null ? "mine" : p.repo != null ? "repo" : p.own ? "code" : "smw";
    const badge = whose === "mine" ? `<span class="gm-badge mine" title="Yours (${esc(G.files.mine)}); the code has ${esc(fmt(p.code))}">yours</span>`
      : whose === "repo" ? `<span class="gm-badge repo" title="The repo's (${esc(G.files.repo)}); the code has ${esc(fmt(p.code))}">repo's</span>`
      : whose === "smw" ? `<span class="gm-badge smw" title="${game} doesn't set its own: it's SMW's">SMW's</span>` : "";
    const reset = whose === "mine" || whose === "repo"
      ? `<button class="gm-reset" data-reset="${game}" data-n="${v.name}" title="Back to the ${whose === "mine" && p.repo != null ? "repo's" : "code's"} (${esc(fmt(whose === "mine" && p.repo != null ? p.repo : p.code))})">↺</button>` : "";
    let input;
    if (v.unit === "moves") {
      input = `<div class="gm-moves">${G.moves.map((m) => `<label class="gm-move ${p.value.includes(m) ? "on" : ""}">
          <input type="checkbox" data-g="${game}" data-n="${v.name}" data-move="${m}" ${p.value.includes(m) ? "checked" : ""}>${m.replace("_", " ")}</label>`).join("")}</div>`;
    } else if (Array.isArray(p.value)) {
      input = `<div class="gm-pair">${p.value.map((x, i) =>
        `<input type="number" step="any" data-g="${game}" data-n="${v.name}" data-i="${i}" value="${x}">`).join("<span>–</span>")}</div>`;
    } else {
      input = `<input type="number" step="any" data-g="${game}" data-n="${v.name}" value="${p.value}">`;
    }
    const game_ = p.game == null ? "" : p.game === "panel"
      ? `<div class="gm-game" title="${esc(p.why)}">the game has nothing like it</div>`
      : `<div class="gm-game" title="${esc(p.why)}">the game's: ${esc(fmt(p.game))}</div>`;
    return `<td class="gm-cell ${whose}"><div class="gm-val">${input}${reset}</div><div class="gm-tags">${badge}</div>${game_}</td>`;
  }

  function detail(v) {
    return `<tr class="gm-detail"><td></td>${G.games.map((g) => {
      const p = v.per[g];
      if (!p) return "<td></td>";
      const used = (v.used_by || {})[g] || [];
      return `<td>${p.own ? (p.note ? `<div class="gm-note">${esc(p.note)}</div>` : '<div class="muted small">no note in the code</div>')
          : '<div class="muted small">SMW\'s (follows SMW\'s override)</div>'}
        ${p.why ? `<div class="gm-why">Why not the game's: ${esc(p.why)}</div>` : ""}
        ${used.length ? `<div class="small muted gm-used">Read by: ${used.map(([e, k]) =>
          `<a href="#sprites" data-sprite="${esc(e)}" title="Its ${esc(k)}">${esc(e.split("_").slice(1).join("_"))}</a>`).join(", ")}</div>` : ""}</td>`;
    }).join("")}</tr>`;
  }

  async function save(game, name, value) {
    const st = $("gm-status");
    try {
      const r = await fetch("api/games/save", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ game, name, value, to: saveTo() }),
      });
      const res = await r.json();
      if (!r.ok || !res.ok) throw new Error(res.error || r.statusText);
    } catch (e) {
      if (st) { st.textContent = e.message; st.className = "status err"; }
      return;
    }
    const y = $("gm-main").scrollTop;
    await load();
    $("gm-main").scrollTop = y;
    const st2 = $("gm-status");
    if (st2) { st2.textContent = `Saved ${game}'s ${name} to ${saveTo() === "mine" ? G.files.mine : G.files.repo}; Live has it`; st2.className = "status ok"; }
  }

  $("gm-groups").addEventListener("click", (ev) => {
    const el = ev.target.closest("[data-group]");
    if (!el) return;
    group = el.dataset.group; localStorage.setItem("gamesGroup", group);
    $("gm-filter").value = "";
    render();
  });
  $("gm-filter").addEventListener("input", render);
  $("gm-to").value = saveTo();
  $("gm-to").addEventListener("change", () => localStorage.setItem("gamesSaveTo", $("gm-to").value));

  $("gm-main").addEventListener("click", (ev) => {
    const t = ev.target;
    const sprite = t.closest("[data-sprite]");
    if (sprite) { ev.preventDefault(); window.studioSprites && window.studioSprites.open(sprite.dataset.sprite); return; }
    const reset = t.closest("[data-reset]");
    if (reset) { save(reset.dataset.reset, reset.dataset.n, null); return; }
    const tog = t.closest("[data-toggle]");
    if (tog) {
      const n = tog.dataset.toggle;
      if (open.has(n)) open.delete(n); else open.add(n);
      render();
    }
  });
  $("gm-main").addEventListener("change", (ev) => {
    const t = ev.target;
    if (!t.dataset.g) return;
    const v = G.values.find((x) => x.name === t.dataset.n), p = v.per[t.dataset.g];
    let value;
    if (t.dataset.move) {
      const on = new Set(p.value);
      if (t.checked) on.add(t.dataset.move); else on.delete(t.dataset.move);
      value = [...on];
    } else if (t.dataset.i !== undefined) {
      value = p.value.slice(); value[+t.dataset.i] = +t.value;
    } else value = +t.value;
    if (t.type === "number" && (t.value === "" || Number.isNaN(+t.value))) { render(); return; }
    save(t.dataset.g, t.dataset.n, value);
  });

  // another tab sends you to one value (a setting that's a game's: "SMW's ENEMY_SPEED")
  async function focus(name) {
    if (!G) await load();
    const v = G.values.find((x) => x.name === name);
    if (!v) return;
    group = v.group; $("gm-filter").value = ""; open.add(name);
    render();
    const el = document.querySelector(`.gm-row[data-name="${name}"]`);
    if (el) { el.scrollIntoView({ block: "center" }); el.classList.add("flash"); setTimeout(() => el.classList.remove("flash"), 1500); }
  }
  window.studioGames = { focus };

  function onTab() {
    const was = active;
    active = location.hash === "#games";
    if (active && !was) {
      const f = sessionStorage.getItem("gamesFocus");
      sessionStorage.removeItem("gamesFocus");
      if (f) focus(f); else load();
    }
  }
  window.addEventListener("hashchange", onTab);
  onTab();
})();
