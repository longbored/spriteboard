// The Sheets tab: which image is which sprite sheet.
//
// Every sheet the board can use has an ID (smw/characters/mario). The list shows the stage
// maps by level (as the Scenes tab lists scenes: a level with several images opens to list
// them), then every other sheet by kind, and whether each is here and what it's for. A sheet's
// file is picked from the image browser (images.js, the same as the Games tab's), and
// tried before it's used: drawn with the boxes the board cuts from the sheet over it, so you
// can see it's the right one. Your choices go in sheets.json (over sheets.example.json, this
// repo's own names).
//
// A stage map also gets its areas (areas.js): the places on it, drawn over the image (for an SMW
// map, over its background, where the stage is see-through). A sheet has an image or it
// hasn't (sheets.example.json holds this repo's own associations, and yours go over them).
// Some stage images aren't maps but moving parts of a level (a platform, wall or layer that
// moves): they're listed under their level, marked, and have no areas.
(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const fileUrl = (path) => window.studioImages.fileUrl(path);
  const sheetUrl = (id) => "sheets/" + id.split("/").map(encodeURIComponent).join("/");

  let S = null;                  // /api/sheets
  let GAME = window.studioShared.game("SMW");       // (the studio's one choice, kept from page to page)
  let sel = null;                // the sheet picked
  let openLevel = null;          // the level whose images are listed under it (it has several)
  let noImage = null;            // a level picked that has no image: its id
  let D = null;                  // its detail: boxes, candidates
  let shown = null;              // {src, label, file}: what the canvas shows (its file, or one tried)
  let img = null, note = "";
  const areas = window.sheetAreas;
  const isStage = (id) => /^(smb1|smb3|smw)\/stages\//.test(id);
  const moving = (s) => !!s && s.role === "moving";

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
      && (!q || s.id.includes(q) || s.label.toLowerCase().includes(q) || (s.file || "").toLowerCase().includes(q) || s.uses.toLowerCase().includes(q)));
  }

  // (a sheet's label: a stage image's "name" from games.json / games.example.json, else worked out from its file's name; any other sheet's ID's last part)
  const byName = (a, b) => a.label.localeCompare(b.label, undefined, { numeric: true });
  const byId = (a, b) => a.id.localeCompare(b.id, undefined, { numeric: true });     // (a level's images: as the files are named)
  // what the form's heading calls it: a level's only image is the level itself, unless it was given a name
  const heading = (s) => {
    const lv = s.level && levelOf(s.level);
    return lv && !s.name && imagesOf(s.level).length === 1 ? lv.name : s.label;
  };
  const levelList = () => (S.worlds[GAME] || []).flatMap((w) => w.levels.map((lv) => ({ ...lv, world: w.name })));
  const levelOf = (id) => levelList().find((l) => l.id === id);
  // (a level's images: its maps by name, then its moving parts)
  const imagesOf = (lid, list = S.sheets.filter((s) => s.game === GAME)) => list.filter((s) => s.kind === "stages" && s.level === lid)
    .sort((a, b) => moving(a) - moving(b) || byId(a, b));

  // the stage maps by level, as the Scenes tab lists scenes; then the rest of the sheets by kind
  function renderList() {
    const mine = items(), filtered = !!$("sh-filter").value.trim() || $("sh-missing").checked;
    const known = new Set(levelList().map((l) => l.id));
    const levels = levelList().map((lv) => ({ key: lv.id, world: lv.world, name: lv.name, count: imagesOf(lv.id, mine).length,
      title: imagesOf(lv.id).length ? "" : "No image for this level yet" })).filter((lv) => !filtered || lv.count);
    const stages = mine.filter((s) => s.kind === "stages" && !known.has(s.level)).sort(byId);
    const them = imagesOf(openLevel, mine);
    const selLevel = sel && (S.sheets.find((x) => x.id === sel) || {}).level;
    const one = selLevel && imagesOf(selLevel, mine).length === 1;
    window.sceneList.render($("sh-levels"), {
      levels, open: openLevel && them.length > 1 ? openLevel : null,
      pieces: them.map((s) => ({ key: s.id, label: s.label, muted: moving(s), title: s.id,
        tags: moving(s) ? "moving part" : s.here ? "" : s.built ? "" : "no file" })),
      active: noImage || (one ? selLevel : sel), empty: "",
    });
    let html = "";
    if (stages.length) {
      html += `<h3 class="sl-world">Other maps <span class="muted">${stages.filter((s) => s.here).length}/${stages.length}</span></h3>`;
      html += stages.map(row).join("");
    }
    const byKind = {};
    for (const s of mine) if (s.kind !== "stages") (byKind[s.kind] ||= []).push(s);
    for (const kind of Object.keys(S.kinds)) {
      const list = byKind[kind];
      if (!list) continue;
      const here = list.filter((s) => s.here).length;
      html += `<h3>${esc(S.kinds[kind])} <span class="muted">${here}/${list.length}</span></h3>`;
      for (const s of list.sort((a, b) => (b.n > 0) - (a.n > 0) || byName(a, b))) html += row(s);
    }
    $("sh-items").innerHTML = html || (levels.length ? "" : `<p class="muted small">Nothing here${$("sh-missing").checked ? " missing" : ""}.</p>`);
    window.sceneList.reveal($("sh-levels"));
  }

  function row(s) {
    const mark = s.here ? "✓" : s.built ? "·" : "✗";
    return `<div class="side-item sh-item ${s.id === sel ? "on" : ""} ${s.here && !moving(s) ? "" : "missing"}" data-id="${esc(s.id)}"
      title="${esc(moving(s) ? "A moving part of its level: not used by the board yet" : s.uses || "not used by the board")}"><span><span class="sh-mark">${mark}</span> ${esc(s.label)}${moving(s) ? ` <span class="muted">moving part</span>` : ""}</span>
      <span class="muted">${s.n || ""}</span></div>`;
  }

  async function pick(id, keepShown = false) {
    sel = id;
    noImage = null;
    D = await (await fetch("api/sheets/detail?id=" + encodeURIComponent(id))).json();
    const s = S.sheets.find((x) => x.id === id);
    if (s && s.level && imagesOf(s.level).length > 1) openLevel = s.level;
    if (!keepShown || !shown) shown = s && s.here ? { src: sheetUrl(id), label: s.file, file: null } : null;
    if (isStage(id) && s && s.here && !moving(s)) { if (!areas.active || !keepShown) await areas.open(id); } else areas.close();
    $("sh-canvas").hidden = false;
    renderList();
    renderForm();
    await drawShown();
  }

  // a level that has no image: say so, and where to give it one
  function pickNone(lid) {
    sel = null; D = null; shown = null; img = null; noImage = lid;
    areas.close();
    const lv = levelOf(lid);
    $("sh-title").textContent = lv ? lv.name : "Pick a sheet";
    $("sh-canvas").width = $("sh-canvas").height = 0;
    $("sh-form").innerHTML = `<div class="sp-form-body"><div class="sp-head"><h3>${esc(lv ? lv.name : lid)}</h3><span class="muted">${esc(lv ? lv.world : "")}</span></div>
      <p class="small">No image for this level yet — pick one in the <a href="#games" id="sh-togames">Games tab's Images</a>.</p>
      <p class="small muted">Nothing needs it: the board only uses a level's map if it has scenes cut from it.</p></div>`;
    renderList();
  }

  function renderForm() {
    const s = S.sheets.find((x) => x.id === sel);
    if (!s) { $("sh-form").innerHTML = ""; return; }
    areas.live = !(shown && shown.file);       // (trying another file: not the areas, they're on the one in use)
    $("sh-title").textContent = s.id;
    const where = s.file
      ? `Its image: <code>${esc(s.file)}</code> ${s.here ? "✓" : `<span class="warn">not in your sprites folder</span>`}`
      : `<span class="warn">No image yet</span> <span class="muted">— nothing needs it unless it's listed as used.</span>`;
    const trying = shown && shown.file && shown.file !== s.file;
    const lv = s.level && levelOf(s.level);
    const ar = areas.html();                 // (a stage map: its areas first, its image in a fold)
    const part = moving(s)
      ? `<p class="small note">A moving part of <strong>${esc(lv ? lv.name : s.level || "its level")}</strong>: not used by the board yet.</p>` : "";
    $("sh-form").innerHTML = `<div class="sp-form-body">
      <div class="sp-head"><h3>${esc(heading(s))}</h3><span class="muted">${esc(moving(s) ? "Moving part" : S.kinds[s.kind] || s.kind)}</span></div>
      ${part || `<p class="small">${s.uses ? `For ${esc(s.uses)}.` : `<span class="muted">Not used by the board (yet): nothing needs it.</span>`}
        ${lv ? ` It's the map of <strong>${esc(lv.name)}</strong>.` : ""}</p>`}
      ${ar || nameField(s)}
      ${ar ? `<details class="sp-sec" ${trying ? "open" : ""}><summary><strong class="small">Its image</strong></summary>` : ""}
      ${s.built ? `<p class="small">Made here, from the other sheets, by <code>${esc(s.built)}</code>.</p>` : ""}
      <p class="small">${where}</p>
      ${trying ? `<div class="row"><button id="sh-use" class="primary">Use ${esc(shown.file.split("/").pop())}</button>
        <button id="sh-cancel">Cancel</button></div>` : ""}
      ${s.built ? "" : `<div class="row"><button id="sh-choose" title="Look through the game's images and try one">Choose an image…</button>
        ${s.file ? `<button id="sh-reset" title="Take the image off this sheet">Remove</button>` : ""}</div>`}
      ${note ? `<p class="small note">${esc(note)}</p>` : ""}
      ${s.built ? "" : `<div class="sp-sec">${D.page ? `<a class="small" href="${esc(D.page)}" target="_blank" rel="noopener">Find it on The Spriters Resource ↗</a>` : ""}</div>`}
      ${ar ? `</details>` : ""}
    </div><div class="sp-actions" id="ar-actions" hidden></div>`;
    areas.render();
  }

  // a stage image's name (its label within its level): the areas' panel has it for a map; a moving part (or an image not here) has this
  function nameField(s) {
    if (!isStage(s.id)) return "";
    const to = localStorage.getItem("levelsSaveTo") || "mine";
    return `<div class="sp-sec"><strong class="small">Name</strong>
      <p class="small muted">What this image is called within its level (Sheets, Scenes and Live lists): '(1/3)', 'Sub area'. Empty: worked out from the file's name.</p>
      <div class="row"><input type="text" id="sh-name" value="${esc(s.name)}" placeholder="${esc(s.label)}">
        <button id="sh-name-save" class="primary" disabled>Save name</button>
        <label class="small" for="sh-name-to">to</label>
        <select id="sh-name-to"><option value="mine" ${to === "mine" ? "selected" : ""}>my games.json</option>
          <option value="repo" ${to === "repo" ? "selected" : ""}>the repo's games.example.json</option></select></div></div>`;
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
    if ($("sh-bg").checked) areas.drawBackground(cx, z, img);       // (an SMW map: behind it, where it's see-through)
    cx.drawImage(img, 0, 0, c.width, c.height);
    if (areas.active) return areas.draw(cx, z, img);
    areas.draw(cx, z, img);
    cx.lineWidth = Math.max(1, Math.min(2, z));
    cx.strokeStyle = "#e5533d";
    for (const [x, y, w, h] of D.boxes) cx.strokeRect(x * z + 0.5, y * z + 0.5, w * z - 1, h * z - 1);
  }
  window.sheetsRedraw = paint;

  async function choose(file) {
    const r = await fetch(file ? "api/sheets/choose" : "api/images/unassociate", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(file ? { id: sel, file } : { sheet: sel }),
    });
    const out = await r.json();
    note = out.ok ? (file ? `Saved: ${sel} is ${file}.` : `${sel} has no image now.`) : out.error;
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
    openLevel = null;
    renderGames(); renderHave(); renderList();
  };
  $("sh-filter").oninput = renderList;
  $("sh-missing").onchange = renderList;
  $("sh-bg").checked = localStorage.getItem("sheetsBackground") !== "0";
  $("sh-bg").onchange = () => { localStorage.setItem("sheetsBackground", $("sh-bg").checked ? "1" : "0"); paint(); };
  const leaving = (id) => !(areas.dirty && id !== sel) || confirm("Leave without saving this map's areas?");
  $("sh-items").onclick = (e) => {
    const it = e.target.closest(".sh-item");
    if (!it || !leaving(it.dataset.id)) return;
    note = ""; pick(it.dataset.id);
  };
  window.sceneList.listen($("sh-levels"), {
    onLevel(lid) {
      const them = imagesOf(lid);
      if (!them.length) { if (leaving(null)) { note = ""; pickNone(lid); } return; }
      if (them.length === 1) { if (leaving(them[0].id)) { note = ""; pick(them[0].id); } return; }
      openLevel = openLevel === lid ? null : lid;           // (several images: it opens to list them)
      if (openLevel && !them.some((s) => s.id === sel)) { if (leaving(them[0].id)) { note = ""; pick(them[0].id); } else openLevel = null; }
      else renderList();
    },
    onPiece(id) { if (leaving(id)) { note = ""; pick(id); } },
  });
  $("sh-zoom").onchange = () => { const el = $("sh-scroll"), z0 = zoomWas, z = +$("sh-zoom").value;
    const mid = [(el.scrollLeft + el.clientWidth / 2) / z0, (el.scrollTop + el.clientHeight / 2) / z0];
    zoomWas = z; paint();
    el.scrollTo({ left: mid[0] * z - el.clientWidth / 2, top: mid[1] * z - el.clientHeight / 2 }); };
  let zoomWas = +$("sh-zoom").value;
  $("sh-form").addEventListener("input", (e) => {
    if (e.target.id !== "sh-name") return;
    const s = S.sheets.find((x) => x.id === sel);
    $("sh-name-save").disabled = e.target.value.trim() === (s ? s.name : "");
  });
  $("sh-form").addEventListener("click", async (e) => {
    if (e.target.id === "sh-choose") {
      const s = S.sheets.find((x) => x.id === sel);
      return window.studioImages.modal({ game: s ? s.game : GAME, title: `An image for ${sel}`, onPick: tryFile });
    }
    if (e.target.id === "sh-name-save") {
      const to = $("sh-name-to").value;
      localStorage.setItem("levelsSaveTo", to);
      const out = await (await fetch("api/sheets/name/save", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sheet: sel, name: $("sh-name").value, to }) })).json();
      note = out.ok ? `Saved the name to ${to === "mine" ? "games.json" : "games.example.json"}.` : out.error;
      return load();
    }
    if (e.target.id === "sh-togames") { sessionStorage.setItem("gamesSection", "images"); return; }
    if (e.target.id === "sh-use") return choose(shown.file);
    if (e.target.id === "sh-reset") return choose(null);
    if (e.target.id === "sh-cancel") {
      const s = S.sheets.find((x) => x.id === sel);
      shown = s && s.here ? { src: sheetUrl(sel), label: s.file, file: null } : null;
      renderForm(); drawShown();
    }
  });

  // another tab sends one here (the Games tab's images): by its sheet ID
  window.studioSheets = {
    async open(id) {
      if (!S) await load();
      const s = S.sheets.find((x) => x.id === id);
      if (!s) return;
      GAME = s.game;
      window.studioShared.setGame(GAME);
      renderGames(); renderHave();
      note = "";
      location.hash = "#sheets";
      await pick(id);
    },
  };

  function onTab() {
    if (location.hash === "#sheets") { GAME = window.studioShared.game(GAME); load(); }
  }
  window.addEventListener("hashchange", onTab);
  onTab();
})();
