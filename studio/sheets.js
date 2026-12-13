// The Sheets tab: which of your files is which sprite sheet.
//
// Every sheet the board can use has an ID (smw/characters/mario). The list shows each
// one, whether it's here and what it's for; picking one shows the files in your sprites
// folder whose names fit it best, each drawn with the boxes the board cuts from that
// sheet over it, so you can see it's the right one before you use it. Your choices go
// in sheets.json (over sheets.example.json, this repo's own names).
//
// A stage map also gets its areas (areas.js): the places on it, drawn over the image.
(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const fileUrl = (path) => "api/sheets/file?path=" + encodeURIComponent(path);
  const sheetUrl = (id) => "sheets/" + id.split("/").map(encodeURIComponent).join("/");

  let S = null;                  // /api/sheets
  let GAME = window.studioShared.game("SMW");       // (the studio's one choice, kept from page to page)
  let sel = null;                // the sheet picked
  let D = null;                  // its detail: boxes, candidates
  let shown = null;              // {src, label, file}: what the canvas shows (its file, or one tried)
  let img = null, note = "";
  const areas = window.sheetAreas;
  const isStage = (id) => /^(smb1|smb3|smw)\/stages\//.test(id);

  async function load() {
    S = await (await fetch("api/sheets")).json();
    if (!S.games.includes(GAME)) GAME = S.games[0];
    renderGames();
    renderHave();
    renderList();
    if (sel) await pick(sel, true);
  }

  function renderGames() {
    $("sh-games").innerHTML = S.games.map((g) =>
      `<button data-game="${g}" class="${g === GAME ? "on" : ""}">${g}</button>`).join("");
  }

  function renderHave() {
    const h = S.have, lack = ["level", "hero", "enemy"].filter((k) => !h[k]);
    const page = S.pages[GAME];
    $("sh-have").innerHTML = (lack.length
      ? `<strong>Not enough for a scene yet:</strong> no ${lack.join(", no ")}.`
      : `<strong>Enough for the board to run.</strong>`)
      + ` <span class="muted">Sheets are looked for in ${esc(S.dir)}.</span>`
      + (page ? ` <a href="${esc(page)}" target="_blank" rel="noopener">${GAME} on The Spriters Resource ↗</a>` : "");
  }

  function items() {
    const q = $("sh-filter").value.trim().toLowerCase();
    const missing = $("sh-missing").checked;
    return S.sheets.filter((s) => s.game === GAME
      && (!missing || (!s.here && !s.built))
      && (!q || s.id.includes(q) || (s.file || "").toLowerCase().includes(q) || s.uses.toLowerCase().includes(q)));
  }

  function renderList() {
    const byKind = {};
    for (const s of items()) (byKind[s.kind] ||= []).push(s);
    let html = "";
    for (const kind of Object.keys(S.kinds)) {
      const list = byKind[kind];
      if (!list) continue;
      const here = list.filter((s) => s.here).length;
      html += `<h3>${esc(S.kinds[kind])} <span class="muted">${here}/${list.length}</span></h3>`;
      for (const s of list.sort((a, b) => (b.n > 0) - (a.n > 0) || a.name.localeCompare(b.name, undefined, { numeric: true }))) {
        const mark = s.here ? "✓" : s.built ? "·" : "✗";
        html += `<div class="side-item sh-item ${s.id === sel ? "on" : ""} ${s.here ? "" : "missing"}" data-id="${esc(s.id)}"
          title="${esc(s.uses || "not used by the board")}"><span><span class="sh-mark">${mark}</span> ${esc(s.name)}</span>
          <span class="muted">${s.n || ""}</span></div>`;
      }
    }
    $("sh-items").innerHTML = html || `<p class="muted small">Nothing here${$("sh-missing").checked ? " missing" : ""}.</p>`;
  }

  async function pick(id, keepShown = false) {
    sel = id;
    D = await (await fetch("api/sheets/detail?id=" + encodeURIComponent(id))).json();
    const s = S.sheets.find((x) => x.id === id);
    if (!keepShown || !shown) shown = s && s.here ? { src: sheetUrl(id), label: s.file, file: null } : null;
    if (isStage(id) && s && s.here) { if (!areas.active || !keepShown) await areas.open(id); } else areas.close();
    renderList();
    renderForm();
    await drawShown();
  }

  function renderForm() {
    const s = S.sheets.find((x) => x.id === sel);
    if (!s) { $("sh-form").innerHTML = ""; return; }
    areas.live = !(shown && shown.file);       // (trying another file: not the areas, they're on the one in use)
    $("sh-title").textContent = s.id;
    const where = s.file
      ? `${s.yours ? "Yours" : "Suggested"}: <code>${esc(s.file)}</code> ${s.here ? "✓" : `<span class="warn">not in your sprites folder</span>`}`
      : `<span class="warn">No file for it yet.</span>`;
    const cands = D.candidates.map((c) => `
      <div class="sh-cand ${shown && shown.file === c.file ? "on" : ""}" data-file="${esc(c.file)}">
        <img src="${fileUrl(c.file)}" alt="" loading="lazy">
        <div><div class="sh-name">${esc(c.file)}</div><div class="muted small">name fits ${Math.round(c.score * 100)}%
          ${c.file === s.file ? " · the one it has" : ""}</div></div>
      </div>`).join("");
    const trying = shown && shown.file && shown.file !== s.file;
    const ar = areas.html();                 // (a stage map: its areas first, its file in a fold)
    $("sh-form").innerHTML = `<div class="sp-form-body">
      <div class="sp-head"><h3>${esc(s.name)}</h3><span class="muted">${esc(S.kinds[s.kind] || s.kind)}</span></div>
      <p class="small">${s.uses ? `For ${esc(s.uses)}.` : `<span class="muted">Not used by the board (yet): nothing needs it.</span>`}</p>
      ${ar}
      ${ar ? `<details class="sp-sec" ${trying ? "open" : ""}><summary><strong class="small">Its file</strong></summary>` : ""}
      ${s.built ? `<p class="small">Made here, from the other sheets, by <code>${esc(s.built)}</code>.</p>` : ""}
      <p class="small">${where}</p>
      ${trying ? `<div class="row"><button id="sh-use" class="primary">Use ${esc(shown.file.split("/").pop())}</button>
        <button id="sh-cancel">Cancel</button></div>` : ""}
      ${s.yours ? `<button id="sh-reset" title="Take it out of sheets.json: the suggested file, if you have it">Back to the suggested file</button>` : ""}
      ${note ? `<p class="small note">${esc(note)}</p>` : ""}
      ${s.built ? "" : `<div class="sp-sec">
        <strong class="small">Your files, best fitting name first</strong>
        <div class="sh-cands">${cands || `<p class="muted small">No PNGs in ${esc(S.dir)}.</p>`}</div>
        <label class="small" for="sh-any">Or any file in your sprites folder</label>
        <input id="sh-any" type="search" placeholder="Type part of its name" list="sh-files">
        <datalist id="sh-files">${S.files.map((f) => `<option value="${esc(f)}">`).join("")}</datalist>
        ${D.page ? `<a class="small" href="${esc(D.page)}" target="_blank" rel="noopener">Find it on The Spriters Resource ↗</a>` : ""}
      </div>`}
      ${ar ? `</details>` : ""}
    </div><div class="sp-actions" id="ar-actions" hidden></div>`;
    areas.render();
  }

  async function drawShown() {
    const c = $("sh-canvas");
    if (!shown) { c.width = c.height = 0; img = null; return; }
    img = await new Promise((ok) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null); i.src = shown.src; });
    paint();
    if (!img) return;
    const z = +$("sh-zoom").value;
    const at = areas.active ? areas.focus() : D.boxes.length ? [Math.min(...D.boxes.map((b) => b[0])), Math.min(...D.boxes.map((b) => b[1]))] : null;
    if (at) $("sh-scroll").scrollTo({ left: Math.max(0, at[0] * z - 40), top: Math.max(0, at[1] * z - 40) });
  }

  // the image as loaded (drawShown), with what goes over it: the boxes the board cuts, or a stage's areas
  function paint() {
    const c = $("sh-canvas"), cx = c.getContext("2d");
    if (!img) { c.width = c.height = 0; return; }
    const z = +$("sh-zoom").value;
    c.width = Math.round(img.width * z); c.height = Math.round(img.height * z);
    cx.imageSmoothingEnabled = false;
    cx.drawImage(img, 0, 0, c.width, c.height);
    if (areas.active) return areas.draw(cx, z, img);
    areas.draw(cx, z, img);
    cx.lineWidth = Math.max(1, Math.min(2, z));
    cx.strokeStyle = "#e5533d";
    for (const [x, y, w, h] of D.boxes) cx.strokeRect(x * z + 0.5, y * z + 0.5, w * z - 1, h * z - 1);
  }
  window.sheetsRedraw = paint;

  async function choose(file) {
    const r = await fetch("api/sheets/choose", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: sel, file }),
    });
    const out = await r.json();
    note = out.ok ? (file ? `Saved: ${sel} is ${file}.` : `Back to the suggested file.`) : out.error;
    shown = null;
    await load();
  }

  function tryFile(file) {
    shown = { src: fileUrl(file), label: file, file };
    note = "";
    renderForm();
    drawShown();
  }

  // --- events -----------------------------------------------------------------------

  $("sh-games").onclick = (e) => {
    const g = e.target.dataset.game;
    if (!g) return;
    GAME = g;
    window.studioShared.setGame(g);
    renderGames(); renderHave(); renderList();
  };
  $("sh-filter").oninput = renderList;
  $("sh-missing").onchange = renderList;
  $("sh-items").onclick = (e) => {
    const it = e.target.closest(".sh-item");
    if (!it) return;
    if (areas.dirty && it.dataset.id !== sel && !confirm("Leave without saving this map's areas?")) return;
    note = ""; pick(it.dataset.id);
  };
  $("sh-zoom").onchange = () => { const el = $("sh-scroll"), z0 = zoomWas, z = +$("sh-zoom").value;
    const mid = [(el.scrollLeft + el.clientWidth / 2) / z0, (el.scrollTop + el.clientHeight / 2) / z0];
    zoomWas = z; paint();
    el.scrollTo({ left: mid[0] * z - el.clientWidth / 2, top: mid[1] * z - el.clientHeight / 2 }); };
  let zoomWas = +$("sh-zoom").value;
  $("sh-form").addEventListener("click", (e) => {
    const cand = e.target.closest(".sh-cand");
    if (cand) return tryFile(cand.dataset.file);
    if (e.target.id === "sh-use") return choose(shown.file);
    if (e.target.id === "sh-reset") return choose(null);
    if (e.target.id === "sh-cancel") {
      const s = S.sheets.find((x) => x.id === sel);
      shown = s && s.here ? { src: sheetUrl(sel), label: s.file, file: null } : null;
      renderForm(); drawShown();
    }
  });
  $("sh-form").addEventListener("change", (e) => {
    if (e.target.id === "sh-any" && S.files.includes(e.target.value)) tryFile(e.target.value);
  });
  $("sh-auto").onclick = async () => {
    const out = await (await fetch("api/sheets/auto", { method: "POST" })).json();
    note = out.ok ? (out.matched.length
      ? `Matched ${out.matched.length}: ` + out.matched.map((m) => `${m.id} → ${m.file}`).join("; ")
      : "Nothing to match: every missing sheet's best file is a guess, or there are none missing.") : out.error;
    await load();
    if (!sel) { $("sh-form").innerHTML = `<div class="sp-form-body"><p class="small note">${esc(note)}</p></div>`; }
  };

  function onTab() {
    if (location.hash === "#sheets") { GAME = window.studioShared.game(GAME); load(); }
  }
  window.addEventListener("hashchange", onTab);
  onTab();
})();
