// The Games tab: everything about a game in one place.
//
// Its details (name, images folder, page on The Spriters Resource), its worlds and levels
// in order (rename, add, take out, move, give each its group), its groups of look-alike
// levels with their pools of enemies, its enemies and heroes (read-only: they live in
// mario.json and characters.json, the Sprites tab edits them), and a browser of its images
// with what each is for. Saved to games.json (yours) or games.example.json (the repo's):
// studio/tabs/games.py has the rules; spriteboard/mario/levels.py has the shape.
//
// The Moves tab keeps the "gm-" prefix and /api/games (tuning); this one is "ga-" and /api/catalog.
(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const SECTIONS = [["details", "Details"], ["worlds", "Worlds & levels"], ["groups", "Groups"], ["enemies", "Enemies & heroes"], ["images", "Images"]];
  const EDITED = ["details", "worlds", "groups"];       // the sections that are saved

  let GAME = window.studioShared.game("SMB3");
  let G = null;                  // /api/catalog: the game as saved
  let D = null;                  // the draft: what the page has changed
  let saved = "";                // the draft as it was when loaded (JSON), to tell if it's changed
  let section = localStorage.getItem("gamesSection") || "details";
  let status = { text: "", kind: "" };
  let images = null, shown = null, info = null;       // the image browser, the image picked and what it's for
  const saveTo = () => localStorage.getItem("levelsSaveTo") || "mine";
  const clone = (o) => JSON.parse(JSON.stringify(o));
  const dirty = () => !!D && JSON.stringify(D) !== saved;
  const slug = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");

  async function load(game = GAME) {
    const r = await (await fetch("api/catalog?game=" + encodeURIComponent(game))).json();
    if (r.error) { status = { text: r.error, kind: "err" }; return render(); }
    G = r;
    D = { name: G.name, images: G.images, page: G.page,
          worlds: G.worlds.map((w) => ({ name: w.name, levels: w.levels.map((l) => ({ id: l.id, name: l.name, group: l.group })) })),
          groups: Object.fromEntries(Object.entries(G.groups).map(([k, g]) => [k, { name: g.name, indoor: g.indoor, about: g.about, enemies: { ...g.enemies } }])) };
    saved = JSON.stringify(D);
    render();
  }

  // --- the page ----------------------------------------------------------------------

  function render() {
    $("ga-games").innerHTML = window.studioShared.GAMES.map((g) => `<button data-game="${g}" class="${g === GAME ? "on" : ""}">${g}</button>`).join("");
    if (!G) return;
    const count = { worlds: G.worlds.reduce((n, w) => n + w.levels.length, 0), groups: Object.keys(G.groups).length,
      enemies: G.enemies.length };
    $("ga-sections").innerHTML = SECTIONS.map(([k, name]) => `<button class="side-item ${k === section ? "on" : ""}" data-section="${k}">
      <span>${name}</span><span class="muted">${count[k] ?? ""}</span></button>`).join("");
    $("ga-title").textContent = `${G.name} · ${SECTIONS.find((s) => s[0] === section)[1]}`;
    $("ga-savebar").hidden = !EDITED.includes(section);
    $("ga-to").value = saveTo();
    $("ga-save").disabled = $("ga-revert").disabled = !dirty();
    const st = $("ga-status");
    st.textContent = dirty() && !status.text ? "Not saved yet." : status.text;
    st.className = "status " + (status.kind || "");
    const main = $("ga-main");
    if (section !== "images") { images = null; main.classList.remove("ga-imaging"); }
    ({ details, worlds, groups, enemies, images: imagesSection })[section](main);
  }

  const touch = () => { status = { text: "", kind: "" }; $("ga-save").disabled = $("ga-revert").disabled = !dirty();
    $("ga-status").textContent = dirty() ? "Not saved yet." : ""; $("ga-status").className = "status"; };

  // --- details ------------------------------------------------------------------------

  function details(el) {
    el.innerHTML = `<h3>${esc(G.name)}</h3>
      <div class="ga-field"><label for="ga-name">Name</label><input id="ga-name" type="text" value="${esc(D.name)}"></div>
      <div class="ga-field"><label for="ga-folder">Images folder</label><div>
        <input id="ga-folder" type="text" value="${esc(D.images)}" placeholder="e.g. ${esc(GAME)}">
        <div class="small" id="ga-folder-note">${folderNote()}</div></div></div>
      <div class="ga-field"><label for="ga-page">Spriters Resource</label><div>
        <input id="ga-page" type="text" value="${esc(D.page)}" placeholder="https://www.spriters-resource.com/…">
        <div class="small">${D.page ? `<a href="${esc(D.page)}" target="_blank" rel="noopener">Open the game's page ↗</a> ` : ""}Where its sheets can be downloaded (in a browser: the site doesn't take scripts).</div></div></div>
      <p class="small muted">The images folder is inside your sprites folder (${esc(G.dir)}). The studio's image browser (the Images section here, and “Choose an image…” in the Sheets tab) looks in it.</p>`;
  }

  function folderNote() {
    if (!D.images) return `<span class="muted">No folder: the browser shows everything in your sprites folder.</span>`;
    if (D.images !== G.images) return `<span class="muted">Checked when it's saved.</span>`;
    return G.folder_here ? `<span class="ga-ok">✓ Found in your sprites folder.</span>` : `<span class="ga-warn">No folder of that name in ${esc(G.dir)}.</span>`;
  }

  // --- worlds and levels ----------------------------------------------------------------

  function worlds(el) {
    const opts = (cur) => `<option value="">(no group)</option>` + Object.entries(D.groups)
      .map(([id, g]) => `<option value="${esc(id)}" ${id === cur ? "selected" : ""}>${esc(g.name)}</option>`).join("");
    const info = (id) => G.worlds.flatMap((w) => w.levels).find((l) => l.id === id);
    el.innerHTML = `<p class="small muted">Worlds and their levels, in the order the game has them. A level's id stays the same when you rename it
      (that's what mario.json points at), so nothing is orphaned. A level something uses can't be taken out.</p>`
      + D.worlds.map((w, wi) => `<div class="ga-world" data-w="${wi}">
        <div class="ga-world-head"><input type="text" class="ga-wname" value="${esc(w.name)}" aria-label="World name">
          <button class="ga-mini" data-act="w-up" title="Earlier" ${wi ? "" : "disabled"}>↑</button>
          <button class="ga-mini" data-act="w-down" title="Later" ${wi < D.worlds.length - 1 ? "" : "disabled"}>↓</button>
          <button class="ga-mini" data-act="w-del" title="Take out this world (it has to be empty)">×</button></div>
        ${w.levels.map((l, li) => { const i = info(l.id); return `<div class="ga-level" data-l="${li}">
          <input type="text" class="ga-lname" value="${esc(l.name)}" aria-label="Level name">
          <select class="ga-lgroup" aria-label="Group">${opts(l.group)}</select>
          <span><button class="ga-mini" data-act="l-up" title="Earlier" ${li ? "" : "disabled"}>↑</button>
            <button class="ga-mini" data-act="l-down" title="Later" ${li < w.levels.length - 1 ? "" : "disabled"}>↓</button></span>
          <span><select class="ga-lworld" title="Move to another world" aria-label="World">${D.worlds.map((x, xi) =>
            `<option value="${xi}" ${xi === wi ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select>
            <button class="ga-mini" data-act="l-del" title="Take this level out">×</button></span>
          <div class="ga-id muted">${esc(l.id)}${i && i.images.length ? ` · ${i.images.length} image${i.images.length > 1 ? "s" : ""}` : ""}${i && i.users.length ? ` · used by ${esc(i.users.slice(0, 2).join(", "))}${i.users.length > 2 ? "…" : ""}` : ""}</div>
        </div>`; }).join("")}
        <div><button class="ga-mini" data-act="l-add">+ Add a level</button></div>
      </div>`).join("")
      + `<div><button data-act="w-add">+ Add a world</button></div>`;
  }

  function worldAct(act, wi, li, target) {
    const w = D.worlds[wi], swap = (a, i, j) => { [a[i], a[j]] = [a[j], a[i]]; };
    if (act === "w-up") swap(D.worlds, wi, wi - 1);
    else if (act === "w-down") swap(D.worlds, wi, wi + 1);
    else if (act === "w-del") {
      if (w.levels.length) return say(`${w.name} still has levels: move or take them out first.`);
      D.worlds.splice(wi, 1);
    } else if (act === "w-add") {
      const name = (prompt("Name of the new world (like World 9 or Special)") || "").trim();
      if (!name) return;
      if (D.worlds.some((x) => x.name === name)) return say(`There's a world called ${name} already.`);
      D.worlds.push({ name, levels: [] });
    } else if (act === "l-add") {
      const name = (prompt(`Name of the new level in ${w.name} (like 9-1 or Forest Secret)`) || "").trim();
      if (!name) return;
      const taken = new Set([...D.worlds.flatMap((x) => x.levels.map((l) => l.id)), ...G.worlds.flatMap((x) => x.levels.map((l) => l.id))]);
      let id = `${GAME.toLowerCase()}-${slug(name) || "level"}`, n = 1;
      while (taken.has(id)) id = `${GAME.toLowerCase()}-${slug(name) || "level"}-${++n}`;
      w.levels.push({ id, name, group: "" });
    } else if (act === "l-up") swap(w.levels, li, li - 1);
    else if (act === "l-down") swap(w.levels, li, li + 1);
    else if (act === "l-del") {
      const l = w.levels[li], was = G.worlds.flatMap((x) => x.levels).find((x) => x.id === l.id);
      if (was && was.users.length) return say(`${l.name} can't be taken out: it's used by ${was.users.slice(0, 4).join(", ")}.`);
      w.levels.splice(li, 1);
    } else if (act === "l-move") {
      const [l] = w.levels.splice(li, 1);
      D.worlds[+target].levels.push(l);
    }
    status = { text: "", kind: "" };
    render();
  }

  function say(text, kind = "err") { status = { text, kind }; $("ga-status").textContent = text; $("ga-status").className = "status " + kind; }

  // --- groups ---------------------------------------------------------------------------

  function groups(el) {
    const short = (k) => k.startsWith(G.prefix) ? k.slice(G.prefix.length) : k;
    el.innerHTML = `<p class="small muted">A group is a kind of place (overworld, castle, water). Levels in it share a pool of enemies:
      each enemy with how often it's picked. A level or scene can add to the pool in mario.json; the Sprites tab says where each comes in.</p>`
      + Object.entries(D.groups).map(([id, g]) => {
        const users = G.groups[id] ? G.groups[id].users : [];
        const levels = D.worlds.flatMap((w) => w.levels).filter((l) => l.group === id).length;
        const free = G.enemies.filter((e) => !(e.name in g.enemies));
        return `<details class="ga-group" data-g="${esc(id)}" ${id === openGroup ? "open" : ""}>
          <summary><strong>${esc(g.name)}</strong><span class="small">${g.indoor ? "indoor · " : ""}${Object.keys(g.enemies).length} enemies · ${levels} level${levels === 1 ? "" : "s"}</span></summary>
          <div class="ga-body">
            <div class="ga-field"><label>Name</label><input type="text" class="ga-gname" value="${esc(g.name)}"></div>
            <div class="ga-field"><label>Indoor</label><label class="check"><input type="checkbox" class="ga-gindoor" ${g.indoor ? "checked" : ""}> A closed-in place (dark behind)</label></div>
            <div class="ga-field"><label>About</label><textarea class="ga-gabout" rows="2">${esc(g.about)}</textarea></div>
            <div><h4>Enemy pool</h4>
              <div class="ga-pool">${Object.entries(g.enemies).map(([k, w]) => `<span title="${esc(k)}">${esc(short(k))}</span>
                <input type="number" class="ga-gweight" data-enemy="${esc(k)}" min="0.05" step="0.25" value="${w}" title="How often it's picked">
                <button class="ga-mini" data-act="p-del" data-enemy="${esc(k)}" title="Take it out of the pool">×</button>`).join("")
                || `<span class="small muted">None: only what a level adds.</span>`}</div>
              ${free.length ? `<div class="row" style="margin-top:6px"><select class="ga-padd"><option value="">Add an enemy…</option>${free.map((e) =>
                `<option value="${esc(e.name)}">${esc(e.short)}</option>`).join("")}</select></div>` : ""}</div>
            <div class="row"><button class="ga-mini" data-act="g-del" ${users.length ? "disabled" : ""}
              title="${users.length ? esc("Used by " + users.slice(0, 4).join(", ")) : "Take this group out"}">Take this group out</button>
              <span class="small muted">${users.length ? `Used by ${esc(users.slice(0, 3).join(", "))}${users.length > 3 ? "…" : ""}` : ""}</span></div>
          </div></details>`;
      }).join("") + `<div><button data-act="g-add">+ Add a group</button></div>`;
  }
  let openGroup = null;

  function groupAct(act, gid, target) {
    const g = D.groups[gid];
    if (act === "g-add") {
      const name = (prompt("Name of the new group (like Sky or Haunted)") || "").trim();
      if (!name) return;
      let id = slug(name) || "group", n = 1;
      while (id in D.groups) id = `${slug(name) || "group"}-${++n}`;
      D.groups[id] = { name, indoor: false, about: "", enemies: {} };
      openGroup = id;
    } else if (act === "g-del") {
      const used = D.worlds.flatMap((w) => w.levels).filter((l) => l.group === gid).map((l) => "level " + l.name);
      if (used.length) return say(`${g.name} can't be taken out: ${used.slice(0, 4).join(", ")} use it.`);
      delete D.groups[gid];
    } else if (act === "p-del") delete g.enemies[target];
    else if (act === "p-add") g.enemies[target] = 1;
    status = { text: "", kind: "" };
    render();
  }

  // --- enemies and heroes ----------------------------------------------------------------

  const sheetPics = {};
  function sheetImage(id) {
    return sheetPics[id] ||= new Promise((ok) => {
      const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null);
      i.src = "sheets/" + id.split("/").map(encodeURIComponent).join("/");
    });
  }

  // a character's first frame, with its see-through color(s) keyed out, in a 48-pixel box
  async function drawFrame(cv, f) {
    const img = await sheetImage(f.sheet);
    if (!img) return;
    const [x, y, w, h] = f.box, keys = !f.transparent ? [] : Array.isArray(f.transparent[0]) ? f.transparent : [f.transparent];
    const off = document.createElement("canvas");
    off.width = w; off.height = h;
    const ox = off.getContext("2d");
    ox.drawImage(img, x, y, w, h, 0, 0, w, h);
    const px = ox.getImageData(0, 0, w, h), d = px.data;
    for (let i = 0; i < d.length; i += 4) if (keys.some((k) => d[i] === k[0] && d[i + 1] === k[1] && d[i + 2] === k[2])) d[i + 3] = 0;
    ox.putImageData(px, 0, 0);
    const s = Math.max(1, Math.floor(48 / Math.max(w, h)));
    cv.width = cv.height = 48;
    const cx = cv.getContext("2d");
    cx.imageSmoothingEnabled = false;
    cx.drawImage(off, 0, 0, w, h, Math.floor((48 - w * s) / 2), 48 - h * s - Math.floor((48 - h * s) / 2), w * s, h * s);
  }

  // how an enemy comes on: in the pools of groups that levels use, or only where a level adds it
  // to its own, or not at all (a pool of a group nothing uses doesn't count)
  function use(e) {
    const pools = e.groups.filter((g) => G.groups[g].users.length);
    const added = e.levels.length
      ? `${esc(e.levels.slice(0, 5).join(", "))}${e.levels.length > 5 ? ` and ${e.levels.length - 5} more` : ""}` : "";
    if (!pools.length && !added) {
      const idle = e.groups.length ? ` (only in the pools of ${e.groups.map((g) => esc(G.groups[g].name)).join(", ")}, which no level uses)` : "";
      return `<span class="ga-unused">Not used anywhere</span>${idle}`;
    }
    const inPools = pools.map((g) => `${esc(G.groups[g].name)} (×${G.groups[g].enemies[e.name]})`).join(", ");
    if (!pools.length) return `Only where a level adds it: ${added}`;
    return `In the pools of ${inPools}${added ? `<br>Also added by ${added}` : ""}`;
  }

  function enemies(el) {
    const person = (e, extra) => `<div class="ga-person"><canvas width="48" height="48" data-frame="${esc(JSON.stringify(e.frame || null))}"></canvas>
      <div><a href="#sprites" data-open="${esc(e.name)}" title="Open it in the Sprites tab">${esc(e.short)}</a>${extra}</div></div>`;
    el.innerHTML = `<p class="small muted">The ${esc(G.name)} enemies and heroes, as mario.json and characters.json have them: they're edited in the Sprites tab, not here.</p>
      <h3>Enemies <span class="small">${G.enemies.length}</span></h3>
      <div class="ga-people">${G.enemies.map((e) => person(e, `<div class="small">${use(e)}</div>`)).join("")
        || `<p class="small muted">None.</p>`}</div>
      <h3>Heroes <span class="small">${G.heroes.length}</span></h3>
      <div class="ga-people">${G.heroes.map((e) => person(e, "")).join("") || `<p class="small muted">None.</p>`}</div>`;
    el.querySelectorAll("canvas").forEach((cv) => { const f = JSON.parse(cv.dataset.frame); if (f) drawFrame(cv, f); });
  }

  // --- images -----------------------------------------------------------------------------

  function imagesSection(el) {
    el.classList.add("ga-imaging");
    el.innerHTML = `<p class="small muted">${esc(G.name)}'s images: ${G.images ? `the folder <code>${esc(G.images)}</code> in ${esc(G.dir)}` : `everything in ${esc(G.dir)}`}.
      Nothing needs an image: these are the ones you have, and what each is used for, if anything.</p>
      <div class="ga-images"><div id="ga-browser"></div><div id="ga-look" class="ga-about"><p class="small muted">Click an image to see it and what it's for.</p></div></div>`;
    images = window.studioImages.browser($("ga-browser"), { game: GAME, selected: shown, onPick: showImage });
    if (shown) showImage(shown);
  }

  async function showImage(path) {
    shown = path;
    const look = $("ga-look");
    look.innerHTML = `<div id="ga-view"></div><div id="ga-info" class="ga-about"><p class="small muted">Loading…</p></div>`;
    window.studioImages.viewer($("ga-view")).show(path);
    info = await (await fetch("api/images/info?path=" + encodeURIComponent(path))).json();
    if (shown !== path) return;
    renderInfo();
  }

  function renderInfo() {
    const el = $("ga-info");
    if (!el || !info) return;
    if (info.error) { el.innerHTML = `<p class="ga-warn">${esc(info.error)}</p>`; return; }
    const sheets = info.sheets.map((s) => {
      const part = s.role === "moving", home = (s.levels.find((l) => l.id === s.primary) || s.levels[0] || {}).name;
      const own = s.name && s.kind !== "stages";         // (a stage image's name is its label within its level; any other sheet's is what it's called)
      return `<div class="ga-sheet"><div><strong>${esc(own ? s.name : s.id)}</strong>
        <a data-sheet="${esc(s.id)}" title="Open it in the Sheets tab">Open in Sheets ↗</a></div>
      ${own ? `<div class="small muted">${esc(s.id)}</div>` : ""}
      ${s.name && !own ? `<div class="small">Called <strong>${esc(s.name)}</strong> within its level <span class="muted">(edit the name in the Sheets tab)</span></div>` : ""}
      <div class="small">${part ? `A moving part of ${esc(home || "its level")}: not used by the board yet.`
        : s.uses ? `For ${esc(s.uses)}.` : "Not used by the board (yet): nothing needs it."}</div>
      ${part ? "" : s.levels.length ? `<div class="small">Level${s.levels.length > 1 ? "s" : ""}: ${s.levels.map((l) => esc(l.name)).join(", ")}${s.areas ? ` · ${s.areas} area${s.areas > 1 ? "s" : ""}` : ""}</div>`
        : s.areas ? `<div class="small">${s.areas} areas</div>` : ""}
      <div><button class="ga-mini" data-off="${esc(s.id)}" title="Take this image off ${esc(s.id)}">Remove</button></div>
    </div>`;
    }).join("");
    const mine = G.sheets;
    const levels = G.worlds.map((w) => `<optgroup label="${esc(w.name)}">${w.levels.map((l) => `<option value="${esc(l.id)}">${esc(l.name)}</option>`).join("")}</optgroup>`).join("");
    el.innerHTML = `<div><strong>${esc(info.path.split("/").pop())}</strong> <span class="small">${info.size[0]}×${info.size[1]}</span></div>
      <div class="small muted">${esc(info.path)}</div>
      <h4>What it's for</h4>
      ${sheets || `<p class="small">Not tied to anything yet. That's fine: nothing needs it.</p>`}
      <h4>Give it a place</h4>
      <div class="row"><input id="ga-sheetid" list="ga-sheetids" type="text" placeholder="Use it as a sheet…" class="grow" style="min-width:12em">
        <datalist id="ga-sheetids">${mine.map((s) => `<option value="${esc(s.id)}">${esc(s.here ? "has a file" : "no file")}</option>`).join("")}</datalist>
        <button id="ga-use">Use it</button></div>
      <div class="row"><select id="ga-level" class="grow"><option value="">…or as the map of a level</option>${levels}</select>
        <button id="ga-map">Make it the map</button></div>
      <p class="small muted">A sheet takes the image as its file (in sheets.json). A level's map is a new sheet ID, ${esc(GAME.toLowerCase())}/stages/<i>level</i>, noted in ${saveTo() === "mine" ? "your games.json" : "games.example.json"}.</p>
      <div id="ga-assoc" class="status"></div>`;
  }

  async function post(url, body) {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    return r.json();
  }

  async function refreshAfter(msg, kind = "ok") {
    const was = D, wasSaved = saved;
    const r = await (await fetch("api/catalog?game=" + encodeURIComponent(GAME))).json();
    if (!r.error) G = r;
    D = was; saved = wasSaved;                           // (what's been typed in the other sections stays)
    if (images) await images.reload();
    info = await (await fetch("api/images/info?path=" + encodeURIComponent(shown))).json();
    renderInfo();
    const a = $("ga-assoc");
    if (a) { a.textContent = msg; a.className = "status " + kind; }
  }

  async function associate(body, what) {
    const out = await post("api/images/associate", { path: shown, to: saveTo(), ...body });
    if (!out.ok) { $("ga-assoc").textContent = out.error; $("ga-assoc").className = "status err"; return; }
    await refreshAfter(`${what} ${out.sheet || body.sheet}.`);
  }

  // --- events -------------------------------------------------------------------------------

  $("ga-games").onclick = (e) => {
    const g = e.target.dataset.game;
    if (!g || g === GAME) return;
    if (dirty() && !confirm("Leave without saving what you changed here?")) return;
    GAME = g; shown = null; info = null; openGroup = null;
    window.studioShared.setGame(g);
    load();
  };
  $("ga-sections").onclick = (e) => {
    const b = e.target.closest("[data-section]");
    if (!b) return;
    section = b.dataset.section;
    localStorage.setItem("gamesSection", section);
    render();
  };

  const main = $("ga-main");
  main.addEventListener("input", (e) => {
    const t = e.target, wi = t.closest("[data-w]") && +t.closest("[data-w]").dataset.w;
    if (t.id === "ga-name") D.name = t.value;
    else if (t.id === "ga-folder") { D.images = t.value.trim(); $("ga-folder-note").innerHTML = folderNote(); }
    else if (t.id === "ga-page") D.page = t.value.trim();
    else if (t.classList.contains("ga-wname")) D.worlds[wi].name = t.value;
    else if (t.classList.contains("ga-lname")) D.worlds[wi].levels[+t.closest("[data-l]").dataset.l].name = t.value;
    else if (t.closest("[data-g]")) {
      const g = D.groups[t.closest("[data-g]").dataset.g];
      if (t.classList.contains("ga-gname")) { g.name = t.value; t.closest("details").querySelector("summary strong").textContent = t.value; }
      else if (t.classList.contains("ga-gabout")) g.about = t.value;
      else if (t.classList.contains("ga-gweight")) g.enemies[t.dataset.enemy] = +t.value;
    } else return;
    touch();
  });
  main.addEventListener("change", (e) => {
    const t = e.target, box = t.closest("[data-w]");
    if (t.classList.contains("ga-lgroup")) { D.worlds[+box.dataset.w].levels[+t.closest("[data-l]").dataset.l].group = t.value; touch(); }
    else if (t.classList.contains("ga-lworld")) worldAct("l-move", +box.dataset.w, +t.closest("[data-l]").dataset.l, t.value);
    else if (t.classList.contains("ga-gindoor")) { D.groups[t.closest("[data-g]").dataset.g].indoor = t.checked; touch(); render(); }
    else if (t.classList.contains("ga-padd") && t.value) groupAct("p-add", t.closest("[data-g]").dataset.g, t.value);
    else if (t.classList.contains("ga-wname") || t.classList.contains("ga-gname")) render();       // (the groups' menus show the new names)
  });
  main.addEventListener("toggle", (e) => { const d = e.target.closest && e.target.closest(".ga-group"); if (d && d.open) openGroup = d.dataset.g; }, true);
  main.addEventListener("click", (e) => {
    const t = e.target.closest("[data-act],[data-open],[data-sheet],[data-off],#ga-use,#ga-map");
    if (!t) return;
    if (t.dataset.open) { e.preventDefault(); return window.studioSprites ? window.studioSprites.open(t.dataset.open) : (location.hash = "#sprites"); }
    if (t.dataset.sheet) return window.studioSheets.open(t.dataset.sheet);
    if (t.dataset.off) {
      return post("api/images/unassociate", { sheet: t.dataset.off }).then((out) =>
        out.ok ? refreshAfter(`${t.dataset.off} has no image now.`) : ($("ga-assoc").textContent = out.error));
    }
    if (t.id === "ga-use") {
      const id = $("ga-sheetid").value.trim();
      if (!G.sheets.some((s) => s.id === id)) return ($("ga-assoc").textContent = `No sheet called ${id || "that"}: pick one from the list.`);
      return associate({ sheet: id }, "Saved: this is");
    }
    if (t.id === "ga-map") {
      const lid = $("ga-level").value;
      if (!lid) return ($("ga-assoc").textContent = "Pick a level first.");
      return associate({ level: lid }, "Saved: it's the map of the level, as");
    }
    const act = t.dataset.act;
    if (!act) return;
    if (act.startsWith("w-") || act.startsWith("l-")) {
      const w = t.closest("[data-w]"), l = t.closest("[data-l]");
      worldAct(act, w ? +w.dataset.w : -1, l ? +l.dataset.l : -1);
    } else groupAct(act, (t.closest("[data-g]") || {}).dataset ? t.closest("[data-g]").dataset.g : null, t.dataset.enemy);
  });

  $("ga-to").onchange = () => localStorage.setItem("levelsSaveTo", $("ga-to").value);
  $("ga-revert").onclick = () => { if (confirm("Throw away what you changed here?")) { status = { text: "", kind: "" }; load(); } };
  $("ga-save").onclick = async () => {
    say("Saving…", "");
    const out = await post("api/catalog/save", { game: GAME, to: saveTo(), ...D });
    if (!out.ok) return say(out.error);
    status = { text: `Saved to ${saveTo() === "mine" ? "games.json" : "games.example.json"}. The board has it now.${out.note ? " " + out.note : ""}`, kind: "ok" };
    await load();
  };

  window.addEventListener("beforeunload", (ev) => { if (dirty()) { ev.preventDefault(); ev.returnValue = ""; } });

  function onTab() {
    if (location.hash !== "#games") return;
    const want = sessionStorage.getItem("gamesSection");
    if (want) { section = want; localStorage.setItem("gamesSection", want); sessionStorage.removeItem("gamesSection"); }
    const g = window.studioShared.game(GAME);
    if (G && g === GAME && !want) return render();
    if (dirty() && g !== GAME && !confirm("Leave without saving what you changed here?")) return;
    GAME = g; shown = null;
    load();
  }
  window.addEventListener("hashchange", onTab);
  onTab();
})();
