// The Sprites tab: where each character's and enemy's frames are on its sheet.
//
// The entry being edited is held as a model (M): its sheet, size, see-through
// colors and, for each set of frames (outdoors, and any indoor colors), its
// groups of frames in order: {name, list, frames: [[x, y] | [x, y, w, h]]}.
// "list" says whether the group is saved as a list (an animation) or a single
// frame. Saving turns the model back into the entry, keeping the order of the
// keys it had, and anything the form doesn't edit, as it was.
(() => {
  const $ = (id) => document.getElementById(id);
  const VARIANTS = ["frames", "underground", "castle"];
  const VARIANT_LABEL = { frames: "Outdoors", underground: "Underground", castle: "Castle" };
  const HUES = [8, 200, 45, 130, 280, 330, 170, 25, 240, 90];

  let S = null;              // the server's state: entries, sheets, behaviors...
  let M = null;              // the entry being edited
  let original = null;       // its entry as loaded (for key order and Discard)
  let variant = "frames", gi = 0, fi = 0;   // selected set, group and frame
  let dirty = false;
  let sheet = null;          // {img, w, h, data} for M.sheet
  const sheetCache = {};
  // a sheet's name in the menus: its "name" from the Games catalog, else its ID without the game
  const sheetName = (id) => (S.sheet_names || {})[id] ? `${gameOf(id)} · ${S.sheet_names[id]}` : id.split("/").slice(1).join("/");
  let zoom = 3, drag = null, active = false;
  let view = null;           // a view in place of an entry: {kind: "oneup"}

  // --- loading ----------------------------------------------------------------------

  async function load() {
    S = await (await fetch("api/sprites")).json();
    renderList();
  }

  function loadSheet(path) {
    if (sheetCache[path]) return sheetCache[path];
    sheetCache[path] = new Promise((ok, fail) => {
      const img = new Image();
      img.onload = () => {
        const c = document.createElement("canvas");
        c.width = img.width; c.height = img.height;
        const cx = c.getContext("2d");
        cx.drawImage(img, 0, 0);
        ok({ img, w: img.width, h: img.height, data: cx.getImageData(0, 0, img.width, img.height).data });
      };
      img.onerror = () => fail(new Error("can't load " + path));
      img.src = "sheets/" + path.split("/").map(encodeURIComponent).join("/");
    });
    return sheetCache[path];
  }

  const isFrame = (v) => Array.isArray(v) && typeof v[0] === "number";

  function toModel(entry) {
    const spec = entry.spec;
    const groupsOf = (frames) => Object.entries(frames).map(([name, v]) => ({
      name, list: !isFrame(v), frames: (isFrame(v) ? [v] : v).map((o) => o.slice()),
    }));
    const t = spec.transparent;
    const set = entry.settings || { settings: [], notes: [] };
    const keys = new Set(set.settings.map((s) => s.key));
    const other = {}, values = {};
    for (const [k, v] of Object.entries(spec)) {
      if (S.form_keys.includes(k) || k === "recolor") continue;
      if (keys.has(k)) values[k] = v; else other[k] = v;
    }
    return {
      kind: entry.kind, name: entry.name, isNew: !!entry.isNew, game: entry.game,
      effect: entry.effect || null, shared: !!entry.shared,       // (an effect: which, and every game's or its own)
      sheet: spec.sheet, size: spec.size.slice(),
      transparent: !t ? [] : isFrame(t) ? [t.slice()] : t.map((c) => c.slice()),
      singleKey: !!t && isFrame(t),
      facesLeft: spec.faces === "left",
      family: spec.family || "",
      behavior: spec.behavior || "",
      comment: spec._comment || "",
      other,
      recolor: (spec.recolor || []).map(([a, b]) => [a.slice(), b.slice()]),   // [[from, to], ...] (the Colors tab)
      settings: set.settings, notes: set.notes, cls: set.class,   // what its class reads (settings.py)
      frames: set.frames || [],                                   // ...and the frame groups it draws
      values,                                                     // ...and the entry's overrides
      why: { ...(spec._why || {}) },                              // ...and why, a line each
      sets: Object.fromEntries(VARIANTS.filter((v) => spec[v]).map((v) => [v, groupsOf(spec[v])])),
    };
  }

  function toSpec() {
    const framesOf = (groups) => Object.fromEntries(groups.map((g) => [g.name, g.list ? g.frames : g.frames[0]]));
    const out = {};
    if (M.comment) out._comment = M.comment;
    if (M.family) out.family = M.family;
    out.sheet = M.sheet;
    out.size = M.size;
    if (M.facesLeft) out.faces = "left";
    if (M.transparent.length) out.transparent = M.transparent.length === 1 && M.singleKey ? M.transparent[0] : M.transparent;
    for (const v of VARIANTS) if (M.sets[v]) out[v] = framesOf(M.sets[v]);
    if (M.behavior) out.behavior = M.behavior;
    if (M.recolor.length) out.recolor = M.recolor;
    Object.assign(out, M.other, M.values);
    const why = Object.fromEntries(Object.entries(M.why).filter(([k, v]) => v && k in M.values));
    if (Object.keys(why).length) out._why = why;
    // the keys in the order the entry had them, then any new ones
    const ordered = {};
    for (const k of Object.keys(original ? original.spec : {})) if (k in out) ordered[k] = out[k];
    for (const k of Object.keys(out)) if (!(k in ordered)) ordered[k] = out[k];
    return ordered;
  }

  async function open(entry) {
    if (dirty && !confirm(`Drop the changes to ${M.name}?`)) return;
    original = entry; view = null;
    if (entry.game && GAMES.includes(entry.game) && entry.game !== GAME) GAME = entry.game;   // (its game's list)
    M = toModel(entry); pick = null; canvas.classList.remove("picking");
    if (!replay || replay.name !== entry.name) { replay = null; replayKey = ""; replayAt = null; replaySeed = null; rIdx = 0; }
    variant = "frames"; gi = 0; fi = 0;
    setDirty(false);
    const asked = entry.settings ? true : await refreshSettings();
    await useSheet();
    renderList(); renderForm(); draw(); scrollToFrame();
    if (!asked) status("Couldn't get its settings: restart the studio (its server is older than this page)", "err");
  }

  async function useSheet() {
    $("sp-title").textContent = M.name || "(new)";
    $("sp-title").title = M.sheet;                 // (the form has the sheet)
    try { sheet = await loadSheet(M.sheet); } catch (e) { sheet = null; status(e.message, "err"); }
  }

  function setDirty(on) {
    dirty = on;
    const h = document.querySelector(".sp-form h3");
    if (h) h.classList.toggle("dirty", on);
  }

  function changed() { setDirty(true); draw(); renderChips(); }

  // --- the list ---------------------------------------------------------------------

  // one game at a time (its buttons as the Scenes tab's, and the same choice:
  // localStorage "pickerGame"): its characters, then its enemies by family (the
  // walking, flying and net-climbing Koopas together); a name is shown without its
  // game's prefix (smw_koopa_red: koopa_red)
  const familyLabel = (f) => f[0].toUpperCase() + f.slice(1).replace(/_/g, " ");
  const GAMES = ["SMB1", "SMB3", "SMW", "other"];
  const gameOf = (sheet) => (GAMES.includes(sheet.split("/")[0].toUpperCase()) ? sheet.split("/")[0].toUpperCase() : "other");
  const prefixOf = (game) => (game === "other" ? "" : game.toLowerCase() + "_");
  const shown = (e) => (e.name.startsWith(prefixOf(e.game)) ? e.name.slice(prefixOf(e.game).length) : e.name);
  let GAME = window.studioShared.game("SMB3");      // (the studio's one choice, kept from page to page)

  function renderGames() {
    const games = GAMES.filter((g) => S.entries.some((e) => e.game === g));
    if (!games.includes(GAME)) GAME = games[0];
    $("sp-games").innerHTML = games.map((g) =>
      `<button data-game="${g}" class="${g === GAME ? "on" : ""}">${g === "other" ? "Other" : g}</button>`).join("");
  }
  $("sp-games").onclick = (ev) => {
    const b = ev.target.closest("button[data-game]");
    if (!b || b.dataset.game === GAME) return;
    GAME = b.dataset.game;
    if (GAME !== "other") window.studioShared.setGame(GAME);
    renderGames(); renderList();
    if (view) { view = null; renderView(); $("sp-title").textContent = "Pick a character, enemy or effect"; draw(); }
  };

  function item(e, cls = "") {
    const n = Object.values(e.spec.frames).reduce((a, v) => a + (isFrame(v) ? 1 : v.length), 0);
    const on = M && !M.isNew && M.kind === e.kind && M.name === e.name ? " on" : "";
    const label = e.shared ? `${e.name} <span class="muted">every game's</span>` : shown(e);
    const yours = e.yours && e.yours.length ? ` <span class="sp-yours" title="Yours: sprites.json changes ${e.yours.join(", ")}">●</span>` : "";
    // an enemy no scene brings in (known once the board's scenes are loaded)
    const unused = e.kind === "enemy" && S.used_in && !S.used_in[e.name]
      ? ' <span class="sp-unused" title="No scene brings it in: no group\'s pool or level lists it">unused</span>' : "";
    return `<div class="side-item${on}${cls}${unused ? " dim" : ""}" data-kind="${e.kind}" data-name="${e.name}" title="${e.name}"><span>${label}${yours}${unused}</span><span class="muted">${n}</span></div>`;
  }

  // a group of the list: a block with its header (base.css: .side-group)
  const group = (head, inner) => `<section class="side-group"><h4>${head}</h4>${inner}</section>`;

  function renderList() {
    const q = $("sp-filter").value.trim().toLowerCase();
    const match = (e) => !q || e.name.includes(q) || (e.spec.family || "").includes(q);
    renderGames();
    let html = "";
    for (const game of [GAME]) {
      const chars = S.entries.filter((e) => e.kind === "character" && e.game === game && match(e));
      const list = S.entries.filter((e) => e.kind === "enemy" && e.game === game && match(e));
      const all = S.entries.filter((e) => e.kind === "effect" && e.game === game && match(e));
      // the effects, and the game's other elements under headings of their own
      const fx = all.filter((e) => !e.section || e.section === "Effects");
      if (!chars.length && !list.length && !all.length) html += `<p class="muted">Nothing${q ? " matches" : ""} here.</p>`;
      if (chars.length) html += group("Characters", chars.map((e) => item(e, " in")).join(""));
      for (const head of ["Clock digits", "Items", "Props"]) {
        const mine = all.filter((e) => e.section === head);
        if (mine.length) html += group(head, mine.map((e) => item(e, " in")).join(""));
      }
      if (fx.length || !q) {
        // its effects; a game without a bubble of its own uses every game's
        const shared = S.entries.find((e) => e.kind === "effect" && e.shared);
        const own = fx.some((e) => e.effect === "bubble" && !e.shared);
        html += group("Effects", fx.map((e) => item(e, " in")).join("")
          + (shared && shared.game !== game && !own ? `<div class="side-item in dim" data-kind="effect" data-name="${shared.name}" title="It uses every game's (${shared.game}'s sheet): give it its own with New effect">bubble <span class="muted">every game's</span></div>` : "")
          + (!fx.length && !(shared && shared.game !== game && !own) ? '<p class="muted small in">none</p>' : ""));
      }
      if (!list.length) continue;
      let enemies = "";
      // a family with more than one here gets a heading; the rest stand alone, all in name order
      const count = {};
      for (const e of list) if (e.spec.family) count[e.spec.family] = (count[e.spec.family] || 0) + 1;
      const groups = {};
      for (const e of list) {
        const key = e.spec.family && count[e.spec.family] > 1 ? "f:" + e.spec.family : "e:" + shown(e);
        (groups[key] = groups[key] || []).push(e);
      }
      for (const key of Object.keys(groups).sort((a, b) => a.slice(2).localeCompare(b.slice(2)))) {
        const g = groups[key].sort((a, b) => shown(a).localeCompare(shown(b)));
        enemies += key.startsWith("f:") ? `<div class="side-sub"><h5>${familyLabel(key.slice(2))}</h5>${g.map((e) => item(e, " in2")).join("")}</div>` : item(g[0], " in");
      }
      html += group("Enemies", enemies);
    }
    $("sp-items").innerHTML = html + viewsHtml(q);
  }

  // the 1-up (what it looks like in each place, and its "1UP")
  function viewsHtml(q) {
    let html = "";
    if (GAME !== "other" && (!q || "1-up".includes(q))) {
      html += group("1-up", `<div class="side-item in${view && view.kind === "oneup" ? " on" : ""}" data-view="oneup" data-index="0"
        title="The 1-up in each place (overground, underground, under water) and its &quot;1UP&quot;">1-up <span class="muted">${GAME}</span></div>`);
    }
    return html;
  }

  $("sp-items").onclick = (ev) => {
    const it = ev.target.closest(".side-item");
    if (it && it.dataset.view) showView(it.dataset.view, +it.dataset.index);
    else if (it) open(S.entries.find((e) => e.kind === it.dataset.kind && e.name === it.dataset.name));
  };
  $("sp-filter").oninput = renderList;

  function newEntry(kind) {
    // on the sheet open now if it's this game's, else this game's first
    const sheet = M && gameOf(M.sheet) === GAME ? M.sheet : S.sheets.find((s) => gameOf(s) === GAME) || S.sheets[0];
    const base = M && sheet === M.sheet ? { sheet, transparent: toSpec().transparent } : { sheet };
    if (kind === "effect") {
      const spec = { sheet: base.sheet, size: [8, 8], frames: { bubble: [0, 0] } };
      if (base.transparent) spec.transparent = base.transparent;
      const game = gameOf(spec.sheet);
      open({ kind, name: prefixOf(game) + "bubble", isNew: true, game, effect: "bubble", spec }).then(() => setDirty(true));
      return;
    }
    const spec = { sheet: base.sheet, size: [16, 16], frames: kind === "character" ? { stand: [0, 0] } : { walk: [[0, 0]] } };
    if (base.transparent) spec.transparent = base.transparent;
    if (kind === "enemy") spec.faces = "left";
    open({ kind, name: prefixOf(gameOf(spec.sheet)), isNew: true, game: gameOf(spec.sheet), spec }).then(() => setDirty(true));
  }
  $("sp-new-enemy").onclick = () => newEntry("enemy");
  $("sp-new-char").onclick = () => newEntry("character");
  $("sp-new-effect").onclick = () => newEntry("effect");

  // a view takes the place of an entry: its panel in the form; the 1-up's shows its sheet,
  // the frames it uses boxed
  async function showView(kind, i) {
    if (dirty && M && !confirm(`Drop the changes to ${M.name}?`)) return;
    M = null; pick = null; canvas.classList.remove("picking");
    setDirty(false);
    sheet = null;
    view = { kind, i };
    $("sp-title").textContent = `1-up, ${GAME}`;
    $("sp-title").title = "";
    const info = (S.oneups || {})[GAME];
    if (info && info.sheet) {
      try { sheet = await loadSheet(info.sheet); } catch (e) { sheet = null; status(e.message, "err"); }
      $("sp-title").title = info.sheet;
    }
    draw(); renderList(); renderView();
    const first = info && sheet && (info.boxes || [])[0];       // (scrolled to what it uses)
    if (first) $("sp-scroll").scrollTo({ left: Math.max(0, first.box[0] * zoom - 80), top: Math.max(0, first.box[1] * zoom - 80) });
  }

  function renderView() {
    const f = $("sp-form");
    if (!view) { f.innerHTML = ""; return; }
    const body = oneupHtml();
    f.innerHTML = `<div class="sp-form-top"><div class="sp-head"><h3>${body.title}</h3></div></div>
      <div class="sp-form-body">${body.html}</div>`;
  }

  const PLACES = { overground: "Overground", underground: "Underground and castles", underwater: "Under water" };

  function oneupHtml() {
    const info = (S.oneups || {})[GAME];
    if (!info || !info.label) {
      return { title: "1-up", html: `<p class="muted">${GAME} has no 1-up: none of its sheets has one, and the theme's (SMB1's) doesn't come in ${GAME}'s levels.</p>` };
    }
    const rows = Object.keys(PLACES).map((w) => {
      const url = info.places[w];
      return `<tr><th>${PLACES[w]}</th><td>${url ? `<img src="${url}" alt="${PLACES[w]} 1-up" style="height: 48px; image-rendering: pixelated">`
        : '<span class="dim">none: doesn\'t come in</span>'}</td></tr>`;
    }).join("");
    // where they are: boxed on the sheet; the "1UP" may be off another sheet
    const where = info.sheet ? `<div class="small dim">Boxed on ${esc(info.sheet)}${info.label_box
      ? `; its "1UP" is off ${esc(info.label_sheet)} at ${info.label_box.box.join(", ")}` : ""}.</div>` : "";
    return { title: `1-up, ${GAME}`, html: `
      <table class="sp-places"><tbody>${rows}</tbody></table>${where}
      <div class="small">Its "1UP": <img src="${info.label}" alt="1UP" style="height: 16px; image-rendering: pixelated; vertical-align: middle"></div>
      <div class="row small">${S.entries.filter((e) => e.kind === "effect" && (e.effect === "oneup" || e.effect === "oneup_label") && e.game === GAME)
        .map((e) => `<button data-edit-element="${esc(e.name)}" title="Place its frames on their sheet">${e.effect === "oneup" ? "Edit its frames" : 'Edit its "1UP"'}</button>`).join("")}</div>
      <div class="small dim">Under water it comes in only on a seabed (not wading, a waterfall or a floating level), and only with colors of its own for it.</div>` };
  }

  // --- frames -----------------------------------------------------------------------

  const groups = () => M.sets[variant] || [];
  const box = (o) => (o.length === 4 ? o : [o[0], o[1], M.size[0], M.size[1]]);
  const hue = (i) => HUES[i % HUES.length];

  function keyed() {
    return new Set(M.transparent.map((c) => (c[0] << 16) | (c[1] << 8) | c[2]));
  }

  // One frame cut off the sheet, see-through colors cleared, as a canvas.
  function recolored() {                       // its "recolor": [[from, to], ...] as a lookup
    const pairs = M.recolor || [];
    return new Map(pairs.map(([a, b]) => [(a[0] << 16) | (a[1] << 8) | a[2], b]));
  }

  function cut(o, keys = keyed(), swap = recolored()) {
    const [x, y, w, h] = box(o);
    const c = document.createElement("canvas");
    c.width = Math.max(1, w); c.height = Math.max(1, h);
    if (!sheet) return c;
    const cx = c.getContext("2d");
    const out = cx.createImageData(c.width, c.height);
    for (let j = 0; j < h; j++) {
      for (let i = 0; i < w; i++) {
        const sx = x + i, sy = y + j;
        if (sx < 0 || sy < 0 || sx >= sheet.w || sy >= sheet.h) continue;
        const s = (sy * sheet.w + sx) * 4, d = (j * w + i) * 4;
        const r = sheet.data[s], g = sheet.data[s + 1], b = sheet.data[s + 2];
        const rgb = (r << 16) | (g << 8) | b;
        if (keys.has(rgb)) continue;
        const to = swap.get(rgb);
        out.data[d] = to ? to[0] : r; out.data[d + 1] = to ? to[1] : g; out.data[d + 2] = to ? to[2] : b;
        out.data[d + 3] = sheet.data[s + 3];
      }
    }
    cx.putImageData(out, 0, 0);
    return c;
  }

  // --- the sheet --------------------------------------------------------------------

  const canvas = $("sp-canvas"), ctx = canvas.getContext("2d");

  // a view's sheet, with the frames it uses boxed and named (the 1-up's)
  function drawBoxes(boxes) {
    canvas.width = sheet.w * zoom; canvas.height = sheet.h * zoom;
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(sheet.img, 0, 0, canvas.width, canvas.height);
    boxes.forEach((b, i) => {
      const [x, y, w, h] = b.box;
      ctx.lineWidth = 2;
      ctx.strokeStyle = ctx.fillStyle = `hsl(${hue(i)} 90% 60%)`;
      ctx.strokeRect(x * zoom - 0.5, y * zoom - 0.5, w * zoom + 1, h * zoom + 1);
      ctx.font = "11px sans-serif";
      ctx.fillText(b.name, x * zoom, y * zoom - 3);
    });
  }

  function draw() {
    if (!M && view && view.kind === "oneup" && sheet) return drawBoxes(((S.oneups || {})[GAME] || {}).boxes || []);
    if (!M || !sheet) { canvas.width = canvas.height = 0; return; }
    canvas.width = sheet.w * zoom; canvas.height = sheet.h * zoom;
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(sheet.img, 0, 0, canvas.width, canvas.height);
    groups().forEach((g, i) => {
      g.frames.forEach((o, j) => {
        const [x, y, w, h] = box(o);
        const sel = i === gi && j === fi;
        ctx.lineWidth = sel ? 3 : i === gi ? 2 : 1;
        ctx.strokeStyle = sel ? "#fff" : `hsl(${hue(i)} 90% 60%)`;
        ctx.strokeRect(x * zoom - 0.5, y * zoom - 0.5, w * zoom + 1, h * zoom + 1);
        if (i === gi || sel) {
          ctx.fillStyle = sel ? "#fff" : `hsl(${hue(i)} 90% 60%)`;
          ctx.font = "11px sans-serif";
          ctx.fillText(g.list ? `${g.name} ${j + 1}` : g.name, x * zoom, y * zoom - 3);
        }
      });
    });
  }

  function scrollToFrame() {
    const o = groups()[gi]?.frames[fi];
    if (!o) return;
    const [x, y, w, h] = box(o), el = $("sp-scroll");
    const cx = (x + w / 2) * zoom, cy = (y + h / 2) * zoom;
    if (cx < el.scrollLeft || cx > el.scrollLeft + el.clientWidth || cy < el.scrollTop || cy > el.scrollTop + el.clientHeight) {
      el.scrollTo({ left: cx - el.clientWidth / 2, top: cy - el.clientHeight / 2 });
    }
  }

  function at(ev) {
    const r = canvas.getBoundingClientRect();
    return [Math.floor((ev.clientX - r.left) / zoom), Math.floor((ev.clientY - r.top) / zoom)];
  }

  function hit(px, py) {
    // the selected group's frames first, so overlapping boxes go to what you're working on
    const order = groups().map((g, i) => i).sort((a, b) => (b === gi) - (a === gi));
    for (const i of order) {
      const fs = groups()[i].frames;
      for (let j = fs.length - 1; j >= 0; j--) {
        const [x, y, w, h] = box(fs[j]);
        if (px >= x && py >= y && px < x + w && py < y + h) return [i, j];
      }
    }
    return null;
  }

  // the selected frame's edges under the pointer (within a few screen px of them), as
  // {l, r, t, b}; null when it's not on one
  function edgesAt(ev) {
    const o = groups()[gi]?.frames[fi];
    if (!o) return null;
    const r = canvas.getBoundingClientRect(), mx = ev.clientX - r.left, my = ev.clientY - r.top;
    const [x, y, w, h] = box(o).map((v) => v * zoom), near = 5;
    if (mx < x - near || mx > x + w + near || my < y - near || my > y + h + near) return null;
    const e = { l: Math.abs(mx - x) <= near, r: Math.abs(mx - (x + w)) <= near,
                t: Math.abs(my - y) <= near, b: Math.abs(my - (y + h)) <= near };
    if (e.l && e.r) e.l = false;                 // (a tiny box: the right/bottom edge wins)
    if (e.t && e.b) e.t = false;
    return e.l || e.r || e.t || e.b ? e : null;
  }

  function edgeCursor(e) {
    if (!e) return "";
    if ((e.l && e.t) || (e.r && e.b)) return "nwse-resize";
    if ((e.r && e.t) || (e.l && e.b)) return "nesw-resize";
    return e.l || e.r ? "ew-resize" : "ns-resize";
  }

  canvas.addEventListener("mousedown", (ev) => {
    if (!M || !sheet) return;
    const [px, py] = at(ev);
    if (pick) {                                  // a color off the sheet, for the Colors tab
      const s = (py * sheet.w + px) * 4, c = [sheet.data[s], sheet.data[s + 1], sheet.data[s + 2]];
      const was = pick;
      pick = null; canvas.classList.remove("picking"); status("", "");
      if (was === "swap") { addSwap(c); return; }
      if (!M.transparent.some((k) => k.join() === c.join())) {
        M.transparent.push(c);
        if (M.transparent.length > 1) M.singleKey = false;
        changed();
      }
      renderForm();
      return;
    }
    const edges = edgesAt(ev);
    if (edges) {                                 // dragging an edge or corner: resizing it
      drag = { kind: "resize", edges, start: box(groups()[gi].frames[fi]), moved: false };
      return;
    }
    const h = hit(px, py);
    if (h) {
      [gi, fi] = h;
      const o = groups()[gi].frames[fi];
      drag = { kind: "move", from: [px, py], start: o.slice(), moved: false };
      if (pane !== "frames") { pane = "frames"; localStorage.setItem("spritesPane", pane); renderForm(); }   // (a frame picked: its tab)
      renderGroups(); draw(); showFrame();
    } else {
      drag = { kind: "draw", from: [px, py], to: [px, py] };
    }
  });

  // the readout only while the pointer is on the sheet itself (not the parts of the
  // canvas scrolled out of view under the sidebars); a drag carries on anywhere
  function readout(ev) {
    const [px, py] = at(ev);
    const on = ev.target === canvas && px >= 0 && py >= 0 && px < sheet.w && py < sheet.h;
    const s = (py * sheet.w + px) * 4;
    $("sp-coords").textContent = on ? `${px}, ${py}   rgb(${sheet.data[s]}, ${sheet.data[s + 1]}, ${sheet.data[s + 2]})` : "";
  }
  canvas.addEventListener("mouseleave", () => { $("sp-coords").textContent = ""; });

  window.addEventListener("mousemove", (ev) => {
    if (!active || !M || !sheet) return;
    if (ev.target === canvas || drag) readout(ev);
    if (!drag) {
      if (ev.target === canvas) canvas.style.cursor = pick ? "copy" : edgeCursor(edgesAt(ev));
      return;
    }
    const [px, py] = at(ev);
    if (drag.kind === "resize") {
      // the edges dragged follow the pointer (a px boundary: the nearest one); the others stay
      const r = canvas.getBoundingClientRect();
      const gx = Math.round((ev.clientX - r.left) / zoom), gy = Math.round((ev.clientY - r.top) / zoom);
      const [x, y, w, h] = drag.start, e = drag.edges;
      let x0 = x, y0 = y, x1 = x + w, y1 = y + h;
      if (e.l) x0 = Math.min(gx, x1 - 1);
      if (e.r) x1 = Math.max(gx, x0 + 1);
      if (e.t) y0 = Math.min(gy, y1 - 1);
      if (e.b) y1 = Math.max(gy, y0 + 1);
      const b = [x0, y0, x1 - x0, y1 - y0];
      groups()[gi].frames[fi] = b[2] === M.size[0] && b[3] === M.size[1] ? b.slice(0, 2) : b;
      drag.moved = drag.moved || b.some((v, i) => v !== drag.start[i]);
      draw(); showFrame();
    } else if (drag.kind === "move") {
      const o = groups()[gi].frames[fi];
      o[0] = drag.start[0] + px - drag.from[0];
      o[1] = drag.start[1] + py - drag.from[1];
      drag.moved = drag.moved || o[0] !== drag.start[0] || o[1] !== drag.start[1];
      draw(); showFrame();
    } else {
      drag.to = [px, py];
      draw();
      const [x0, y0] = drag.from;
      ctx.setLineDash([4, 3]); ctx.strokeStyle = "#fff"; ctx.lineWidth = 1;
      ctx.strokeRect(Math.min(x0, px) * zoom, Math.min(y0, py) * zoom, (Math.abs(px - x0) + 1) * zoom, (Math.abs(py - y0) + 1) * zoom);
      ctx.setLineDash([]);
    }
  });

  window.addEventListener("mouseup", () => {
    if (!drag) return;
    const d = drag; drag = null;
    if (d.kind === "move" || d.kind === "resize") { if (d.moved) changed(); return; }
    const [x0, y0] = d.from, [x1, y1] = d.to;
    const w = Math.abs(x1 - x0) + 1, h = Math.abs(y1 - y0) + 1;
    if (w < 3 || h < 3) return;                  // (a click on the sheet, not a box)
    const o = w === M.size[0] && h === M.size[1] ? [Math.min(x0, x1), Math.min(y0, y1)]
                                                 : [Math.min(x0, x1), Math.min(y0, y1), w, h];
    addFrame(o);
  });

  canvas.addEventListener("dblclick", (ev) => {
    const [px, py] = at(ev);
    if (hit(px, py)) return;
    addFrame([px - Math.floor(M.size[0] / 2), py - Math.floor(M.size[1] / 2)]);
  });

  function addFrame(o) {
    if (!groups().length) { status("Add a group of frames first", "err"); return; }
    const g = groups()[gi];
    g.frames.push(o);
    if (g.frames.length > 1) g.list = true;
    fi = g.frames.length - 1;
    renderGroups(); changed(); showFrame();
  }

  function removeFrame() {
    const g = groups()[gi];
    if (!g) return;
    if (g.frames.length === 1) { status(`${g.name} needs a frame: remove the group instead`, "err"); return; }
    g.frames.splice(fi, 1);
    fi = Math.min(fi, g.frames.length - 1);
    renderGroups(); changed(); showFrame();
  }

  document.addEventListener("keydown", (ev) => {
    if (!active || !M || ev.target.matches("input, select, textarea")) return;
    const g = groups()[gi], o = g && g.frames[fi];
    const arrows = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
    if (o && arrows[ev.key]) {
      ev.preventDefault();
      const [dx, dy] = arrows[ev.key].map((v) => v * (ev.shiftKey ? 8 : 1));
      if (ev.altKey) {                           // resize: the frame becomes a box of its own
        const b = box(o);
        b[2] = Math.max(1, b[2] + dx); b[3] = Math.max(1, b[3] + dy);
        g.frames[fi] = b[2] === M.size[0] && b[3] === M.size[1] ? b.slice(0, 2) : b;
      } else {
        o[0] += dx; o[1] += dy;
      }
      changed(); showFrame(); scrollToFrame();
    } else if (o && (ev.key === "Delete" || ev.key === "Backspace")) {
      ev.preventDefault(); removeFrame();
    } else if (ev.key === "Tab" && g) {
      ev.preventDefault();
      const all = groups().flatMap((gg, i) => gg.frames.map((_, j) => [i, j]));
      const k = all.findIndex(([i, j]) => i === gi && j === fi);
      [gi, fi] = all[(k + (ev.shiftKey ? -1 : 1) + all.length) % all.length];
      renderGroups(); draw(); showFrame(); scrollToFrame();
    }
  });

  $("sp-zoom").onchange = (e) => { zoom = +e.target.value; draw(); scrollToFrame(); };

  // --- the form ---------------------------------------------------------------------

  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  // a group's name goes to the Games tab's Groups (games.js reads this on arriving at #games)
  $("sp-form").addEventListener("click", (ev) => {
    if (ev.target.closest("a[data-togroups]")) sessionStorage.setItem("gamesSection", "groups");   // (the link goes on to #games)
  });

  // where an enemy comes on: by group (the levels whose scenes are in a group that has it in its pool), and the
  // levels that add it to their own (a level's "enemies" in mario.json; the pools are games.example.json's)
  function usedIn() {
    const uses = (S.used_in || {})[M.name] || [];
    const list = uses.map((u) => `${u.added ? esc(u.where)
      : `<a href="#games" data-togroups title="This group in the Games tab's Groups">${esc(u.where)}</a>`}${!u.added && u.levels > 1 ? ` <span class="dim">(${u.levels} levels)</span>` : ""}${
      u.weight !== 1 ? ` <span class="dim">×${u.weight}</span>` : ""}${u.added ? ' <span class="dim">(added)</span>' : ""}`).join(", ");
    return `<div class="sp-used" title="Each group of look-alike levels that has it in its pool, and each level that adds it, with its weight there">Used in: ${
      list || '<span class="warn">not used anywhere</span> <span class="dim">(it only comes on where the pool of a group or a level lists it)</span>'}</div>`;
  }

  // what an effect is, where it shows, and how its frames are laid out
  function effectNote() {
    if (S.elements && S.elements[M.effect]) return elementNote();
    const what = S.effects[M.effect] || "";
    const whose = M.shared ? "every game's, unless the game has its own (mario.json's \"bubble\")"
      : `${M.game}'s own (mario.json's "games" → "${M.game}" → "${M.effect}")`;
    const how = M.effect === "bubble" ? "One frame, in a group called bubble."
      : "One group named " + M.effect + " (a frame a step), or groups step1, step2... in order, each step one frame or a choice of frames (picked at random).";
    return `<div class="sp-used">${esc(what[0].toUpperCase() + what.slice(1))}: ${esc(whose)}.<br><span class="dim">${esc(how)}</span></div>`;
  }

  // what a game's element (clock digits, 1-up, star, smoke, prop) is and where it's kept
  const ELEMENT_WHERE = {
    digits: (g) => `"games" → "${g}" → "digits"`,
    oneup: (g, n) => n === "smb1_oneup" ? '"oneup" (every game\'s unless it has its own)' : `"games" → "${g}" → "oneup"`,
    oneup_label: (g) => `"games" → "${g}" → "oneup" ("label" and "label_sheet": it's off another sheet)`,
    star: (g) => `"games" → "${g}" → "star"`,
    smoke: () => '"smoke"',
    prop: (g, n) => `"props" → "${n}"`,
  };
  const ELEMENT_HOW = {
    digits: "Ten groups, 0 to 9, one frame each (x, y, width, height); the clock cuts them from the sheet as they are.",
    oneup: "Groups oneup (overground), underground and underwater (the same mushroom in those colors), and label (its \"1UP\"), one frame each.",
    oneup_label: "One group, label, one frame: this is its sheet, not the mushroom's.",
    star: "One group, star: its frames in order, as it flashes.",
    smoke: "One group, smoke: its frames in order.",
    prop: "One group, prop, one frame (x, y, width, height). Saved to the repo's mario.json only.",
  };
  function elementNote() {
    const where = ELEMENT_WHERE[M.effect](M.game, M.name);
    const what = S.elements[M.effect];
    return `<div class="sp-used">${esc(what[0].toUpperCase() + what.slice(1))}: mario.json's ${esc(where)}.<br>
      <span class="dim">${esc(ELEMENT_HOW[M.effect])}</span></div>`;
  }

  // where a save goes: "mine" (sprites.json, read over the repo's entries) or "repo"
  // (mario.json / characters.json themselves); remembered in this browser
  const saveTo = () => M && M.effect === "prop" ? "repo" : localStorage.getItem("spritesSaveTo") || "mine";   // (props are only in the repo's file)

  function yoursNote() {
    if (!original || M.isNew || !original.yours || !original.yours.length) return "";
    const what = original.in_repo ? `sprites.json changes its ${original.yours.map(esc).join(", ")}`
      : "it's only in your sprites.json";
    return `<p class="small sp-yours-note"><span class="sp-yours">●</span> Yours: ${what}.
      <button id="f-revert" title="Take it out of sprites.json">${original.in_repo ? "Back to the repo's" : "Remove it"}</button></p>`;
  }

  // keys the code reads that have no control of their own yet (the rest of Other is
  // read by nothing, and flagged)
  const OTHER_KEYS = {
    shot: ["enemy", 'what it throws: "frames" (its group), "at" (where from), "speed", "chance"'],
    walk_frame_time: ["character", "seconds each walking frame shows (0.1)"],
    speed: ["character", "how fast he walks (7)"],
  };
  function otherNote() {
    const keys = Object.keys(M.other).filter((k) => !k.startsWith("_"));
    if (!keys.length) return "";
    return `<ul class="sp-other-keys small">${keys.map((k) => {
      const known = OTHER_KEYS[k];
      return known && (!known[0] || known[0] === M.kind)
        ? `<li><strong>${esc(k)}</strong>: ${esc(known[1])}</li>`
        : `<li class="warn"><strong>${esc(k)}</strong>: nothing reads this${M.cls ? ` (not a ${esc(M.cls)} setting)` : ""}</li>`;
    }).join("")}</ul>`;
  }

  // The form is in tabs, so each part has room: Sheet (what it's cut from), Frames,
  // Colors (see-through and swapped), and Behavior (an enemy's moves and settings) or
  // More (a character's or effect's other keys and notes). The preview stays on top.
  const PANES = { sheet: "Sheet", frames: "Frames", colors: "Colors", behavior: "Behavior", more: "More" };
  function panes() {
    return ["sheet", "frames", "colors", M.kind === "enemy" ? "behavior" : "more"];
  }
  let pane = localStorage.getItem("spritesPane") || "frames";

  function renderForm() {
    const f = $("sp-form");
    if (!M) { f.innerHTML = ""; return; }
    if (!panes().includes(pane)) pane = pane === "behavior" || pane === "more" ? panes()[3] : "frames";
    const enemy = M.kind === "enemy", effect = M.kind === "effect";
    const count = { colors: M.transparent.length + M.recolor.length, behavior: Object.keys(M.values).length,
                    frames: groups().length };
    f.innerHTML = `
     <div class="sp-form-top">
      <div class="sp-head">
        <h3 class="${dirty ? "dirty" : ""}">${M.isNew ? "New " + M.kind : esc(M.name)}</h3>
        <span class="small">${M.kind}${M.cls ? " · " + esc(M.cls) : ""}</span>
      </div>
      ${yoursNote()}
      <div class="sp-top-row">
        <canvas id="f-preview" title="${esc(groups()[gi]?.name || "")}, at about the game's rate"></canvas>
        <div class="sp-top-info">
          ${enemy && !M.isNew ? usedIn() : ""}
          ${effect ? effectNote() : ""}
          <div class="small">Preview: <strong>${esc(groups()[gi]?.name || "none")}</strong><br>
            <label class="check"><input type="checkbox" id="f-mirror"> the other way</label></div>
        </div>
      </div>
      <nav class="sp-tabs">${panes().map((p) => `<button data-pane="${p}" class="${p === pane ? "on" : ""}">${PANES[p]}${
        count[p] ? ` <span class="n">${count[p]}</span>` : ""}</button>`).join("")}</nav>
     </div>
     <div class="sp-form-body">${PANE_HTML[pane]()}</div>

     <div class="sp-actions">
      <div class="row">
        <button id="f-save" class="primary">Save</button>
        <button id="f-discard">Discard</button>
        <span class="grow"></span>
        <button id="f-try" title="Save, then watch it in Live">${effect ? "Save and go to Live" : "Save and try in Live"}</button>
      </div>
      <div class="row small"><label for="f-to">Save to</label>
        <select id="f-to" title="sprites.json: yours, not committed, read over the repo's entries (only what differs is kept). The repo's entry: mario.json or characters.json themselves.">
          <option value="mine" ${saveTo() === "mine" ? "selected" : ""}>my sprites.json</option>
          <option value="repo" ${saveTo() === "repo" ? "selected" : ""}>the repo's entry</option></select></div>
      <div class="status" id="f-status"></div>
     </div>`;
    renderGroups(); showFrame();
    wantReplay();
  }

  const PANE_HTML = {
    sheet: () => {
      const enemy = M.kind === "enemy", effect = M.kind === "effect";
      return `<section class="sp-sec">
        <div class="sp-grid">
          ${M.isNew && effect ? `<label for="f-effect">Effect</label>
            <select id="f-effect">${Object.keys(S.effects).map((k) => `<option ${k === M.effect ? "selected" : ""}>${k}</option>`).join("")}</select>` : ""}
          ${M.isNew && !effect ? `<label for="f-name">Name</label>
            <input id="f-name" value="${esc(M.name)}" placeholder="e.g. smw_goomba (its game, then what it is)">` : ""}
          ${enemy ? `<label for="f-family" title="The character it's a form of: the list puts a family's entries together (only the picker reads it)">Family</label>
            <div><input id="f-family" list="f-families" value="${esc(M.family)}" placeholder="none, e.g. koopa">
            <datalist id="f-families">${S.families.map((n) => `<option>${n}</option>`).join("")}</datalist></div>` : ""}
          <label for="f-sheet">Sheet</label>
          <select id="f-sheet" title="${esc(M.sheet)}">${S.sheets.map((s) =>
            `<option value="${esc(s)}" ${s === M.sheet ? "selected" : ""}>${esc(sheetName(s))}</option>`).join("")}</select>
          <label for="f-w">Frame size</label>
          <div class="row">
            <input type="number" id="f-w" min="1" value="${M.size[0]}" aria-label="width"> ×
            <input type="number" id="f-h" min="1" value="${M.size[1]}" aria-label="height">
          </div>
          ${effect ? "" : `<span></span><label class="check" title="The sheet draws it facing left (it's mirrored to face right)"><input type="checkbox" id="f-faces" ${M.facesLeft ? "checked" : ""}> The sheet draws it facing left</label>`}
        </div>
        <p class="small muted">The sheet is an ID; which file it is, is the Sheets tab's. A frame's own size can differ: drag its edges on the sheet.</p>
      </section>`;
    },

    frames: () => {
      const enemy = M.kind === "enemy", effect = M.kind === "effect";
      return `<section class="sp-sec">
        <div class="row">${VARIANTS.filter((v) => M.sets[v]).map((v) =>
          `<button data-variant="${v}" class="${v === variant ? "on-btn" : ""}">${VARIANT_LABEL[v]}</button>`).join("")}
          ${enemy && VARIANTS.some((v) => !M.sets[v]) ? `<select id="f-add-variant"><option value="">+ indoor colors…</option>${
            VARIANTS.filter((v) => !M.sets[v]).map((v) => `<option value="${v}">${VARIANT_LABEL[v]}</option>`).join("")}</select>` : ""}
        </div>
        <div id="f-groups" class="sp-groups"></div>
        <div class="row">
          <input id="f-group-name" class="grow" list="f-names" placeholder="${effect ? (S.elements && S.elements[M.effect] ? "its groups are fixed (see above)" : M.effect === "bubble" ? "a bubble is one group, bubble" : `new group: step1, step2...`) : "new group, e.g. walk"}">
          <datalist id="f-names"></datalist>
          <button id="f-add-group">+ group</button>
        </div>
      </section>
      <section class="sp-sec">
        <div class="sp-frame">
          <span class="small">Selected frame <span id="f-frame-note"></span></span>
          <div id="f-frame" class="sp-xywh"></div>
        </div>
      </section>`;
    },

    colors: () => colorsHtml(),

    behavior: () => `<section class="sp-sec">${replayHtml()}</section>
      <section class="sp-sec sp-impact">
        <div class="row small"><button id="f-impact" ${M.isNew ? "disabled title=\"Save it first: it's in no scene yet\"" : ""}>What would this change?</button>
          <span class="muted grow">Every scene it's in, run as saved and as it is here, and the minute it's timed to</span></div>
        <div id="f-impact-out">${impactFor === M.name && window.studioImpact ? window.studioImpact.html() : ""}</div>
      </section>
      <section class="sp-sec">
        <div class="sp-grid">
          <label for="f-behavior">Moves</label>
          <select id="f-behavior"><option value="">walk (the default)</option>${S.behaviors.filter((b) => b !== "walk").map((b) =>
            `<option ${b === M.behavior ? "selected" : ""}>${b}</option>`).join("")}</select>
        </div>
        ${settingsTable()}
      </section>
      ${moreHtml()}`,

    more: () => moreHtml(),
  };

  function moreHtml() {
    const other = Object.keys(M.other).length ? JSON.stringify(M.other, null, 1).replace(/\n\s*/g, " ") : "";
    return `<section class="sp-sec">
        ${M.kind === "effect" ? "" : `<label class="sp-lab" for="f-other" title="Any other keys of the entry, as JSON (what has no control of its own)">Other keys</label>
          <textarea id="f-other" rows="3" placeholder="nothing else">${esc(other)}</textarea>${otherNote()}`}
        <label class="sp-lab" for="f-comment">Notes</label>
        <textarea id="f-comment" rows="4" placeholder="anything worth knowing about it (its _comment)">${esc(M.comment)}</textarea>
      </section>`;
  }

  // --- its colors: see-through, and swapped ("recolor") -----------------------------------

  const rgbKey = (c) => (c[0] << 16) | (c[1] << 8) | c[2];
  const hex = (c) => "#" + c.map((v) => v.toString(16).padStart(2, "0")).join("");
  const fromHex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  let pick = null;                                  // picking a color off the sheet: "keys" or "swap"

  // the colors in its frames (every set's), most used first, see-through ones left out
  let paletteCache = { key: "", colors: [] };
  function palette() {
    if (!sheet) return [];
    const key = JSON.stringify([M.sheet, M.size, M.sets, M.transparent]);
    if (key === paletteCache.key) return paletteCache.colors;
    const keys = keyed(), n = new Map();
    for (const set of Object.values(M.sets))
      for (const g of set)
        for (const o of g.frames) {
          const [x, y, w, h] = box(o);
          for (let j = Math.max(0, y); j < Math.min(sheet.h, y + h); j++)
            for (let i = Math.max(0, x); i < Math.min(sheet.w, x + w); i++) {
              const s = (j * sheet.w + i) * 4;
              if (sheet.data[s + 3] === 0) continue;
              const k = (sheet.data[s] << 16) | (sheet.data[s + 1] << 8) | sheet.data[s + 2];
              if (!keys.has(k)) n.set(k, (n.get(k) || 0) + 1);
            }
        }
    const colors = [...n.entries()].sort((a, b) => b[1] - a[1]).slice(0, 32)
      .map(([k]) => [(k >> 16) & 255, (k >> 8) & 255, k & 255]);
    paletteCache = { key, colors };
    return colors;
  }

  function colorsHtml() {
    const swatch = (c, extra = "") => `<i class="sw" style="background: rgb(${c.join(",")})" title="rgb(${c.join(", ")})" ${extra}></i>`;
    const swapped = new Set(M.recolor.map(([a]) => rgbKey(a)));
    const donors = S.entries.filter((e) => e.spec && e.spec.recolor && e.name !== M.name);
    return `<section class="sp-sec">
        <h4>See-through</h4>
        <p class="small muted">The sheet's background: these colors are left out where it's cut.</p>
        <div class="row wrap" id="f-keys">${M.transparent.map((c, i) =>
          `<span class="swatch">${swatch(c)}<button data-key="${i}" title="Remove">×</button></span>`).join("") || '<span class="small muted">none</span>'}
          <button id="f-pick" class="${pick === "keys" ? "on-btn" : ""}" title="Then click the color on the sheet">+ pick from the sheet</button></div>
      </section>
      <section class="sp-sec">
        <h4>Swapped colors</h4>
        <p class="small muted">Each color on the left is drawn as the one on the right (SMW's Luigi: Mario's frames in Luigi's greens).
          If your sheet's colors aren't the repo's, these are what to fix.</p>
        <div class="sp-swaps">${M.recolor.map(([a, b], i) => `<div class="swap">
            ${swatch(a)}<span class="arrow">→</span>
            <input type="color" data-swap-to="${i}" value="${hex(b)}" title="rgb(${b.join(", ")})">
            <code class="small">${hex(a)} → ${hex(b)}</code>
            <button data-swap-del="${i}" title="Remove">×</button></div>`).join("") || '<span class="small muted">none: drawn as the sheet has it</span>'}</div>
        <div class="small muted">Its colors (click one to swap it):</div>
        <div class="sp-palette">${palette().map((c) =>
          `<button class="pal ${swapped.has(rgbKey(c)) ? "used" : ""}" data-pal="${c.join(",")}" title="rgb(${c.join(", ")})${swapped.has(rgbKey(c)) ? ": swapped" : ""}" style="background: rgb(${c.join(",")})"></button>`).join("")
          || '<span class="small muted">no frames yet</span>'}</div>
        <div class="row">
          <button id="f-pick-swap" class="${pick === "swap" ? "on-btn" : ""}" title="Then click the color on the sheet">+ pick from the sheet</button>
          ${donors.length ? `<select id="f-copy-colors"><option value="">Copy another's…</option>${
            donors.map((e) => `<option value="${esc(e.name)}">${esc(e.name)} (${e.spec.recolor.length})</option>`).join("")}</select>` : ""}
          ${M.recolor.length ? '<button id="f-swap-clear">Clear</button>' : ""}
        </div>
      </section>`;
  }

  function addSwap(c) {
    if (M.recolor.some(([a]) => rgbKey(a) === rgbKey(c))) { status(`rgb(${c.join(", ")}) is already swapped`, ""); return; }
    M.recolor.push([c.slice(), c.slice()]);
    renderForm(); changed();
    const inputs = document.querySelectorAll("[data-swap-to]");
    const last = inputs[inputs.length - 1];
    if (last) { last.focus(); try { last.showPicker(); } catch (e) { /* (not on every browser) */ } }
  }

  // --- its movement, replayed: the real class run against Mario (studio/tabs/sprites.py: replay) ----
  // Every change to its settings runs it again, unsaved. Its path is drawn over the panel
  // in a color per state (hang, swoop...), the time each state takes under it; a
  // setting's row, hovered, picks out the states it shapes.

  let replay = null, replayKey = "", replayAt = null, replaySeed = null, replayTimer = 0, replayBusy = false;
  let rIdx = 0, rPlay = true, rLight = null, logNow = -1, impactFor = null;
  const replayImg = new Image();
  const RS = 4;                                     // (the panel at 4×)

  function replayHtml() {
    const r = replay;
    const scenes = r && r.scenes ? r.scenes : [];
    return `<div class="sp-replay">
        <canvas id="f-replay" width="${window.PANEL.w * RS}" height="${window.PANEL.h * RS}" title="Click to pause or play"></canvas>
        <div class="sp-tl" id="f-tl">${r && r.segments ? r.segments.map((g) =>
          `<div class="seg" data-state="${esc(g.state)}" style="flex: ${g.n}; ${g.state ? `background: ${stateColor(g.state)}` : ""}"
            title="${esc(g.state || "not on the panel")}: ${(g.n * r.dt).toFixed(1)} s">${g.n * r.dt > 0.6 ? esc(g.state || "") : ""}</div>`).join("")
          + (r.touchRuns || []).map((g) => `<i class="touch" style="left: ${g.from / r.frames * 100}%; width: ${Math.max(0.6, (g.to - g.from + 1) / r.frames * 100)}%"
            title="Touches Mario: ${((g.to - g.from + 1) * r.dt).toFixed(2)} s"></i>`).join("")
          + (r.log || []).filter((n) => !n.auto).map((n) => `<i class="mark" style="left: ${n.i / r.frames * 100}%" title="${esc(n.text)}"></i>`).join("")
          + '<i class="head" id="f-tl-head"></i>' : ""}</div>
        <div class="row small sp-replay-bar">
          <button id="f-rplay" title="Play or pause (or click the panel)">${rPlay ? "❚❚" : "▶"}</button>
          <span id="f-rinfo" class="grow">${r ? (r.came ? `${esc(r.class || "")} · ${(r.frames * r.dt).toFixed(1)} s ${touchNote(r)}` : '<span class="warn">it never came in here</span>') : "running it…"}</span>
          ${scenes.length ? `<select id="f-rscene" title="The scene it's tried in (★: one whose mix has it)">${scenes.map(([li, pi, name, mine]) =>
            `<option value="${li},${pi}" ${r.at[0] === li && r.at[1] === pi ? "selected" : ""}>${mine ? "★ " : ""}${esc(name)}</option>`).join("")}</select>` : ""}
        </div>
        <div class="small muted" id="f-rerr"></div>
        ${r && r.log && r.log.length ? `<ol class="sp-log" id="f-log" title="What happens, and why: click one to go to it">${r.log.map(logItem).join("")}</ol>` : ""}
      </div>`;
  }

  // One line of the replay's log: what Mario decides (with the numbers that decide it) or
  // what it does next, when, and what's behind it: his game's values (to the Moves page)
  // and its own settings (to their row here)
  function logItem(n, k) {
    const refs = n.refs.map(([kind, name]) => {
      if (kind === "tune") return `<a href="#moves" class="ref" data-tune="${esc(name)}" title="${esc(M.game)}'s ${esc(name)}, in the Moves tab: every ${esc(M.game)} enemy goes by it">${esc(name)} ↗</a>`;
      const st = M.settings.find((x) => x.key === name);
      const v = st ? (name in M.values ? M.values[name] : st.default) : null;
      return `<button type="button" class="ref own" data-goto="${esc(name)}" title="Its own setting: go to it">${esc(name)}${
        st && v !== null && v !== undefined ? ` ${esc(fmt(v))}${WORDS.includes(st.unit) ? "" : " " + esc(st.unit)}` : ""}</button>`;
    }).join("");
    return `<li data-at="${n.i}" data-k="${k}" class="${n.auto ? "auto" : ""}"><span class="at">${(n.i * replay.dt).toFixed(1)} s</span>
      <span class="txt">${esc(n.text)}</span>${refs ? `<span class="refs">${refs}</span>` : ""}</li>`;
  }

  // the log: what he decided, frame by frame (Hero.notes), and each change of its state
  function buildLog(r) {
    const log = [];
    let at = 0;
    r.segments.forEach((g, k) => {
      const prev = r.segments[k - 1];
      if (k && prev.state && g.state) {
        const refs = M.settings.filter((s) => (statesOf(s.key) || []).includes(prev.state)).map((s) => ["setting", s.key]);
        log.push({ i: at, auto: true, refs, text: `${prev.state} for ${(prev.n * r.dt).toFixed(1)} s, then ${g.state}` });
      }
      at += g.n;
    });
    r.track.forEach((f, i) => (f.n || []).forEach((n) => log.push({ i, text: n.text, refs: n.refs })));
    return log.sort((a, b) => a.i - b.i || (a.auto ? -1 : 0) - (b.auto ? -1 : 0));
  }

  // Where it touches Mario when it shouldn't (drawn over him: not a stomp, not harmless)
  function touchNote(r) {
    if (!r.touchRuns || !r.touchRuns.length) return '<span class="sp-ok" title="None of it is ever drawn over Mario, short of a stomp">· never touches Mario</span>';
    const n = r.touchRuns.reduce((a, g) => a + g.to - g.from + 1, 0);
    const states = [...new Set(r.touchRuns.flatMap((g) => g.states))];
    return `<button type="button" class="sp-touch" id="f-rtouch" title="Go to where it first touches him">⚠ touches Mario ${(n * r.dt).toFixed(1)} s
      (${states.map(esc).join(", ")}), from ${(r.touchRuns[0].from * r.dt).toFixed(1)} s</button>`;
  }

  function stateColor(state) {
    const i = replay && replay.states ? replay.states.indexOf(state) : 0;
    return `hsl(${HUES[(i < 0 ? 0 : i) % HUES.length]} 70% 55%)`;
  }

  function wantReplay(now) {
    if (!M || M.kind !== "enemy" || pane !== "behavior") return;
    const key = JSON.stringify([toSpec(), replayAt, replaySeed]);
    if (key === replayKey && !now) return;
    clearTimeout(replayTimer);
    replayTimer = setTimeout(() => runReplay(key), now ? 0 : 250);
  }

  async function runReplay(key) {
    if (replayBusy) { replayTimer = setTimeout(() => runReplay(key), 150); return; }
    replayBusy = true;
    const name = M.isNew ? (prefixOf(gameOf(M.sheet)) + "new_one") : M.name;
    let res;
    try {
      const r = await fetch("api/sprites/replay", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, spec: toSpec(), at: replayAt, ...(replaySeed != null ? { seed: replaySeed } : {}) }),
      });
      res = await r.json();
      if (!r.ok || !res.ok) throw new Error(res.error || r.statusText);
    } catch (e) {
      replayBusy = false;
      const el = $("f-rerr");
      if (el) el.innerHTML = `<span class="warn">Couldn't run it: ${esc(e.message)}</span>`;
      return;
    }
    replayBusy = false;
    replayKey = key;
    res.states = [];
    res.segments = [];
    for (const f of res.track) {
      const st = f.e ? f.e[4] : null;
      if (st && !res.states.includes(st)) res.states.push(st);
      const last = res.segments[res.segments.length - 1];
      if (last && last.state === st) last.n++; else res.segments.push({ state: st, n: 1 });
    }
    res.touchRuns = [];
    res.track.forEach((f, i) => {
      if (!f.t) return;
      const last = res.touchRuns[res.touchRuns.length - 1];
      if (last && last.to === i - 1) last.to = i; else res.touchRuns.push({ from: i, to: i, states: [] });
      const g = res.touchRuns[res.touchRuns.length - 1];
      if (f.e && !g.states.includes(f.e[4])) g.states.push(f.e[4]);
    });
    replayImg.src = res.strip;
    await replayImg.decode().catch(() => {});
    if (!replay || rIdx >= res.frames) rIdx = 0;
    res.name = M.name;
    replay = res;
    res.log = buildLog(res);
    logNow = -1;
    const holder = document.querySelector(".sp-replay");
    if (holder && M && pane === "behavior") holder.outerHTML = replayHtml();
  }

  // what a setting shapes: the states it says, else those its key names (hang, swoop_time)
  function statesOf(key) {
    if (!replay) return null;
    const s = M.settings.find((x) => x.key === key);
    if (s && s.states && s.states.length) return s.states;
    const parts = key.split("_");
    const hit = replay.states.filter((st) => key === st || parts.includes(st) || key.startsWith(st));
    return hit.length ? hit : null;
  }

  function replayTick() {
    setTimeout(replayTick, 1000 / 30);
    const c = $("f-replay");
    if (!active || !c || !replay || !replayImg.complete) return;
    if (rPlay) rIdx = (rIdx + 1) % replay.frames;
    const cx = c.getContext("2d");
    cx.imageSmoothingEnabled = false;
    cx.drawImage(replayImg, 0, rIdx * replay.h, replay.w, replay.h, 0, 0, replay.w * RS, replay.h * RS);
    cx.fillStyle = "rgba(0, 0, 0, .25)";
    cx.fillRect(0, 0, c.width, c.height);
    // its path: where its middle was, a dot every other frame, in its state's color
    replay.track.forEach((f, i) => {
      if (!f.e || i % 2) return;
      const [x, top, , h, st] = f.e;
      cx.globalAlpha = rLight && !rLight.includes(st) ? 0.15 : i <= rIdx ? 1 : 0.55;
      cx.fillStyle = stateColor(st);
      cx.fillRect(x * RS - 2, (top + h / 2) * RS - 2, 4, 4);
    });
    cx.globalAlpha = 1;
    const f = replay.track[rIdx];
    if (f && f.e) {                                  // where it is now
      const [x, top, w, h] = f.e;
      cx.strokeStyle = "#fff";
      cx.strokeRect((x - w / 2) * RS + 0.5, top * RS + 0.5, w * RS - 1, h * RS - 1);
    }
    if (f && f.t) {                                  // touching him: where, and the panel edged red
      const [x0, y0, x1, y1] = f.t;
      cx.strokeStyle = "#ff3b30";
      cx.lineWidth = 2;
      cx.strokeRect(x0 * RS - 2, y0 * RS - 2, (x1 - x0) * RS + 4, (y1 - y0) * RS + 4);
      cx.strokeRect(1, 1, c.width - 2, c.height - 2);
      cx.lineWidth = 1;
    }
    const head = $("f-tl-head");
    if (head) head.style.left = (rIdx / Math.max(1, replay.frames - 1) * 100) + "%";
    document.querySelectorAll("#f-tl .seg").forEach((el) => {
      el.style.opacity = rLight && !rLight.includes(el.dataset.state) ? 0.25 : 1;
    });
    // the log: the latest line at or before now stands out; what's still to come is dim
    const log = $("f-log");
    if (log && replay.log) {
      let k = -1;
      replay.log.forEach((n, j) => { if (n.i <= rIdx) k = j; });
      if (k !== logNow) {
        logNow = k;
        log.querySelectorAll("li").forEach((li) => {
          const j = +li.dataset.k;
          li.classList.toggle("now", j === k);
          li.classList.toggle("later", replay.log[j].i > rIdx);
        });
        const li = log.querySelector("li.now");
        if (li) log.scrollTop = Math.max(0, li.offsetTop - log.offsetTop - log.clientHeight / 2 + li.offsetHeight / 2);
      }
    }
  }

  function scrub(ev) {
    const el = $("f-tl");
    if (!el || !replay) return;
    const r = el.getBoundingClientRect();
    rIdx = Math.max(0, Math.min(replay.frames - 1, Math.round((ev.clientX - r.left) / r.width * (replay.frames - 1))));
  }
  let scrubbing = false;
  $("sp-form").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-edit-element]");     // (from the 1-up's view)
    if (b) open(S.entries.find((e) => e.kind === "effect" && e.name === b.dataset.editElement));
  });

  $("sp-form").addEventListener("mousedown", (ev) => {
    if (ev.target.closest("#f-tl")) { scrubbing = true; rPlay = false; scrub(ev); syncPlay(); ev.preventDefault(); }
    else if (ev.target.id === "f-replay") { rPlay = !rPlay; syncPlay(); }
    else if (ev.target.closest("#f-log li") && !ev.target.closest(".ref") && replay) {
      rIdx = +ev.target.closest("#f-log li").dataset.at; rPlay = false; syncPlay();
    }
    else if (ev.target.closest("#f-rtouch") && replay && replay.touchRuns.length) {
      rIdx = replay.touchRuns[0].from; rPlay = false; syncPlay(); ev.preventDefault();
    }
  });
  window.addEventListener("mousemove", (ev) => { if (scrubbing) scrub(ev); });
  window.addEventListener("mouseup", () => { scrubbing = false; });
  function syncPlay() { const b = $("f-rplay"); if (b) b.textContent = rPlay ? "❚❚" : "▶"; }
  $("sp-form").addEventListener("mouseover", (ev) => {
    const row = ev.target.closest("[data-row]");
    rLight = row ? statesOf(row.dataset.row) : null;
  });
  $("sp-form").addEventListener("mouseleave", () => { rLight = null; });

  // a number's slider: from 0 (or below, if it can be) to a good way past the default
  // and the game's, in steps that suit its unit
  function sliderRange(s) {
    const nums = [s.default, s.game, M.values[s.key]].flat().filter((x) => typeof x === "number");
    if (!nums.length || [s.default].flat().some((x) => typeof x !== "number")) return null;
    const step = { frames: 1, px: 1, "px/s": 0.5, "px/s up": 0.5, "px/s/s": 1, s: 0.05, chance: 0.01 }[s.unit] || 0.05;
    const base = Math.max(...[s.default, s.game].flat().filter((x) => typeof x === "number").map(Math.abs), step * 10);
    let max = s.unit === "chance" ? 1 : base * 2.5;
    max = Math.max(max, ...nums.map((x) => Math.abs(x) * 1.1));
    const mag = Math.pow(10, Math.floor(Math.log10(max)));
    max = Math.ceil(max / mag) * mag;
    return { min: nums.some((x) => x < 0) ? -max : 0, max, step };
  }

  // --- its settings ---------------------------------------------------------------------
  // Every setting its class reads (settings.py), with its default in its game, what the
  // game has, and the entry's override if any. An override is taken to be what the game
  // has for this one (SMW's blue Koopa is quicker) unless the entry says why it isn't
  // ("_why"). A row is marked where what it ends up with isn't the game's, with why:
  // from the code (its default) or the entry.

  const r3 = (v) => Array.isArray(v) ? v.map(r3) : typeof v === "number" ? Math.round(v * 1000) / 1000 : v;
  const same = (a, b) => JSON.stringify(r3(a)) === JSON.stringify(r3(b));
  function fmt(v) {
    if (v === null || v === undefined) return "none";
    if (Array.isArray(v)) return v.map(fmt).join(", ");
    if (typeof v === "boolean") return v ? "yes" : "no";
    if (typeof v === "number") return String(r3(v));
    return String(v);
  }
  function parseSetting(text, s) {
    text = text.trim();
    if (text === "") return undefined;
    if (text === "none") return null;
    const nums = text.split(/[,\s]+/).filter(Boolean).map(Number);
    if (nums.some((n) => Number.isNaN(n))) throw new Error(`${s.key}: numbers, e.g. ${fmt(s.default)}`);
    if (Array.isArray(s.default)) {
      if (nums.length !== s.default.length) throw new Error(`${s.key}: ${s.default.length} numbers, e.g. ${fmt(s.default)}`);
      return nums;
    }
    if (nums.length !== 1) throw new Error(`${s.key}: one number, e.g. ${fmt(s.default)}`);
    return nums[0];
  }

  // settings that aren't a number, each with its own control: a flag (yes or no), a
  // choice (one of its options), an enemy (another of its game's), groups (of its own)
  const WORDS = ["flag", "choice", "enemy", "groups"];
  function settingInput(s, has) {
    const v = M.values[s.key];
    const opt = (val, label, on) => `<option value="${esc(val)}" ${on ? "selected" : ""}>${esc(label)}</option>`;
    if (s.unit === "flag")
      return `<select data-set="${s.key}">${opt("", `${s.default ? "yes" : "no"} (default)`, !has)}${
        opt("true", "yes", has && v === true)}${opt("false", "no", has && v === false)}</select>`;
    if (s.unit === "choice") {
      const opts = (s.options || []).slice();
      if (has && !opts.includes(v)) opts.push(v);           // (one its class doesn't know: kept, and flagged)
      return `<select data-set="${s.key}">${opt("", `${s.default == null ? "neither" : s.default} (default)`, !has)}${
        opts.map((o) => opt(o, (s.options || []).includes(o) ? o : `${o} (nothing reads this)`, has && v === o)).join("")}</select>`;
    }
    if (s.unit === "enemy") {
      const names = S.entries.filter((e) => e.kind === "enemy" && e.game === M.game && e.name !== M.name).map((e) => e.name);
      if (has && v && !names.includes(v)) names.push(v);
      return `<select data-set="${s.key}">${opt("", `${s.default || "none"} (default)`, !has)}${
        names.map((n) => opt(n, n, has && v === n)).join("")}</select>`;
    }
    if (s.unit === "groups") {
      const pre = s.options || [];
      const names = (M.sets.frames || []).map((g) => g.name).filter((n) => !pre.length || pre.some((p) => n.startsWith(p)));
      const on = new Set(has ? v : s.default || []);
      if (!names.length) return `<span class="dim small">no ${pre.map((p) => p + "…").join(", ") || ""} groups yet</span>`;
      return `<div class="sp-checks">${names.map((n) =>
        `<label class="check"><input type="checkbox" data-set="${s.key}" data-group="${esc(n)}" ${on.has(n) ? "checked" : ""}> ${esc(n)}</label>`).join("")}</div>`;
    }
    return `<input data-set="${s.key}" class="num" value="${has ? esc(fmt(v)) : ""}" placeholder="${esc(fmt(s.default))}">${
      has ? `<button class="reset" data-reset="${s.key}" title="Back to the default (${esc(fmt(s.default))})">↺</button>` : ""}`;
  }

  // a number's slider, under its row: the game's value marked on it
  function sliderHtml(s, has) {
    if (WORDS.includes(s.unit)) return "";
    const r = sliderRange(s);
    if (!r) return "";
    const now = has ? M.values[s.key] : s.default, vals = Array.isArray(now) ? now : [now];
    const pct = (x) => Math.max(0, Math.min(100, (x - r.min) / (r.max - r.min) * 100));
    const games = (Array.isArray(s.game) ? s.game : [s.game]).filter((x) => typeof x === "number");
    return `<div class="sl ${vals.length > 1 ? "pair" : ""}">${vals.map((x, i) =>
        `<input type="range" data-slide="${s.key}" data-i="${i}" min="${r.min}" max="${r.max}" step="${r.step}" value="${x}"
          aria-label="${esc(s.key)}${vals.length > 1 ? (i ? " (most)" : " (least)") : ""}">`).join("")}
        ${games.map((g) => `<span class="tick" style="left: calc(7px + (100% - 14px) * ${pct(g) / 100})" title="The game's: ${esc(fmt(g))}"></span>`).join("")}
        <span class="ends small"><span>${esc(fmt(r.min))}</span><span>${esc(fmt(r.max))}</span></span>
      </div>`;
  }

  function settingsTable() {
    if (!M.settings.length) return "";
    let off = 0;
    const rows = M.settings.map((s) => {
      const has = s.key in M.values, v = has ? M.values[s.key] : s.default;
      const panel = s.game === "panel", why = has && M.why[s.key];
      const differs = has ? !!why : !panel && !same(v, s.game);
      if (differs) off++;
      const input = settingInput(s, has);
      const game = has && !why ? `<span title="Its own value is taken to be the game's for this one">this one's</span>`
        : panel ? `<span class="dim" title="The game has nothing like it: the panel's own">panel's</span>`
        : `${esc(fmt(s.game))}${s.in_game ? ` <span class="dim">(${esc(s.in_game)})</span>` : ""}`;
      const reason = has ? `<input class="sp-why" data-why="${s.key}" value="${esc(M.why[s.key] || "")}" placeholder="if it isn't the game's for this one, why">`
        : differs && s.why ? `<div class="sp-why-text">${esc(s.why)}</div>`
        : differs ? `<div class="sp-why-text dim">not the game's (no reason given yet)</div>` : "";
      return `<div class="sp-set ${has ? "has" : ""} ${differs ? "differs" : ""}" data-row="${s.key}">
          <label title="${esc(s.meaning)}">${esc(s.key)}</label>
          <div class="sp-set-val">${input}<span class="unit">${esc(WORDS.includes(s.unit) ? "" : s.unit)}</span></div>
          <div class="sp-set-game" title="What the game has">${game}</div>
          ${sliderHtml(s, has) ? `<div class="sp-set-slide">${sliderHtml(s, has)}</div>` : ""}
          <div class="sp-set-note">${esc(s.meaning)}${reason}${s.tune && !has ? `<div class="sp-tune">The default is ${esc(M.game)}'s
            <a href="#moves" data-tune="${esc(s.tune)}" title="Change it for every ${esc(M.game)} enemy that goes by it, in the Moves tab">${esc(s.tune)} ↗</a></div>` : ""}</div>
        </div>`;
    }).join("");
    const notes = M.notes.length ? `<div class="sp-notes"><span class="small">Also differs from the game:</span><ul>${
      M.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul></div>` : "";
    return `<div class="sp-sets">
        <div class="sp-set-head small"><span>Setting</span><span>Value (blank: default)</span><span>The game's</span></div>
        ${rows}
        <div class="small sp-set-sum">${M.cls ? esc(M.cls) + " · " : ""}${off ? `${off} not the game's` : "all as the game has them"}</div>
        ${notes}
      </div>`;
  }

  // what class it is (its behavior, stomped, frames) decides its settings: ask again
  // (true if it got them; never throws, so the entry still opens without them)
  async function refreshSettings() {
    if (!M || M.kind !== "enemy") return true;
    let res;
    try {
      const r = await fetch("api/sprites/settings", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind: M.kind, spec: toSpec(), game: M.game }),
      });
      res = await r.json();
      if (!r.ok || !Array.isArray(res.settings)) return false;
    } catch (e) { return false; }
    const keys = new Set(res.settings.map((s) => s.key));
    for (const k of Object.keys(M.values)) if (!keys.has(k)) { M.other[k] = M.values[k]; delete M.values[k]; }
    for (const k of Object.keys(M.other)) if (keys.has(k)) { M.values[k] = M.other[k]; delete M.other[k]; }
    M.settings = res.settings; M.notes = res.notes; M.cls = res.class; M.frames = res.frames || [];
    return true;
  }

  // --- its frame groups: what its class draws (settings.py's Frames) --------------------
  // A group named like one its class declares says what it's for; one nothing declares
  // is flagged (nothing draws it); the declared ones it hasn't got are offered as slots.

  function declared(name) {
    for (const f of M.frames)
      if (f.name === name || (f.name.endsWith("*") && name.startsWith(f.name.slice(0, -1)))) return f;
    if (M.other.shot && M.other.shot.frames === name)
      return { name, meaning: 'what it throws (its "shot" names this group)', need: false, many: true };
    return null;
  }

  function missingGroups() {
    if (variant !== "frames") return [];            // (an indoor set falls back on the outdoor frames)
    const have = new Set(groups().map((g) => g.name));
    return M.frames.filter((f) => !f.name.endsWith("*") && !have.has(f.name));
  }

  function groupNames() {                           // what the new-group box offers
    if (!M.frames.length) return S.frame_names;
    return [...missingGroups().map((f) => f.name), ...M.frames.filter((f) => f.name.endsWith("*")).map((f) => f.name.slice(0, -1))];
  }

  function groupMeaning(g) {
    if (!M.frames.length) return "";
    const f = declared(g.name);
    if (!f) return `<div class="group-meaning warn" title="Its class (${esc(M.cls || "")}) has no group by this name: rename it, or remove it">Nothing draws a group called ${esc(g.name)}</div>`;
    return `<div class="group-meaning">${esc(f.meaning)}${f.need ? ' <span class="dim">(needed)</span>' : ""}</div>`;
  }

  function slotsHtml() {
    const missing = missingGroups();
    if (!missing.length) return "";
    const needed = missing.some((f) => f.need);
    return `<details class="sp-slots" ${needed ? "open" : ""}>
        <summary class="small">${needed ? '<span class="warn">Missing a group it needs</span> · ' : ""}${missing.length} more it can draw</summary>
        ${missing.map((f) => `<div class="slot ${f.need ? "need" : ""}">
          <button data-slot="${esc(f.name)}" title="Add a ${esc(f.name)} group">+ ${esc(f.name)}</button>
          <span class="small">${esc(f.meaning)}${f.many ? "" : ' <span class="dim">(one frame)</span>'}</span></div>`).join("")}
      </details>`;
  }

  function addGroup(name) {
    if (!/^[a-z][a-z0-9_]*$/.test(name)) { status("A group's name is lower case letters, digits and _", "err"); return false; }
    if (groups().some((g) => g.name === name)) { status(`There's already a ${name}`, "err"); return false; }
    const near = groups()[gi]?.frames[fi];
    const b = near ? box(near) : [0, 0, ...M.size];
    const many = !!(declared(name) || {}).many;
    groups().push({ name, list: many, frames: [[b[0], b[1] + b[3] + 2]] });
    gi = groups().length - 1; fi = 0;
    return true;
  }

  // the groups it has can change what class it is (a shell, naked_walk): ask again
  async function groupsChanged() {
    await refreshSettings();
    renderForm(); changed(); scrollToFrame();
  }

  function renderGroups() {
    const el = $("f-groups");
    if (!el) return;
    el.innerHTML = groups().map((g, i) => `
      <div class="group ${i === gi ? "on" : ""}" data-g="${i}">
        <div class="group-head"><span class="dot" style="background: hsl(${hue(i)} 90% 60%)"></span>
          <strong data-select="${i}">${esc(g.name)}</strong>
          <span class="muted small">${g.list ? `${g.frames.length} frame${g.frames.length > 1 ? "s" : ""}` : "one frame"}</span>
          <button data-dup="${i}" title="Add a frame after the last, the same size, beside it">+ frame</button>
          <button data-del="${i}" title="Remove this group">×</button></div>
        ${groupMeaning(g)}
        <div class="chips" data-chips="${i}"></div>
      </div>`).join("") + slotsHtml();
    const names = $("f-names");
    if (names) names.innerHTML = groupNames().map((n) => `<option>${esc(n)}</option>`).join("");
    renderChips();
  }

  function renderChips() {
    const keys = M ? keyed() : null;
    document.querySelectorAll("[data-chips]").forEach((el) => {
      const i = +el.dataset.chips, g = groups()[i];
      el.innerHTML = "";
      g.frames.forEach((o, j) => {
        const c = cut(o, keys);
        c.className = "chip" + (i === gi && j === fi ? " on" : "");
        const s = Math.max(2, Math.min(3, Math.floor(48 / Math.max(c.width, c.height))));
        c.style.width = c.width * s + "px"; c.style.height = c.height * s + "px";
        c.dataset.frame = `${i},${j}`;
        el.appendChild(c);
      });
    });
  }

  function showFrame() {
    const el = $("f-frame");
    if (!el) return;
    const o = groups()[gi]?.frames[fi];
    const note = $("f-frame-note");
    if (!o) { el.innerHTML = '<span class="muted small">none</span>'; if (note) note.textContent = ""; return; }
    const g = groups()[gi];
    if (note) note.textContent = o.length === 4 ? "· its own size" : "· the entry's size";
    const [x, y, w, h] = box(o);
    el.innerHTML = `<label>x <input type="number" data-k="0" value="${x}"></label><label>y <input type="number" data-k="1" value="${y}"></label>
      <label>w <input type="number" data-k="2" min="1" value="${w}"></label><label>h <input type="number" data-k="3" min="1" value="${h}"></label>
      <button type="button" id="f-remove-frame" class="small" ${g.frames.length > 1 ? "" : 'disabled title="A group needs a frame: remove the group instead"'}>Remove frame</button>`;
  }

  // the form's controls (delegated: the form is redrawn as the entry changes)
  $("sp-form").addEventListener("click", (ev) => {
    const t = ev.target.closest("button, [data-select], .chip, a[data-tune]");
    if (!t || !M) return;
    if (t.dataset.key !== undefined) { M.transparent.splice(+t.dataset.key, 1); renderForm(); changed(); }
    else if (t.id === "f-remove-frame") removeFrame();
    else if (t.id === "f-pick" || t.id === "f-pick-swap") {
      pick = pick === (t.id === "f-pick" ? "keys" : "swap") ? null : t.id === "f-pick" ? "keys" : "swap";
      canvas.classList.toggle("picking", !!pick);
      renderForm();
      status(pick ? "Click the color on the sheet" + (pick === "swap" ? " to swap" : " to leave out") : "", "");
    }
    else if (t.dataset.tune) { ev.preventDefault(); sessionStorage.setItem("gamesFocus", t.dataset.tune); location.hash = "#moves"; }
    else if (t.dataset.goto) {                      // a setting the replay's log names: to its row
      const row = document.querySelector(`#sp-form [data-row="${CSS.escape(t.dataset.goto)}"]`);
      if (row) {
        row.scrollIntoView({ block: "center", behavior: "smooth" });
        row.classList.remove("flash"); void row.offsetWidth; row.classList.add("flash");
      }
    }
    else if (t.id === "f-rplay") { rPlay = !rPlay; syncPlay(); }
    else if (t.id === "f-impact") {                 // what this entry, as edited, would change
      impactFor = M.name;
      window.studioImpact.start({ enemy: { name: M.name, spec: toSpec() } }, () => $("f-impact-out"));
    }
    else if (t.dataset.reset !== undefined) { delete M.values[t.dataset.reset]; renderForm(); changed(); }
    else if (t.dataset.pane) { pane = t.dataset.pane; localStorage.setItem("spritesPane", pane); renderForm(); }
    else if (t.dataset.pal) addSwap(t.dataset.pal.split(",").map(Number));
    else if (t.dataset.swapDel !== undefined) { M.recolor.splice(+t.dataset.swapDel, 1); renderForm(); changed(); }
    else if (t.id === "f-swap-clear") { if (confirm("Take out every swapped color?")) { M.recolor = []; renderForm(); changed(); } }
    else if (t.dataset.variant) { variant = t.dataset.variant; gi = fi = 0; renderForm(); draw(); scrollToFrame(); }
    else if (t.dataset.select !== undefined) { gi = +t.dataset.select; fi = 0; renderGroups(); draw(); showFrame(); scrollToFrame(); }
    else if (t.dataset.frame) { [gi, fi] = t.dataset.frame.split(",").map(Number); renderGroups(); draw(); showFrame(); scrollToFrame(); }
    else if (t.dataset.dup !== undefined) {
      gi = +t.dataset.dup;
      const g = groups()[gi], last = box(g.frames[g.frames.length - 1]);
      const o = [last[0] + last[2] + 2, last[1], last[2], last[3]];
      addFrame(o[2] === M.size[0] && o[3] === M.size[1] ? o.slice(0, 2) : o);
      scrollToFrame();
    } else if (t.dataset.del !== undefined) {
      const g = groups()[+t.dataset.del];
      if (!confirm(`Remove ${g.name} (${g.frames.length} frame${g.frames.length > 1 ? "s" : ""})?`)) return;
      groups().splice(+t.dataset.del, 1);
      if (variant !== "frames" && !groups().length) { delete M.sets[variant]; variant = "frames"; }
      gi = Math.max(0, Math.min(gi, groups().length - 1)); fi = 0;
      groupsChanged();
    } else if (t.id === "f-add-group") {
      if (addGroup($("f-group-name").value.trim())) groupsChanged();
    } else if (t.dataset.slot !== undefined) {
      if (addGroup(t.dataset.slot)) groupsChanged();
    } else if (t.id === "f-save") save(false);
    else if (t.id === "f-revert") revert();
    else if (t.id === "f-try") save(true);
    else if (t.id === "f-discard") {
      if (dirty && !confirm("Drop your changes?")) return;
      setDirty(false);
      if (original.isNew) { M = null; original = null; $("sp-title").textContent = "Pick a character, enemy or effect"; renderForm(); draw(); renderList(); }
      else open(original);
    }
  });

  $("sp-form").addEventListener("change", async (ev) => {
    if (ev.target.id === "f-to") { localStorage.setItem("spritesSaveTo", ev.target.value); return; }
    const t = ev.target;
    if (!M) return;
    if (t.id === "f-name") M.name = t.value.trim();
    else if (t.id === "f-effect") {
      // a new effect's kind: its name, and its frames' group named to match
      M.effect = t.value;
      M.name = prefixOf(gameOf(M.sheet)) + M.effect;
      const g = M.sets.frames;
      if (g.length === 1) { g[0].name = M.effect; g[0].list = M.effect !== "bubble" || g[0].frames.length > 1; }
      renderForm();
    }
    else if (t.id === "f-sheet") {
      M.sheet = t.value;
      if (M.isNew && M.kind === "effect") { M.game = gameOf(M.sheet); M.name = prefixOf(M.game) + M.effect; }
      await useSheet(); renderChips();
    }
    else if (t.id === "f-w" || t.id === "f-h") {
      // a new size is for frames from now on: the ones there keep their boxes (a frame
      // given as just its corner, [x, y], takes the entry's size, so it's pinned at the
      // old one first, [x, y, w, h]; one the new size goes back to just its corner)
      const old = M.size, size = [Math.max(1, +$("f-w").value), Math.max(1, +$("f-h").value)];
      for (const set of Object.values(M.sets))
        for (const g of set)
          g.frames = g.frames.map((o) => {
            const b = o.length === 4 ? o : [o[0], o[1], old[0], old[1]];
            return b[2] === size[0] && b[3] === size[1] ? b.slice(0, 2) : b;
          });
      M.size = size;
      draw();
    }
    else if (t.id === "f-faces") M.facesLeft = t.checked;
    else if (t.id === "f-family") M.family = t.value.trim().toLowerCase();
    else if (t.id === "f-behavior") {
      M.behavior = t.value;
      const asked = await refreshSettings();
      renderForm();
      if (!asked) status("Couldn't get its settings: restart the studio (its server is older than this page)", "err");
    }
    else if (t.dataset.set !== undefined) {
      const s = M.settings.find((x) => x.key === t.dataset.set);
      try {
        let v;
        if (s.unit === "flag") v = t.value === "" ? undefined : t.value === "true";
        else if (s.unit === "choice" || s.unit === "enemy") v = t.value === "" ? undefined : t.value;
        else if (s.unit === "groups") {
          const on = new Set(s.key in M.values ? M.values[s.key] : s.default || []);
          if (t.checked) on.add(t.dataset.group); else on.delete(t.dataset.group);
          v = on.size ? (M.sets.frames || []).map((g) => g.name).filter((n) => on.has(n)) : undefined;
        } else v = parseSetting(t.value, s);
        if (v === undefined) delete M.values[s.key]; else M.values[s.key] = v;
        status("", "");
      } catch (e) { status(e.message, "err"); return; }
      if (WORDS.includes(s.unit)) await refreshSettings();      // (stomped, explodes: another class)
      renderForm();
    } else if (t.dataset.why !== undefined) { M.why[t.dataset.why] = t.value.trim(); renderForm(); }
    else if (t.id === "f-comment") M.comment = t.value.trim();
    else if (t.id === "f-mirror") return;
    else if (t.id === "f-rscene") { replayAt = t.value.split(",").map(Number); replaySeed = null; wantReplay(true); return; }
    else if (t.dataset.slide !== undefined) renderForm();       // (let go: the row says what it differs by)
    else if (t.dataset.swapTo !== undefined) { M.recolor[+t.dataset.swapTo][1] = fromHex(t.value); renderForm(); }
    else if (t.id === "f-copy-colors" && t.value) {
      const e = S.entries.find((x) => x.name === t.value);
      if (M.recolor.length && !confirm(`Use ${e.name}'s ${e.spec.recolor.length} swapped colors in place of these?`)) { renderForm(); return; }
      M.recolor = e.spec.recolor.map(([a, b]) => [a.slice(), b.slice()]);
      renderForm();
    }
    else if (t.id === "f-other") {
      try {
        const v = t.value.trim() ? JSON.parse(t.value) : {};
        if (typeof v !== "object" || Array.isArray(v)) throw new Error("not an object");
        for (const k of S.form_keys) if (k in v) throw new Error(`${k} is set above`);
        if ("recolor" in v) throw new Error("recolor is the Colors tab's");
        for (const s of M.settings) if (s.key in v) throw new Error(`${s.key} is one of its settings above`);
        M.other = v; status("", "");
      } catch (e) { status(`Other settings: ${e.message}`, "err"); return; }
    } else if (t.id === "f-add-variant" && t.value) {
      const v = t.value;                         // a copy of the outdoor frames, to move onto the indoor ones
      M.sets[v] = M.sets.frames.map((g) => ({ name: g.name, list: g.list, frames: g.frames.map((o) => o.slice()) }));
      variant = v; gi = fi = 0;
      renderForm();
    } else if (t.dataset.k !== undefined) {
      const g = groups()[gi], b = box(g.frames[fi]);
      b[+t.dataset.k] = Math.round(+t.value);
      g.frames[fi] = b[2] === M.size[0] && b[3] === M.size[1] ? b.slice(0, 2) : b;
      showFrame(); scrollToFrame();
    } else return;
    changed();
  });

  // a swapped color's new one, live as it's picked (the preview follows); a setting's
  // slider, live as it's dragged (the replay runs again)
  $("sp-form").addEventListener("input", (ev) => {
    const t = ev.target;
    if (t.dataset.slide !== undefined) {
      const s = M.settings.find((x) => x.key === t.dataset.slide);
      const cur = s.key in M.values ? M.values[s.key] : s.default;
      let v = +t.value;
      if (Array.isArray(cur)) {
        v = cur.slice(); v[+t.dataset.i] = +t.value;
        if (v[0] > v[1]) v = [v[1], v[0]];
      }
      M.values[s.key] = v;
      const row = t.closest("[data-row]");
      if (row) { row.classList.add("has"); const box = row.querySelector("[data-set]"); if (box) box.value = fmt(v); }
      changed(); wantReplay();
      return;
    }
    if (t.dataset.swapTo === undefined) return;
    M.recolor[+t.dataset.swapTo][1] = fromHex(t.value);
    const code = t.parentElement.querySelector("code");
    if (code) code.textContent = `${hex(M.recolor[+t.dataset.swapTo][0])} → ${t.value}`;
    changed();
  });

  function status(text, kind) {
    const el = $("f-status");
    if (el) { el.textContent = text; el.className = "status " + (kind || ""); }
  }

  // --- saving -----------------------------------------------------------------------

  async function save(andTry) {
    const spec = toSpec();
    const r = await fetch("api/sprites/save", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind: M.kind, name: M.name, spec, new: M.isNew, effect: M.effect, shared: M.shared, game: M.game,
                             to: saveTo() }),
    });
    const res = await r.json();
    if (!res.ok) { status(res.error, "err"); return; }
    const was = { kind: M.kind, name: M.name };
    S = await (await fetch("api/sprites")).json();
    original = S.entries.find((e) => e.kind === was.kind && e.name === was.name);
    M.isNew = false;
    setDirty(false);
    renderList(); renderForm();
    status(`Saved ${was.name} ${saveTo() === "mine" ? "in your sprites.json" : "in the repo's entry"}`, "ok");
    if (andTry) tryInLive(was);
  }

  async function revert() {
    const key = original.key, was = { kind: M.kind, name: M.name };
    if (!confirm(original.in_repo ? `Put ${M.name} back as the repo has it (and drop your changes to it)?`
      : `Remove ${M.name}? It's only in your sprites.json.`)) return;
    const res = await (await fetch("api/sprites/revert", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key }),
    })).json();
    if (!res.ok) { status(res.error, "err"); return; }
    S = await (await fetch("api/sprites")).json();
    original = S.entries.find((e) => e.kind === was.kind && e.name === was.name);
    setDirty(false);
    if (original) { M = toModel(original); await useSheet(); } else { M = null; }
    renderList(); renderForm(); draw();
    status(original ? `${was.name} is the repo's again` : `Removed ${was.name}`, "ok");
  }

  async function tryInLive({ kind, name }) {
    await window.studio.control({ action: "reload" });
    window.studio.go("live");
    if (kind === "effect") return;                             // (it shows where it happens: under water, in a waterfall)
    await window.studio.control({ action: "send", name });     // (a character walks, an enemy comes in)
  }

  // --- the preview ------------------------------------------------------------------

  // An enemy steps every `anim` game frames (8 if not given) of 60 a second; a
  // character's walk every walk_frame_time s (0.1 if not given). Groups the board plays
  // back and forth, and how many game frames each of their steps takes.
  const SWINGS = { parachute: 4 };
  function previewFps(group) {
    if (M.kind === "effect") {                     // the board's rate for it (games.py: SPLASH_FRAME, SPRAY_FRAME)
      const r = (S.effect_rates[M.game] || S.effect_rates.SMB1 || {})[M.effect];
      return r ? 1 / r : 1;
    }
    if (M.kind !== "character" && SWINGS[group]) return 60 / SWINGS[group];
    if (M.kind === "character") return 1 / (M.other.walk_frame_time || 0.1);
    const anim = M.settings.find((s) => s.key === "anim");
    return 60 / (("anim" in M.values ? M.values.anim : anim?.default) || 8);
  }

  let cutCache = { key: "", frames: [] };
  function previewTick() {
    setTimeout(previewTick, 1000 / 30);
    const c = $("f-preview");
    if (!active || !M || !c || !sheet) return;
    const g = groups()[gi];
    if (!g) return;
    // (a splash in steps: the steps in order, each step's first choice)
    const seq = M.kind === "effect" && groups().every((x) => /^step\d+$/.test(x.name))
      ? groups().slice().sort((a, b) => a.name.slice(4) - b.name.slice(4)).map((x) => x.frames[0]) : g.frames;
    const key = JSON.stringify([seq, M.transparent, M.size, M.sheet, M.recolor]);
    if (key !== cutCache.key) cutCache = { key, frames: seq.map((o) => cut(o)) };
    const frames = cutCache.frames;
    const n = Math.floor(performance.now() / 1000 * previewFps(g.name));
    let k = n % frames.length;
    if (M.kind !== "character" && SWINGS[g.name] && Math.floor(n / frames.length) % 2) k = frames.length - 1 - k;   // 0..7, 7..0
    const f = frames[k];
    const s = 4, w = Math.max(...frames.map((x) => x.width)), h = Math.max(...frames.map((x) => x.height));
    if (c.width !== (w + 8) * s || c.height !== (h + 8) * s) { c.width = (w + 8) * s; c.height = (h + 8) * s; }
    const cx = c.getContext("2d");
    cx.fillStyle = "rgb(92, 148, 252)";                          // (a sky blue to see it against)
    cx.fillRect(0, 0, c.width, c.height);
    cx.imageSmoothingEnabled = false;
    const flip = M.facesLeft !== $("f-mirror").checked;      // shown facing right, as the game turns it
    cx.save();
    const x = (4 + (w - f.width) / 2) * s, y = (4 + h - f.height) * s;     // standing on the same line
    if (flip) { cx.translate(x + f.width * s, y); cx.scale(-1, 1); } else cx.translate(x, y);
    cx.drawImage(f, 0, 0, f.width * s, f.height * s);
    cx.restore();
  }

  // --- the tab ----------------------------------------------------------------------

  function onTab() {
    active = location.hash === "#sprites";
    if (active && !S) load();
    else if (active && GAME !== "other" && GAME !== window.studioShared.game(GAME)) {   // picked on another page
      GAME = window.studioShared.game(GAME);
      renderList();
    }
  }
  window.addEventListener("hashchange", onTab);
  window.addEventListener("beforeunload", (ev) => { if (dirty) { ev.preventDefault(); ev.returnValue = ""; } });
  // another tab opens one here (the Moves page's "read by")
  window.studioSprites = {
    async open(name, at, seed) {                    // (at: [level, piece], the scene to replay it in; seed: the run)
      location.hash = "#sprites";
      if (!S) await load();
      const e = S.entries.find((x) => x.name === name);
      if (!e) return;
      if (GAMES.includes(e.game)) GAME = e.game;
      if (!M || M.name !== name) { renderGames(); await open(e); renderList(); }   // (open already: keep its edits)
      if (at && M && M.kind === "enemy") {
        replayAt = at;
        replaySeed = seed ?? null;
        if (pane !== "behavior") { pane = "behavior"; localStorage.setItem("spritesPane", pane); renderForm(); }
        wantReplay(true);
      }
    },
  };

  onTab();
  previewTick();
  replayTick();
})();
