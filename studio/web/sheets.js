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
// map, over its background, where the stage is see-through). The same file draws and edits the
// map's marks (its level's doors, pipes, nets and Grinder line). A sheet has an image or it
// hasn't (sheets.example.json holds this repo's own associations, and yours go over them).
// Some stage images aren't maps but moving parts of a level (a platform, wall or layer that
// moves): they're listed under their level, marked, and have no areas but a "motion" (how they move
// over their map: edited here, saved to games.json or games.example.json). A moving part is shown over
// its map at an offset set with a slider; a map that has one can draw it at its start (the Moving part box).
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
  let view = null;               // a moving part's picture: {motion, base (its map's image), sky} or a map's {motion, part (its image)}
  let M = null;                  // the motion being edited (a moving part selected): a copy of its saved one
  let mvOff = 0;                 // the offset the moving part is shown at, along its axis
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
    const page = S.pages[GAME], maps = S.maps_pages[GAME];
    $("sh-have").innerHTML = (lack.length
      ? `<strong>Not enough for a scene yet:</strong> no ${lack.join(", no ")}.`
      : `<strong>Enough for the board to run.</strong>`)
      + ` <span class="muted">Sheets are looked for in ${esc(S.dir)}.</span>`
      + (page ? ` <a href="${esc(page)}" target="_blank" rel="noopener">${GAME} on The Spriters Resource ↗</a>` : "")
      + (maps ? ` <a href="${esc(maps)}" target="_blank" rel="noopener">${GAME}'s level maps ↗</a>` : "");
  }

  function items() {
    const q = $("sh-filter").value.trim().toLowerCase();
    const missing = $("sh-missing").checked;
    return S.sheets.filter((s) => s.game === GAME
      && (!missing || (!s.here && !s.built))
      && (!q || s.id.includes(q) || s.label.toLowerCase().includes(q) || (s.file || "").toLowerCase().includes(q) || s.uses.toLowerCase().includes(q)));
  }

  // (a sheet's label: its "name" from games.json / games.example.json; else, for a stage image, worked out from its file's name; else its ID's last part)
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
      title="${esc(moving(s) ? "A moving part of its level: a scene on its map can have it placed; the board does not animate it" : s.uses || "not used by the board")}"><span><span class="sh-mark">${mark}</span> ${esc(s.label)}${moving(s) ? ` <span class="muted">moving part</span>` : ""}</span>
      <span class="muted">${s.n || ""}</span></div>`;
  }

  async function pick(id, keepShown = false) {
    sel = id;
    noImage = null;
    D = await (await fetch("api/sheets/detail?id=" + encodeURIComponent(id))).json();
    const s = S.sheets.find((x) => x.id === id);
    if (s && s.level && imagesOf(s.level).length > 1) openLevel = s.level;
    M = s && moving(s) ? motionDraft(s) : null;
    mvOff = M && M.start || 0;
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
      ? `<p class="small note">A moving part of <strong>${esc(lv ? lv.name : s.level || "its level")}</strong>: a scene on its map places it (the Scenes tab's Moving part). The board keeps it still, except that water drifts and can rise and fall.</p>` : "";
    $("sh-form").innerHTML = `<div class="sp-form-body">
      <div class="sp-head"><h3>${esc(heading(s))}</h3><span class="muted">${esc(moving(s) ? "Moving part" : S.kinds[s.kind] || s.kind)}</span></div>
      ${part || `<p class="small">${s.uses ? `For ${esc(s.uses)}.` : `<span class="muted">Not used by the board (yet): nothing needs it.</span>`}
        ${lv ? ` It's the map of <strong>${esc(lv.name)}</strong>.` : ""}</p>`}
      ${ar || nameField(s)}
      ${moving(s) ? motionHtml(s) : ""}
      ${ar ? `<details class="sp-sec" ${trying ? "open" : ""}><summary><strong class="small">Its image</strong></summary>` : ""}
      ${s.built ? `<p class="small">Made here, from the other sheets, by <code>${esc(s.built)}</code>.</p>` : ""}
      <p class="small">${where}</p>
      ${trying ? `<div class="row"><button id="sh-use" class="primary">Use ${esc(shown.file.split("/").pop())}</button>
        <button id="sh-cancel">Cancel</button></div>` : ""}
      ${s.built ? "" : `<div class="row"><button id="sh-choose" title="Look through the game's images and try one">Choose an image…</button>
        ${s.file ? `<button id="sh-reset" title="Take the image off this sheet">Remove</button>` : ""}</div>`}
      ${note ? `<p class="small note">${esc(note)}</p>` : ""}
      ${s.built ? "" : `<div class="sp-sec">${D.page ? `<a class="small" href="${esc(D.page)}" target="_blank" rel="noopener">${D.maps ? `Get ${GAME}'s level maps` : "Find it on The Spriters Resource"} ↗</a>` : ""}</div>`}
      ${ar ? `</details>` : ""}
    </div><div class="sp-actions" id="ar-actions" hidden></div>`;
    areas.render();
  }

  // a sheet's name (a stage image's label within its level, any other sheet's display name): the areas' panel has it for a map; every other sheet (a moving part, an image not here) has this
  function nameField(s) {
    const stage = isStage(s.id);
    const to = localStorage.getItem("levelsSaveTo") || "mine";
    return `<div class="sp-sec"><strong class="small">Name</strong>
      <p class="small muted">${stage ? "What this image is called within its level (Sheets, Scenes and Live lists): '(1/3)', 'Sub area'. Empty: worked out from the file's name."
        : "What this sheet is called (the Sheets list and heading, the Games tab, the Sprites tab's sheet menu). Empty: the last part of its ID."}</p>
      <div class="row"><input type="text" id="sh-name" value="${esc(s.name)}" placeholder="${esc(s.label)}">
        <button id="sh-name-save" class="primary" disabled>Save name</button>
        <label class="small" for="sh-name-to">to</label>
        <select id="sh-name-to"><option value="mine" ${to === "mine" ? "selected" : ""}>my games.json</option>
          <option value="repo" ${to === "repo" ? "selected" : ""}>the repo's games.example.json</option></select></div></div>`;
  }

  const loadImg = (src) => new Promise((ok) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null); i.src = src; });
  const sheetOf = (id) => S.sheets.find((x) => x.id === id);

  // what goes with the image: a moving part is shown on its map; a map that has a moving part can show it
  async function loadView() {
    view = null;
    const s = sheetOf(sel);
    if (!s) return;
    if (moving(s) && M && M.of) {
      const map = sheetOf(M.of);
      view = { motion: M, base: map && map.here ? await loadImg(sheetUrl(M.of)) : null, sky: (map && map.of_sky) || [0, 96, 184] };
    } else if (s.part && sheetOf(s.part) && sheetOf(s.part).here) {
      const p = sheetOf(s.part);
      view = { motion: p.motion, part: await loadImg(sheetUrl(p.id)) };
    }
    $("sh-mv-lbl").hidden = !(view && view.part);
  }

  // --- a moving part's motion ---------------------------------------------------------------

  const MOTION_KEYS = ["of", "kind", "layer", "axis", "range", "start", "path", "drift", "about"];
  const ordered = (m) => Object.fromEntries(MOTION_KEYS.filter((k) => m[k] !== undefined).map((k) => [k, m[k]]));
  function motionDraft(s) {
    if (s.motion) return JSON.parse(JSON.stringify(s.motion));
    const mine = S.sheets.find((x) => x.game === s.game && x.kind === "stages" && !moving(x) && x.level === s.level);
    return { of: mine ? mine.id : "", kind: "slide", layer: "behind", axis: "y", range: [0, 0], start: 0, about: "" };
  }
  // the draft as it would be saved (a still has no axis, range or start)
  function motionOut() {
    const m = { ...M };
    if (m.kind === "still") { delete m.axis; delete m.range; delete m.start; delete m.path; }
    if (!m.path || !m.path.length) delete m.path;
    if (m.layer !== "front" || !Number.isFinite(m.drift) || m.drift === 0) delete m.drift;      // (only a front part's texture drifts)
    if (!(m.about || "").trim()) delete m.about; else m.about = m.about.trim().replace(/\s+/g, " ");
    return ordered(m);
  }
  const motionDirty = () => { const s = sheetOf(sel); return !!M && JSON.stringify(motionOut()) !== JSON.stringify(ordered(s.motion || {})); };
  function motionError() {
    if (!M.of) return "Pick the map it moves over.";
    if (M.drift !== undefined && !Number.isFinite(M.drift)) return "The drift is a number of px a game frame.";
    if (M.kind === "still") return "";
    const [lo, hi] = M.range;
    if (![lo, hi, M.start].every(Number.isFinite)) return "The range and start are numbers.";
    if (lo > hi) return "The range's smallest offset is more than its largest.";
    if (M.start < lo || M.start > hi) return "Start is outside the range.";
    return "";
  }
  function motionHtml(s) {
    const to = localStorage.getItem("levelsSaveTo") || "mine", still = M.kind === "still";
    const maps = S.sheets.filter((x) => x.game === s.game && x.kind === "stages" && !moving(x) && (x.level === s.level || x.id === M.of)).sort(byId);
    const sel_ = (id, pairs, v) => `<select id="${id}">${pairs.map(([k, l]) => `<option value="${esc(k)}" ${k === v ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>`;
    const [lo, hi] = M.range || [0, 0];
    return `<div class="sp-sec" id="mv-sec"><strong class="small">Motion</strong>
      <p class="small muted">How this part moves over its map: the whole image shifts together along one axis. A scene (Scenes tab) picks one offset in the range; the board doesn't animate it, except a tide part (a scene can have its water rise and fall) and a front part with a drift (its ripples slide across).</p>
      <div class="sp-grid">
        <label for="mv-of">Moves over</label>
        <div>${sel_("mv-of", [["", "(pick a map)"], ...maps.map((m) => [m.id, m.label])], M.of)}
          ${M.of && sheetOf(M.of) ? `<a href="#sheets" class="small" id="mv-goto">open the map</a>` : ""}</div>
        <label for="mv-kind">Kind</label>
        ${sel_("mv-kind", [["slide", "slide: a solid stage part that shifts"], ["tide", "tide: water that rises and falls"], ["still", "still: never moves"]], M.kind)}
        <label for="mv-layer">Drawn</label>
        ${sel_("mv-layer", [["behind", "behind the stage, over the background"], ["front", "in front of everything"]], M.layer)}
        ${M.layer === "front" ? `<label for="mv-drift">Drift</label>
        <input type="number" step="any" id="mv-drift" value="${M.drift ?? ""}" placeholder="none" title="px a game frame its texture slides across relative to the stage (-1: left, as SMW's water ripples): the board draws it itself over everything, drifting, and the build leaves it out of the scene's tiles">` : ""}
        ${still ? "" : `<label for="mv-axis">Axis</label>
        ${sel_("mv-axis", [["x", "across (x)"], ["y", "down (y)"]], M.axis)}
        <label>Range</label>
        <div class="sp-xywh"><label>from <input type="number" id="mv-min" value="${lo}"></label><label>to <input type="number" id="mv-max" value="${hi}"></label></div>
        <label for="mv-start">Start</label>
        <input type="number" id="mv-start" value="${M.start ?? 0}" title="Where the game has it when the level loads: a scene's default">
        <label for="mv-path">Path</label>
        <textarea id="mv-path" rows="3" placeholder="optional: [[camera x, offset], ...]" title="The game's offset by the camera's left edge (a scene at x is at camera x - 96); the Scenes tab's 'The game's, here'">${esc(M.path ? JSON.stringify(M.path) : "")}</textarea>`}
        <label for="mv-about">About</label>
        <textarea id="mv-about" rows="3" placeholder="one plain sentence: what the player sees and how it moves">${esc(M.about || "")}</textarea>
      </div>
      ${still ? `<p class="small muted">It never moves: shown at 0, 0 over its map.</p>` : `<div class="row mv-show"><label class="small" for="mv-off">Shown at</label>
        <input type="range" id="mv-off" min="${lo}" max="${hi}" value="${mvOff}" style="flex:1"><input type="number" id="mv-offn" value="${mvOff}" style="width:64px">
        <button id="mv-tostart" title="Show it where the game starts it">Start</button></div>`}
      <p class="small warn" id="mv-err">${esc(motionError())}</p>
      <div class="row"><button id="mv-save" class="primary" ${motionDirty() && !motionError() ? "" : "disabled"}>Save motion</button>
        <label class="small" for="mv-to">to</label>
        <select id="mv-to"><option value="mine" ${to === "mine" ? "selected" : ""}>my games.json</option>
          <option value="repo" ${to === "repo" ? "selected" : ""}>the repo's games.example.json</option></select>
        <button id="mv-revert" ${motionDirty() ? "" : "disabled"}>Revert</button></div>
    </div>`;
  }
  // a field changed: the draft takes it; the picture (and the buttons) follow
  function motionEdited(ev) {
    const id = ev.target.id, v = ev.target.value;
    if (id === "mv-min") M.range = [parseInt(v, 10), M.range[1]];
    else if (id === "mv-max") M.range = [M.range[0], parseInt(v, 10)];
    else if (id === "mv-start") M.start = parseInt(v, 10);
    else if (id === "mv-about") M.about = v;
    else if (id === "mv-drift") { if (v.trim() === "") delete M.drift; else M.drift = parseFloat(v); }
    else if (id === "mv-path") {
      try { const p = JSON.parse(v || "[]"); if (Array.isArray(p)) M.path = p; } catch (e) { return; }
    } else if (id === "mv-off" || id === "mv-offn") {
      mvOff = parseInt(v, 10) || 0;
      if ($("mv-off") && $("mv-off").value !== String(mvOff)) $("mv-off").value = mvOff;
      if ($("mv-offn") && $("mv-offn").value !== String(mvOff) && id === "mv-off") $("mv-offn").value = mvOff;
      return paint();
    } else return;
    if ($("mv-off") && Number.isFinite(M.range[0]) && Number.isFinite(M.range[1])) { $("mv-off").min = M.range[0]; $("mv-off").max = M.range[1]; }
    motionButtons(); paint();
  }
  function motionButtons() {
    $("mv-err").textContent = motionError();
    $("mv-save").disabled = !motionDirty() || !!motionError();
    $("mv-revert").disabled = !motionDirty();
  }
  async function motionPicked(ev) {                       // a menu changed: the form may change shape
    const id = ev.target.id, v = ev.target.value;
    if (id === "mv-of") M.of = v;
    else if (id === "mv-kind") { M.kind = v; if (v !== "still") { M.axis ||= "y"; M.range ||= [0, 0]; M.start ??= 0; } }
    else if (id === "mv-layer") M.layer = v;
    else if (id === "mv-axis") M.axis = v;
    else return;
    if (id === "mv-of") await loadView();
    renderForm(); paint();
  }
  async function motionSave() {
    const to = $("mv-to").value;
    localStorage.setItem("levelsSaveTo", to);
    const out = await (await fetch("api/sheets/motion/save", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sheet: sel, motion: motionOut(), to }) })).json();
    note = out.ok ? `Saved its motion to ${to === "mine" ? "games.json" : "games.example.json"}.${out.rebuild ? " Build scenes (Scenes tab) to put it in the built scenes." : ""}${out.note ? " " + out.note : ""}` : out.error;
    if (out.ok) await load(); else renderForm();
  }

  async function drawShown() {
    const c = $("sh-canvas");
    if (!shown) { c.width = c.height = 0; img = null; return; }
    img = await loadImg(shown.src);
    await loadView();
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
    // a moving part is drawn over its map (the map's size, the part at its offset); a map with a moving part has it at its start
    const over = view && view.base !== undefined ? view : null;
    const mv = view && (over ? { part: img, off: +mvOff } : $("sh-mv").checked ? { part: view.part, off: view.motion.start || 0 } : null);
    const base = over ? over.base || img : img;
    c.width = Math.round(base.width * z); c.height = Math.round(base.height * z);
    cx.imageSmoothingEnabled = false;
    if (over) { if ($("sh-bg").checked) { cx.fillStyle = `rgb(${over.sky})`; cx.fillRect(0, 0, c.width, c.height); } }
    else if ($("sh-bg").checked) areas.drawBackground(cx, z, img);       // (an SMW map: behind it, where it's see-through)
    const put = () => {
      if (!mv || !mv.part) return;
      const m = view.motion;
      cx.drawImage(mv.part, (m.axis === "x" ? mv.off : 0) * z, (m.axis === "y" ? mv.off : 0) * z, mv.part.width * z, mv.part.height * z);
    };
    const front = view && view.motion.layer === "front";
    if (!front) put();
    cx.drawImage(base, 0, 0, base.width * z, base.height * z);
    if (front) put();
    if (over) return;
    areas.drawFront(cx, z, img);                            // (fish or mist, over everything)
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
  const leaving = (id) => !(areas.dirty && id !== sel) || confirm("Leave without saving this map's changes (its areas, name, background or marks)?");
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
  $("sh-form").addEventListener("input", (e) => { if (M && e.target.closest("#mv-sec")) motionEdited(e); });
  $("sh-form").addEventListener("change", (e) => {
    if (!M || !e.target.closest("#mv-sec")) return;
    if (e.target.id === "mv-offn") return motionEdited(e);
    if (e.target.tagName === "SELECT" && e.target.id !== "mv-to") motionPicked(e);
    else if (e.target.id === "mv-min" || e.target.id === "mv-max") renderForm();
  });
  $("sh-mv").onchange = paint;
  $("sh-form").addEventListener("click", async (e) => {
    if (e.target.id === "mv-save") return motionSave();
    if (e.target.id === "mv-revert") { M = motionDraft(sheetOf(sel)); mvOff = M.start || 0; await loadView(); renderForm(); return paint(); }
    if (e.target.id === "mv-tostart") { mvOff = M.start || 0; renderForm(); return paint(); }
    if (e.target.id === "mv-goto") { e.preventDefault(); const to = M.of; note = ""; return pick(to); }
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
