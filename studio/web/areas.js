// The Sheets tab's areas: the places on a stage map.
//
// One map image often holds a whole level with several kinds of place (a bonus room, a
// flooded stretch). Drawing a rectangle over each says which level it is, its part, its
// group (water, cave, castle...) and facts about it (water, ice, night, indoor; for SMW
// its background, sky and nudge). A scene takes them from the area holding the dot of
// its 64x32 window (the smallest, where they overlap). Saved to games.json (yours) or
// games.example.json (the repo's): spriteboard/mario/levels.py has the shape. An SMW map's
// own background, sky and nudge ("This map") belong to the image: its entry under "sheets" in
// the same file, saved where the areas are. The level catalog (each game's levels, by world)
// is edited in the Games tab.
//
// The same map's marks are here too ("Doors, pipes and nets"), drawn over the image by marks.js: the map's
// own (spriteboard/sprites/marks.json), to look at, and any added to it, if Settings allows adding. The
// added belong to the map in mario.json (so the map needs scenes picked first, in any size set)
// and are saved by their own request (api/sheets/marks/save), with the same Save button. One under the
// pointer takes the mouse before an area does (its body moves it, its edges resize it; Shift-drag goes past
// it to the areas).
//
// sheets.js hands over the stage that's picked (open), puts #ar-root in the form and the
// sheet's canvas in draw(); this draws the areas over it, takes the mouse and keys, and
// fills #ar-root and #ar-actions. An SMW map is see-through where its background shows:
// drawBackground() paints that behind it (the map's, and each area's own over it) first.
(() => {
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const sheetUrl = (id) => "sheets/" + id.split("/").map(encodeURIComponent).join("/");
  const TOGGLES = [["underwater", "Under water"], ["slippery", "Ice"], ["night", "Night"], ["indoor", "Indoor"]];
  const canvas = $("sh-canvas");

  let A = null;                  // {id, S: /api/sheets/areas, areas, sel, dirty, live, marks (the map's added, or null: no scenes), mark: {kind, i} selected}
  let stage = null;              // the stage's image, as last drawn
  let drag = null;
  let status = { text: "", kind: "" };
  let build = false;             // the built scenes are out of date
  const images = {};

  const zoom = () => +$("sh-zoom").value;
  const saveTo = () => localStorage.getItem("levelsSaveTo") || "mine";
  const cat = () => A.S.catalog;
  const saved = () => A.S.levels[0] || null;                 // the mario.json entry of this image, as saved (its scenes)
  const entry = () => A.S.map ? { ...(saved() || {}), ...A.map } : saved();   // (a map's own facts: this map's, with its edits)
  const levelOf = (id) => cat().levels.find((l) => l.id === id);
  const mapOf = () => {                                      // (this map's, as saved; no nudge: none, or 0, 0)
    const m = {}, v = A.S.map || {};
    for (const k of ["background", "sky", "bg_shift", "bg_repeat"]) if (v[k] && !(k === "bg_shift" && !v[k][0] && !v[k][1])) m[k] = JSON.parse(JSON.stringify(v[k]));
    return m;
  };
  const mapChanged = () => !!A && !!A.map && JSON.stringify(A.map) !== JSON.stringify(mapOf());
  const nameChanged = () => !!A && A.name.trim() !== (A.S.name || "");     // (the image's name within its level)
  const marksChanged = () => !!A && !!A.marks && JSON.stringify(A.marks) !== JSON.stringify(A.S.marks);
  const anyDirty = () => !!A && (A.dirty || mapChanged() || nameChanged() || marksChanged());

  // --- what an area is, and what lies in it -----------------------------------------------

  function groupOf(a) {
    const l = levelOf(a.level), e = entry();
    return a.group || (l && l.group) || (e && (e.group || (levelOf(e.level) || {}).group)) || "";
  }

  const hue = (g) => g ? (Math.max(0, Object.keys(cat().groups).indexOf(g)) * 137.5 + 20) % 360 : 0;
  const color = (g, a) => g ? `hsla(${hue(g)},70%,55%,${a})` : `rgba(160,160,160,${a})`;

  function label(a) {
    const g = groupOf(a), l = levelOf(a.level);
    return [g && (cat().groups[g] || { name: g }).name, l && l.name, a.part].filter(Boolean).join(" · ") || "(area)";
  }

  const scenes = () => A.S.levels.flatMap((l) => l.scenes.map((s) => ({ ...s, level: l.name })));
  const inside = (a, px, py) => px >= a.rect[0] && py >= a.rect[1] && px < a.rect[0] + a.rect[2] && py < a.rect[1] + a.rect[3];

  // the area a point is in: the smallest
  function areaAt(px, py) {
    let best = -1;
    A.areas.forEach((a, i) => {
      if (inside(a, px, py) && (best < 0 || a.rect[2] * a.rect[3] < A.areas[best].rect[2] * A.areas[best].rect[3])) best = i;
    });
    return best;
  }

  const SCENE_W = (window.PANEL && window.PANEL.w) || 64, SCENE_H = (window.PANEL && window.PANEL.h) || 32;
  const AT_X = 32, AT_Y = SCENE_H - 16;      // the point of a scene that says its area, at its foot: as the board has it (LevelCatalog.area_at)
  const sceneArea = (s) => areaAt(s.x + AT_X, s.top + AT_Y);

  // --- the map's marks (marks.js): {kind, i, known: the map's own, read only} points to one -----------------
  const { EXITS, KINDS, COLOR, NET_DOOR, isPipe, isTrack, isLoop, outline } = mapMarks, markName = mapMarks.name;
  const MIN_W = 8, GRID = 8, GRAB = 6;      // a net's least size, the snap, and the grab margin (screen px)
  const marksShown = () => !!A && (!$("mk-show") || $("mk-show").checked);
  const markOf = (k) => (k.known ? A.S.known : A.marks)[k.kind][k.i];
  const marksList = () => KINDS.flatMap((kind) => [
    ...A.S.known[kind].map((_, i) => ({ kind, i, known: true })),
    ...(A.marks ? A.marks[kind] : []).map((_, i) => ({ kind, i, known: false }))]);
  const sameMark = (a, b) => !!a && !!b && a.kind === b.kind && a.i === b.i && a.known === b.known;
  const resizable = (kind) => kind === "nets" || kind === "lines";      // (a door, pipe or net door is one size)
  // [left, right] of a mark, and the writing of them back; and where it keeps its y
  const spanOf = (kind, m) => { const [x, , w] = mapMarks.rect(kind, m); return [x, x + w]; };
  function setSpan(kind, m, l, r) {
    if (kind === "exits") m[1] = l; else { m[0] = l; if (resizable(kind)) m[1] = r; }
  }
  const yAt = (kind) => kind === "net_doors" ? 1 : 2;
  const allNets = () => [...A.S.known.nets, ...(A.marks ? A.marks.nets : [])];
  const usedBy = (k) => scenes().filter((s) => mapMarks.usedIn(k.kind, markOf(k), s, allNets()));
  const markRect = (k) => mapMarks.rect(k.kind, markOf(k));

  function drawMarks(cx, z) {
    if (marksShown()) mapMarks.draw(cx, z, marksList().map((k) => ({ ...k, m: markOf(k), on: sameMark(k, A.mark), point: A.point })));
    if (tracing && trackOn() && mouse) {                                  // the piece from its last point to the pointer
      const t = markOf(A.mark), a = t[t.length - 1], b = tracing.at || mouse;
      cx.save(); cx.strokeStyle = COLOR.lines; cx.lineWidth = 2; cx.setLineDash([5, 4]);
      cx.beginPath(); cx.moveTo(a[0] * z, a[1] * z); cx.lineTo(b[0] * z, b[1] * z); cx.stroke(); cx.restore();
    }
  }

  // --- tracks: a line of any shape, by its points ---
  let tracing = null;      // drawing on from the selected track's last point: {at: where the next would go}
  const trackOn = () => !!A && !!A.mark && !A.mark.known && isTrack(A.mark.kind, markOf(A.mark)) ? markOf(A.mark) : null;
  const inMap = ([x, y]) => { const [W, H] = imgSize(); return [Math.max(0, Math.min(x, W)), Math.max(0, Math.min(y, H))]; };

  function stopTracing() {
    if (!tracing) return;
    tracing = null;
    const t = trackOn();
    if (t && t.length < 2) removeMark(A.mark);               // (one click isn't a track)
    renderMarks(); redraw();
  }

  function tracePoint(p) {
    const t = trackOn(), last = t[t.length - 1];
    if (p[0] === last[0] && p[1] === last[1]) return;
    t.push(p); A.point = t.length - 1;
    marksEdited();
  }

  // put a track's point i at (x, y) (a loop's first and last are one)
  function setPoint(t, i, x, y, was = t) {
    const ends = isLoop(was) && (i === 0 || i === was.length - 1) ? [0, was.length - 1] : [i];
    for (const e of ends) t[e] = [x, y, ...was[e].slice(2)];
  }
  // round a corner or not: any but its ends, and where a loop starts
  const cornerAt = (t, i) => i > 0 && i < t.length - 1 ? i : isLoop(t) ? 0 : -1;
  function curve(t, i, on) { t[i] = on ? [t[i][0], t[i][1], 1] : t[i].slice(0, 2); }

  // the nearest place on a track's line to (px, py): {i: the point it comes after, far: map px off it}
  function nearOnTrack(t, px, py) {
    let best = { i: 0, far: Infinity };
    const curve = outline(t);
    const off = (a, b) => {
      const dx = b[0] - a[0], dy = b[1] - a[1], u = Math.max(0, Math.min(1, ((px - a[0]) * dx + (py - a[1]) * dy) / (dx * dx + dy * dy || 1)));
      return Math.hypot(a[0] + dx * u - px, a[1] + dy * u - py);
    };
    for (let i = 1; i < curve.length; i++) best.far = Math.min(best.far, off(curve[i - 1], curve[i]));
    let near = Infinity;
    for (let i = 1; i < t.length; i++) { const d = off(t[i - 1], t[i]); if (d < near) { near = d; best.i = i - 1; } }
    return best;
  }

  function removePoint(i) {
    const t = trackOn();
    if (!t || t.length <= 2) return removeMark(A.mark);
    if (isLoop(t) && (i === 0 || i === t.length - 1)) {      // (its start is its last point too: close it on the next one)
      if (t.length <= 3) return removeMark(A.mark);
      t.pop(); t.shift(); t.push(t[0].slice(0, 2));
    } else t.splice(i, 1);
    A.point = null;
    marksEdited();
  }

  // the mark under the pointer, and which part: "l" or "r" (the edges, grabbed from GRAB screen px outside and
  // up to a third of its width inside), "b" or "t" (a net's bottom and top edges) or "body" (all a door or pipe has); the selected one first, then the
  // topmost (the last drawn). A narrow one still has its middle: the edges' inner reach is at most a third.
  function markHit(ev) {
    if (!marksShown()) return null;
    const r = canvas.getBoundingClientRect(), mx = ev.clientX - r.left, my = ev.clientY - r.top, z = zoom();
    const all = marksList().filter((k) => !k.known || !resizable(k.kind)).reverse();      // (the map's nets and lines leave the mouse to the areas)
    if (A.mark) all.sort((p, q) => sameMark(q, A.mark) - sameMark(p, A.mark));
    for (const k of all) {
      if (isTrack(k.kind, markOf(k))) {
        const t = markOf(k), at = t.findIndex((p) => Math.abs(p[0] * z - mx) <= GRAB && Math.abs(p[1] * z - my) <= GRAB);
        if (at >= 0) return { ...k, part: "point", point: at };
        if (nearOnTrack(t, mx / z, my / z).far * z <= GRAB) return { ...k, part: "body" };
        continue;
      }
      let [x, y, w, h] = markRect(k).map((v) => v * z);
      if (k.kind === "lines") { y += h / 2 - GRAB; h = 2 * GRAB; }       // (a line is thin: at least a grab wide)
      const inX = Math.min(GRAB, w / 3), inY = Math.min(GRAB, h / 3);
      if (my < y - GRAB || my > y + h + GRAB || mx < x - GRAB || mx > x + w + GRAB) continue;
      if (!resizable(k.kind)) return { ...k, part: "body" };
      const left = mx <= x + inX, right = mx >= x + w - inX;
      if (my >= y - GRAB && my <= y + h + GRAB && (left || right)) {
        return { ...k, part: left && right ? (mx - x < x + w - mx ? "l" : "r") : left ? "l" : "r" };
      }
      if (k.kind === "nets" && my >= y + h - inY) return { ...k, part: "b" };
      if (k.kind === "nets" && my <= y + inY) return { ...k, part: "t" };
      if (mx >= x && mx <= x + w && my >= y && my <= y + h) return { ...k, part: "body" };
    }
    return null;
  }
  const markCursor = (hit) => !hit ? "" : hit.known ? "pointer" : hit.part === "body" || hit.part === "point" ? "move" : hit.part === "b" || hit.part === "t" ? "ns-resize" : "ew-resize";

  const snap = (v, free) => free ? Math.round(v) : Math.round(v / GRID) * GRID;

  // dragging: d = {mk, part, from: [x, y] (map px), orig: the mark as it was, still: a screen-px dead zone passed}
  function dragMark(d, fx, fy, free) {
    const m = markOf(d.mk), o = d.orig, kind = d.mk.kind, [W, H] = imgSize(), z = zoom();
    if (isTrack(kind, m)) {
      const dx = fx - d.from[0], dy = fy - d.from[1], still = Math.hypot(dx, dy) * z < 3;
      if (d.part === "point") {
        const [x, y] = still ? o[d.point] : inMap([snap(fx, free), snap(fy, free)]);
        setPoint(m, d.point, x, y, o);
        return;
      }
      const [x, y, w, h] = mapMarks.rect(kind, o);
      const mx = still ? 0 : Math.max(-x, Math.min(free ? Math.round(dx) : snap(dx), W - x - w)), my = still ? 0 : Math.max(-y, Math.min(free ? Math.round(dy) : snap(dy), H - y - h));
      o.forEach((p, i) => { m[i] = [p[0] + mx, p[1] + my, ...p.slice(2)]; });
      return;
    }
    const [l0, r0] = spanOf(kind, o), wide = r0 - l0;
    const stage_ = stage ? [stage.width, stage.height] : [W, H];
    if (d.part === "body") {
      const dx = fx - d.from[0], dy = fy - d.from[1];
      // (an axis he hasn't dragged along a few screen px is left where it was: a click doesn't snap it)
      const l = Math.abs(dx * z) < 3 ? l0 : Math.max(0, Math.min(snap(l0 + dx, free), stage_[0] - wide));
      setSpan(kind, m, l, l + wide);
      const yi = yAt(kind);
      m[yi] = Math.abs(dy * z) < 3 ? o[yi] : Math.max(0, Math.min(snap(o[yi] + dy, free), stage_[1]));
    } else if (d.part === "l") setSpan(kind, m, Math.max(0, Math.min(snap(fx, free), r0 - MIN_W)), r0);
    else if (d.part === "r") setSpan(kind, m, l0, Math.min(stage_[0], Math.max(snap(fx, free), l0 + MIN_W)));
    else if (d.part === "t") m[3] = Math.max(MIN_W, o[2] - Math.max(0, snap(fy, free)));
    else { m[2] = Math.max(o[2] - o[3] + MIN_W, Math.min(snap(fy, free), stage_[1])); m[3] = m[2] - (o[2] - o[3]); }   // (its top stays)
  }

  function selectMark(k) {
    const m = k && markOf(k);
    stopTracing();
    if (k && !k.known) {                                     // (that may have dropped a track of one point: this one, or one before it)
      const i = A.marks[k.kind].indexOf(m);
      k = i < 0 ? null : { ...k, i };
    }
    A.mark = k ? { kind: k.kind, i: k.i, known: k.known } : null;
    A.point = null;
    if (k) A.sel = -1;
    render();
  }

  function marksEdited() {
    status = { text: anyDirty() ? "Not saved yet." : "", kind: "" };
    renderMarks(); renderAreaForm(); renderActions(); redraw();
  }

  function removeMark(k) {
    A.marks[k.kind].splice(k.i, 1);
    A.mark = A.point = tracing = null;
    marksEdited();
  }

  function addMark(what) {
    stopTracing();
    A.point = null;
    if (what === "track") {                                  // (its first point is the next click on the map)
      A.mark = null; A.sel = -1;
      tracing = { first: true };
      render(); redraw();
      return;
    }
    const el = $("sh-scroll"), z = zoom();
    const cx = Math.round((el.scrollLeft + el.clientWidth / 2) / z), cy = Math.round((el.scrollTop + el.clientHeight / 2) / z);
    const g = Math.max(0, Math.round(cx / GRID) * GRID), gy = Math.round(cy / GRID) * GRID;
    let kind;
    if (what === "door" || what === "pipe") { kind = "exits"; A.marks.exits.push([what, g, gy]); }
    else if (what === "net") { kind = "nets"; A.marks.nets.push([Math.max(0, g - 32), g + 32, gy + 16, 32]); }
    else if (what === "net-door") { kind = "net_doors"; A.marks.net_doors.push([g, Math.max(0, gy - NET_DOOR / 2)]); }
    else { kind = "lines"; A.marks.lines.push([Math.max(0, g - 64), g + 64, gy]); }
    A.mark = { kind, i: A.marks[kind].length - 1, known: false };
    A.sel = -1;
    marksEdited();
    render();
  }

  // arrows nudge the selected mark (1 px, Shift 8; Alt moves its right edge instead: it resizes)
  function nudgeMark(ev) {
    const k = A.mark, m = markOf(k);
    if (isTrack(k.kind, m)) {
      const by = ev.shiftKey ? 8 : 1, mx = { ArrowLeft: -by, ArrowRight: by }[ev.key] || 0, my = { ArrowUp: -by, ArrowDown: by }[ev.key] || 0;
      const moved = m.map((p) => A.point == null ? [p[0] + mx, p[1] + my, ...p.slice(2)] : p);
      if (A.point != null) setPoint(moved, A.point, m[A.point][0] + mx, m[A.point][1] + my, m);
      if (moved.every((p) => { const [x, y] = inMap(p); return x === p[0] && y === p[1]; })) moved.forEach((p, i) => { m[i] = p; });
      marksEdited();
      return true;
    }
    const [l, r] = spanOf(k.kind, m), step = ev.shiftKey ? 8 : 1, [W] = imgSize();
    const dx = { ArrowLeft: -step, ArrowRight: step }[ev.key] || 0, dy = { ArrowUp: -step, ArrowDown: step }[ev.key] || 0;
    if (!dx && !dy) return false;
    if (dx && ev.altKey && resizable(k.kind)) setSpan(k.kind, m, l, Math.max(l + MIN_W, Math.min(W, r + dx)));
    else if (dx) { const nl = Math.max(0, Math.min(l + dx, W - (r - l))); setSpan(k.kind, m, nl, nl + r - l); }
    if (dy) m[yAt(k.kind)] = Math.max(0, m[yAt(k.kind)] + dy);
    marksEdited();
    return true;
  }

  // --- opening, drawing -------------------------------------------------------------------

  async function open(id) {
    A = null;
    const S = await (await fetch("api/sheets/areas?id=" + encodeURIComponent(id))).json();
    if (S.error) return;
    mouse = tracing = null;
    A = { id, S, areas: JSON.parse(JSON.stringify(S.areas)), sel: -1, dirty: false, live: true, map: null, name: S.name || "",
          marks: S.marks ? JSON.parse(JSON.stringify(S.marks)) : null, mark: null };
    A.map = mapOf();
    picking = null;
    status = { text: "", kind: "" };
    build = false;
  }

  const close = () => { A = null; tracing = null; };
  const on = () => !!A && A.live;

  // --- the background behind a see-through SMW map -----------------------------------------------

  const mod = (v, m) => ((v % m) + m) % m;
  const panels = new Map();                 // "id|sky" -> a background's first frame, its sky filled in (a promise)
  const tvPanels = new Map();               // "tv|id|sky" -> the panel (canvas), once loaded
  const tiles = new Map();                  // "id|sky|shift|WxH" -> the panel repeated over a whole image (canvas, or null while it's made)
  const KEEP = 8;                           // (a long map is a few MB at 1x: only the latest few are kept)

  // what drifts in front of the map, if anything (smw.front_layer), over a w x h picture of it from (x0, y0): still
  let frontShown = true;                                     // (the This map panel's box)
  const frontOf = () => (on() && A.S.smw && A.S.smw.front) || null;
  function putFront(cx, z, x0, y0, w, h, p) {
    cx.save();
    cx.imageSmoothingEnabled = false;
    cx.beginPath(); cx.rect(0, 0, w * z, h * z); cx.clip();
    if (frontOf().adds) cx.globalCompositeOperation = "lighter";
    for (let oy = -mod(y0, p.height); oy < h; oy += p.height) for (let ox = -mod(x0, p.width); ox < w; ox += p.width) cx.drawImage(p, ox * z, oy * z, p.width * z, p.height * z);
    cx.restore();
  }
  function drawFront(cx, z, img) {
    const f = frontOf();
    if (!f || !frontShown) return;
    const key = "front|" + f.id, p = tvPanels.get(key);
    if (p) return putFront(cx, z, 0, 0, img.width, img.height, p);
    panelFor(f.id, null).then((q) => { if (q) { tvPanels.set(key, q); if (A) redraw(); } });
  }

  const panelFor = (id, sky) => {
    const k = id + "|" + sky;
    if (!panels.has(k)) panels.set(k, bgPanel(id, sky).then((p) => { if (!p) panels.delete(k); return p; }));
    return panels.get(k);
  };

  // a tall place (a map, or an area with a background of its own) doesn't repeat its background down: the
  // span [y0, height] where it's taller than the background, no wider, and not "bg_repeat"; else null
  const bgSize = (id) => ((A.S.smw.backgrounds[id] || {}).frames || [[0, 0, 512, 432]])[0].slice(2);
  const tallSpan = (id, w, y0, h, repeat) => { const [bw, bh] = bgSize(id); return h > bh && w <= bw && !repeat ? [y0, h] : null; };
  const mapSize = () => A.S.size || [stage.width, stage.height];
  const mapSpan = () => { const m = A.map, [W, H] = mapSize(); return tallSpan(m.background || "S00", W, 0, H, m.bg_repeat); };
  const areaSpan = (a) => a.background ? tallSpan(a.background, a.rect[2], a.rect[1], a.rect[3], a.bg_repeat) : mapSpan();
  // the TV screen (the game camera) a tall place's background moves with, 256 x 224: its top for a camera centered at
  // map row cy (kept inside the span), the panel row that top shows, and the panel row a scene at `top` starts on (as smw.window())
  const TV = [256, 224];
  const camTop = ([y0, sh], cy) => Math.max(y0, Math.min(y0 + sh - TV[1], Math.round(cy - TV[1] / 2)));
  const camRow = ([y0, sh], cam, bh, row) => row ?? Math.max(0, Math.min(bh - TV[1], Math.floor((2 * (cam - y0) * (bh - TV[1]) + (sh - TV[1])) / (2 * (sh - TV[1])))));
  const bgRow = (id) => (A.S.smw.backgrounds[id] || {}).row;   // (one that stays put on the screen)
  const spanRow = (span, top, bh, row) => { const cam = camTop(span, top + 16); return camRow(span, cam, bh, row) + top - cam; };

  // the background as it lies on a W x H map (as smw.window(): pixel for pixel, repeating, from bg_y down, plus the
  // nudge); in a tall span only the sky (the background is drawn in a TV window: drawTV); null (and a redraw when
  // it's ready) the first time
  function tiled(id, sky, shift, W, H, span) {
    const bgY = A.S.smw.bg_y || 0, k = [id, sky, shift, W, H, bgY, span ? "sky" : "repeat"].join("|");
    if (tiles.has(k)) { const c = tiles.get(k); tiles.delete(k); tiles.set(k, c); return c; }   // (most recent last)
    tiles.set(k, null);
    const sheet = A.id;
    panelFor(id, sky).then((panel) => {
      if (!panel) { tiles.delete(k); return; }
      const c = document.createElement("canvas");
      c.width = W; c.height = H;
      const cx = c.getContext("2d"), w = panel.width, h = panel.height;
      cx.fillStyle = `rgb(${sky})`; cx.fillRect(0, 0, W, H);
      const bx = mod(shift[0] || 0, w), by = mod((shift[1] || 0) - bgY, h);
      if (!span) for (let oy = -by; oy < H; oy += h) for (let ox = -bx; ox < W; ox += w) cx.drawImage(panel, ox, oy);
      tiles.set(k, c);
      while (tiles.size > KEEP) tiles.delete(tiles.keys().next().value);
      if (A && A.id === sheet) redraw();
    });
    return null;
  }

  // the sky and the background under the map: the map's own everywhere, then each area's over its rectangle
  // (the smallest last, as a scene takes the smallest holding its dot); an area that says nothing of
  // its own is drawn too where it lies over one that does, as a scene there takes the map's
  function drawBackground(cx, z, img) {
    if (!on() || !A.S.smw) return;
    const W = img.width, H = img.height, m = A.map;
    cx.save();
    cx.imageSmoothingEnabled = false;
    const whole = tiled(m.background || "S00", m.sky || A.S.smw.skies[2], m.bg_shift || [0, 0], W, H, mapSpan());
    if (whole) cx.drawImage(whole, 0, 0, W * z, H * z);
    const order = A.areas.map((a, i) => i).sort((p, q) => A.areas[q].rect[2] * A.areas[q].rect[3] - A.areas[p].rect[2] * A.areas[p].rect[3]);
    const lit = [];                                          // the rectangles drawn their own
    for (const i of order) {
      const a = A.areas[i], [x, y, w, h] = a.rect;
      const own = !!(a.background || a.sky || a.bg_shift);
      if (!own && !lit.some(([lx, ly, lw, lh]) => x < lx + lw && lx < x + w && y < ly + lh && ly < y + h)) continue;
      const t = tiled(a.background || m.background || "S00", a.sky || m.sky || A.S.smw.skies[2], a.bg_shift || m.bg_shift || [0, 0], W, H, areaSpan(a));
      if (own) lit.push(a.rect);
      if (t) cx.drawImage(t, x, y, w, h, x * z, y * z, w * z, h * z);
    }
    cx.restore();
    drawTV(cx, z, img);
  }

  // in a tall place the background moves with the camera: it's shown only inside a TV-sized window, centered on the
  // first scene of the selected area, else on the mouse (else the first scene); a = the area it's in, or null (the map)
  let picking = null;                                        // "map" or "area": the next click on the map is its sky
  let mouse = null;                                          // the pointer on the map, [x, y], or null
  function tvAt(px, py) {
    const m = A.map, inArea = A.areas.filter((a) => px >= a.rect[0] && px < a.rect[0] + a.rect[2] && py >= a.rect[1] && py < a.rect[1] + a.rect[3])
      .sort((p, q) => p.rect[2] * p.rect[3] - q.rect[2] * q.rect[3]);
    const a = inArea.find((r) => r.background);
    const span = a ? areaSpan(a) : mapSpan();
    return span && { span, id: (a && a.background) || m.background || "S00", sky: (a && a.sky) || m.sky || A.S.smw.skies[2],
                     shift: (a && a.bg_shift) || m.bg_shift || [0, 0] };
  }
  function drawTV(cx, z, img) {
    A.tv = null;
    const sc = A.sel >= 0 && scenes().find((s) => areaAt(s.x + AT_X, s.top + AT_Y) === A.sel);
    const at = sc ? [sc.x + AT_X, sc.top + AT_Y] : mouse || (scenes()[0] ? [scenes()[0].x + AT_X, scenes()[0].top + AT_Y] : null);
    if (!at) return;
    const info = tvAt(at[0], at[1]);
    if (!info) return;
    const panel = panelFor(info.id, info.sky);
    const key = "tv|" + info.id + "|" + info.sky;
    if (!tvPanels.has(key)) { panel.then((p) => { if (p) { tvPanels.set(key, p); if (A) redraw(); } }); return; }
    const p = tvPanels.get(key), [W, H] = [img.width, img.height], [y0, sh] = info.span;
    const left = Math.max(0, Math.min(W - TV[0], Math.round(at[0] - TV[0] / 2))), top = camTop(info.span, at[1]);
    const bx = mod(left + (info.shift[0] || 0), p.width), row = mod(camRow(info.span, top, p.height, bgRow(info.id)) + (info.shift[1] || 0), p.height);
    cx.save();
    cx.imageSmoothingEnabled = false;
    cx.beginPath(); cx.rect(left * z, top * z, TV[0] * z, TV[1] * z); cx.clip();
    cx.fillStyle = `rgb(${info.sky})`; cx.fillRect(left * z, top * z, TV[0] * z, TV[1] * z);
    for (let oy = top - row; oy < top + TV[1]; oy += p.height) for (let ox = left - bx; ox < left + TV[0]; ox += p.width) cx.drawImage(p, ox * z, oy * z, p.width * z, p.height * z);
    cx.restore();
    A.tv = [left, top, TV[0], TV[1]];
  }

  function draw(cx, z, img) {
    const fresh = img !== stage;
    stage = img;
    if (!on()) return;
    if (fresh && A.S.smw) { previewMap(); preview(); }   // (the previews waited for this map's image)
    cx.save();
    cx.lineWidth = 1;
    if (A.tv && A.S.smw && on()) {                           // (the TV window of a tall place)
      cx.strokeStyle = "#fff"; cx.setLineDash([4, 3]);
      cx.strokeRect(A.tv[0] * z + 0.5, A.tv[1] * z + 0.5, A.tv[2] * z - 1, A.tv[3] * z - 1);
      cx.setLineDash([]);
    }
    const order = A.areas.map((a, i) => i).sort((p, q) => A.areas[q].rect[2] * A.areas[q].rect[3] - A.areas[p].rect[2] * A.areas[p].rect[3]);
    for (const i of order) {
      const a = A.areas[i], [x, y, w, h] = a.rect.map((v) => v * z), g = groupOf(a);
      cx.fillStyle = color(g, i === A.sel ? 0.34 : 0.22);
      cx.fillRect(x, y, w, h);
      cx.strokeStyle = color(g, 1);
      cx.lineWidth = i === A.sel ? 2 : 1;
      cx.strokeRect(x + 0.5, y + 0.5, w - 1, h - 1);
      cx.save();
      cx.beginPath(); cx.rect(x, y, w, h); cx.clip();
      cx.font = "12px system-ui, sans-serif";
      const t = label(a);
      cx.fillStyle = "#000b"; cx.fillRect(x + 2, y + 2, cx.measureText(t).width + 6, 16);
      cx.fillStyle = "#fff"; cx.fillText(t, x + 5, y + 14);
      cx.restore();
    }
    // the scenes: this panel's outlines, a dot at the point that says which area it's in
    const mine = A.sel >= 0 ? scenes().filter((s) => sceneArea(s) === A.sel) : [];
    for (const s of scenes()) {
      const lit = mine.includes(s);
      cx.lineWidth = 1;
      cx.strokeStyle = lit ? "#ffe066" : "#ffffffcc";
      cx.strokeRect(s.x * z + 0.5, s.top * z + 0.5, SCENE_W * z - 1, SCENE_H * z - 1);
      cx.fillStyle = lit ? "#ffe066" : "#fff";
      cx.fillRect((s.x + AT_X) * z - 1, (s.top + AT_Y) * z - 1, 3, 3);
    }
    if (A.sel >= 0) {                                      // handles on the selected area's corners
      const [x, y, w, h] = A.areas[A.sel].rect.map((v) => v * z);
      cx.fillStyle = "#fff";
      for (const [hx, hy] of [[x, y], [x + w, y], [x, y + h], [x + w, y + h]]) cx.fillRect(hx - 3, hy - 3, 6, 6);
    }
    drawMarks(cx, z);
    if (drag && drag.kind === "draw") {
      const [x0, y0] = drag.from, [x1, y1] = drag.to;
      cx.setLineDash([4, 3]); cx.strokeStyle = "#fff";
      cx.strokeRect(Math.min(x0, x1) * z, Math.min(y0, y1) * z, Math.abs(x1 - x0) * z, Math.abs(y1 - y0) * z);
      cx.setLineDash([]);
    }
    cx.restore();
  }

  function redraw() { window.sheetsRedraw && window.sheetsRedraw(); }

  // --- the mouse: draw, select, move, resize (as the Sprites tab's boxes) --------------------

  const imgSize = () => (A.S.size || [1 << 30, 1 << 30]);

  function at(ev) {
    const r = canvas.getBoundingClientRect(), z = zoom();
    return [(ev.clientX - r.left) / z, (ev.clientY - r.top) / z];
  }

  // the selected area's edges under the pointer (within a few screen px), as {l, r, t, b}
  function edgesAt(ev) {
    const a = A.areas[A.sel];
    if (!a) return null;
    const r = canvas.getBoundingClientRect(), mx = ev.clientX - r.left, my = ev.clientY - r.top, z = zoom();
    const [x, y, w, h] = a.rect.map((v) => v * z), near = 6;
    if (mx < x - near || mx > x + w + near || my < y - near || my > y + h + near) return null;
    const e = { l: Math.abs(mx - x) <= near, r: Math.abs(mx - (x + w)) <= near,
                t: Math.abs(my - y) <= near, b: Math.abs(my - (y + h)) <= near };
    if (e.l && e.r) e.l = false;
    if (e.t && e.b) e.t = false;
    return e.l || e.r || e.t || e.b ? e : null;
  }

  function edgeCursor(e) {
    if (!e) return "";
    if ((e.l && e.t) || (e.r && e.b)) return "nwse-resize";
    if ((e.r && e.t) || (e.l && e.b)) return "nesw-resize";
    return e.l || e.r ? "ew-resize" : "ns-resize";
  }

  const clampRect = ([x, y, w, h]) => {
    const [W, H] = imgSize();
    w = Math.min(w, W); h = Math.min(h, H);
    return [Math.max(0, Math.min(x, W - w)), Math.max(0, Math.min(y, H - h)), w, h];
  };

  canvas.addEventListener("mousedown", (ev) => {
    if (!on() || ev.button !== 0) return;
    const [fx, fy] = at(ev), px = Math.floor(fx), py = Math.floor(fy);
    if (picking) { ev.preventDefault(); return pickSky(px, py); }
    if (tracing) {
      ev.preventDefault();
      if (ev.detail > 1) return stopTracing();               // (a double click: its first click placed the end)
      const p = inMap([snap(fx, ev.altKey), snap(fy, ev.altKey)]);
      if (!tracing.first) {
        const t = trackOn(), [x, y] = t[0], z = zoom();
        if (t.length > 2 && Math.abs(x - fx) * z <= GRAB && Math.abs(y - fy) * z <= GRAB) { tracePoint([x, y]); return stopTracing(); }   // (back at its start: a loop)
        return tracePoint(p);
      }
      A.marks.lines.push([p]);
      A.mark = { kind: "lines", i: A.marks.lines.length - 1, known: false };
      A.point = 0;
      tracing = { at: p };
      return marksEdited();
    }
    const hit = ev.shiftKey ? null : markHit(ev);          // (a mark's body and edges first; Shift goes past them)
    if (hit) {
      const fresh = !sameMark(hit, A.mark);
      if (fresh) selectMark(hit);
      if (!hit.known && isTrack(hit.kind, markOf(hit))) {
        const t = markOf(hit);
        if (ev.detail > 1) {                                 // (a double click: a corner is rounded or not; on the line, a new point)
          if (hit.part === "point") {
            const c = cornerAt(t, hit.point);
            if (c >= 0) curve(t, c, !t[c][2]);
          } else {
            const { i } = nearOnTrack(t, fx, fy);
            t.splice(i + 1, 0, [Math.round(fx), Math.round(fy)]);
            A.point = i + 1;
          }
          ev.preventDefault();
          return marksEdited();
        }
        A.point = hit.part === "point" ? hit.point : null;
        renderMarks(); redraw();
      }
      if (!hit.known) drag = { kind: "mark", mk: { kind: hit.kind, i: hit.i, known: false }, part: hit.part, point: hit.point, from: [fx, fy], orig: JSON.parse(JSON.stringify(markOf(hit))), moved: false };
      ev.preventDefault();
      return;
    }
    if (A.mark) { A.mark = A.point = null; renderMarks(); }
    const edges = edgesAt(ev);
    if (edges) {
      drag = { kind: "resize", edges, start: A.areas[A.sel].rect.slice(), moved: false };
      return;
    }
    // a click picks the selected area if it's under the pointer, else the smallest one there
    const i = A.sel >= 0 && inside(A.areas[A.sel], px, py) ? A.sel : areaAt(px, py);
    if (i >= 0) {
      select(i);
      drag = { kind: "move", from: [fx, fy], start: A.areas[i].rect.slice(), moved: false };
    } else {
      select(-1);
      drag = { kind: "draw", from: [Math.round(fx), Math.round(fy)], to: [Math.round(fx), Math.round(fy)] };
    }
  });

  let tvQueued = false;
  window.addEventListener("mousemove", (ev) => {
    if (!on() || location.hash !== "#sheets") return;
    if (!drag) {
      if (tracing && ev.target === canvas) {
        const p = at(ev);
        mouse = p;
        tracing.at = inMap([snap(p[0], ev.altKey), snap(p[1], ev.altKey)]);
        canvas.style.cursor = "crosshair";
        if (!tracing.first) redraw();
        return;
      }
      if (ev.target === canvas) {
        canvas.style.cursor = (ev.shiftKey ? "" : markCursor(markHit(ev))) || edgeCursor(edgesAt(ev)) || "crosshair";
        if (A.S.smw && (mapSpan() || A.areas.some((a) => a.background && areaSpan(a)))) {      // (a tall place: its TV window follows)
          mouse = at(ev);
          if (!tvQueued) { tvQueued = true; requestAnimationFrame(() => { tvQueued = false; if (A) redraw(); }); }
        }
      }
      return;
    }
    const [fx, fy] = at(ev), [W, H] = imgSize();
    if (drag.kind === "mark") {
      dragMark(drag, fx, fy, ev.altKey);
      drag.moved = drag.moved || JSON.stringify(markOf(drag.mk)) !== JSON.stringify(drag.orig);
      canvas.style.cursor = markCursor(drag);
      redraw();
      fillMarkValues();
      return;
    }
    if (drag.kind === "resize") {
      const [x, y, w, h] = drag.start, e = drag.edges;
      const gx = Math.max(0, Math.min(Math.round(fx), W)), gy = Math.max(0, Math.min(Math.round(fy), H));
      let x0 = x, y0 = y, x1 = x + w, y1 = y + h;
      if (e.l) x0 = Math.min(gx, x1 - 1);
      if (e.r) x1 = Math.max(gx, x0 + 1);
      if (e.t) y0 = Math.min(gy, y1 - 1);
      if (e.b) y1 = Math.max(gy, y0 + 1);
      A.areas[A.sel].rect = [x0, y0, x1 - x0, y1 - y0];
      drag.moved = true;
    } else if (drag.kind === "move") {
      const a = A.areas[A.sel];
      a.rect = clampRect([drag.start[0] + Math.round(fx - drag.from[0]), drag.start[1] + Math.round(fy - drag.from[1]), drag.start[2], drag.start[3]]);
      drag.moved = drag.moved || a.rect.some((v, i) => v !== drag.start[i]);
    } else {
      drag.to = [Math.max(0, Math.min(Math.round(fx), W)), Math.max(0, Math.min(Math.round(fy), H))];
    }
    redraw();
    if (drag.moved) renderAreaForm(true);
  });

  window.addEventListener("mouseup", () => {
    if (!drag) return;
    const d = drag; drag = null;
    if (d.kind === "mark") { if (d.moved) { status = { text: anyDirty() ? "Not saved yet." : "", kind: "" }; renderActions(); } renderMarks(); redraw(); return; }
    if (d.kind === "draw") {
      const [x0, y0] = d.from, [x1, y1] = d.to;
      const w = Math.abs(x1 - x0), h = Math.abs(y1 - y0);
      if (w < 16 || h < 16) { redraw(); return; }           // (a click on the image, not an area)
      const e = entry(), area = { rect: [Math.min(x0, x1), Math.min(y0, y1), w, h] };
      if (e && e.level) area.level = e.level;                  // (this image's own level to start)
      A.areas.push(area);
      A.sel = A.areas.length - 1;
      changed();
    } else if (d.moved) {
      changed();
    }
    render();
    redraw();
  });

  window.addEventListener("keydown", (ev) => {
    if (!on() || location.hash !== "#sheets" || /^(INPUT|SELECT|TEXTAREA)$/.test(ev.target.tagName)) return;
    if (tracing) {
      if (ev.key === "Enter" || ev.key === "Escape") { ev.preventDefault(); return stopTracing(); }
      if (ev.key === "Backspace" || ev.key === "Delete") {   // (the last point back)
        ev.preventDefault();
        const t = trackOn();
        if (!t) return;
        if (t.length < 2) return stopTracing();
        t.pop(); A.point = t.length - 1;
        return marksEdited();
      }
      return;
    }
    if (trackOn() && marksShown() && A.point != null && (ev.key === "Delete" || ev.key === "Backspace")) { ev.preventDefault(); return removePoint(A.point); }
    if (A.mark && marksShown()) {
      if ((ev.key === "Delete" || ev.key === "Backspace") && !A.mark.known) { ev.preventDefault(); return removeMark(A.mark); }
      if (!A.mark.known && ev.key.startsWith("Arrow") && nudgeMark(ev)) return ev.preventDefault();
    }
    if ((ev.key === "Delete" || ev.key === "Backspace") && A.sel >= 0) { ev.preventDefault(); remove(); }
    if (ev.key === "Escape" && picking) { picking = null; return render(); }
    if (ev.key === "Escape") { if (A.mark) { A.mark = null; renderMarks(); redraw(); } select(-1); }
  });

  // an SMB1 or SMB3 map's sky is a color of the image itself: the pixel clicked
  function pickSky(x, y) {
    const one = document.createElement("canvas"), cx = one.getContext("2d");
    one.width = one.height = 1;
    cx.drawImage(stage, x, y, 1, 1, 0, 0, 1, 1);
    const [r, g, b, a] = cx.getImageData(0, 0, 1, 1).data, what = picking;
    if (!a) return;                                          // (off the image)
    picking = null;
    if (what === "map") { A.map.sky = [r, g, b]; return mapEdited(); }
    if (!A.areas[A.sel]) return render();
    A.areas[A.sel].sky = [r, g, b];
    changed(); renderAreaForm(); renderActions(); redraw();
  }
  const pickButton = (what) => `<button type="button" class="ar-picksky" data-what="${what}">${picking === what ? "Click its open sky on the map…" : "Pick from map"}</button>`;

  function select(i) {
    if (A.sel === i) return;
    picking = null;
    A.sel = i;
    if (i >= 0) { stopTracing(); A.mark = null; }
    render();
    redraw();
  }

  function remove() {
    if (A.sel < 0) return;
    A.areas.splice(A.sel, 1);
    A.sel = -1;
    changed();
    render();
    redraw();
  }

  // this map's own background, sky or nudge was edited: its areas' "inherit" follow
  function mapEdited() {
    status = { text: mapChanged() ? "Not saved yet." : "", kind: "" };
    renderMap(); renderAreaForm(); renderActions(); redraw();
  }

  function changed() {
    A.dirty = true;
    status = { text: "Not saved yet.", kind: "" };
  }

  // --- the form ---------------------------------------------------------------------------

  const html = () => on() ? `<div id="ar-root"></div>` : "";

  function render() {
    if (!on()) {
      if ($("ar-actions")) $("ar-actions").hidden = true;
      return;
    }
    const S = A.S;
    const where = S.from ? (S.from === "mine" ? "your games.json" : "the repo's games.example.json") : "";
    $("ar-root").innerHTML = `
      <div class="sp-sec ar-sec"><strong class="small">Name</strong>
        <p class="small muted">What this image is called within its level (the Sheets, Scenes and Live lists): '(1/3)', 'Sub area'. Empty: worked out from the file's name.</p>
        <input type="text" id="ar-name" value="${esc(A.name)}" placeholder="(worked out from the file's name)"></div>
      ${S.map ? `<div class="sp-sec ar-sec"><strong class="small">This map</strong><div id="ar-map"></div></div>` : ""}
      <div class="sp-sec ar-sec">
        <strong class="small">Places on this map</strong>
        <p class="small">${S.smw ? `SMW backgrounds are set here: for the whole map (above) and per area (below).` : ""}
          Drag on the map to draw one. Click to select; drag to move, drag its edges to resize; Delete removes it.
          A scene (a thin outline) takes its facts from the smallest area holding that dot.
          ${where ? `Saved in ${esc(where)}.` : `None saved yet.`}</p>
        ${S.mismatch ? `<p class="small warn">This file is ${S.size.join("×")}, but the areas were drawn on ${S.saved_size.join("×")}: it's another
          drawing of this map, so the board keeps the scenes it has and cuts none from this one. Saving here records this size and uses it. Check they still sit where they should.</p>` : ""}
        <div id="ar-areaform"></div>
      </div>
      <div class="sp-sec ar-sec"><div id="ar-list"></div></div>
      <div class="sp-sec ar-sec" id="ar-marks"></div>`;
    renderMarks();
    renderMap();
    renderAreaForm();
    renderList();
    renderActions();
  }

  const options = (pairs, value) => pairs.map(([v, t]) => `<option value="${esc(v)}" ${v === value ? "selected" : ""}>${esc(t)}</option>`).join("");

  function inheritFact(key) {
    const e = entry();
    if (key === "indoor") return "by its look";
    return e && e[key] ? "level: on" : "level: off";
  }

  function renderAreaForm(valuesOnly = false) {
    const box = $("ar-areaform");
    if (!box) return;
    const a = A.areas[A.sel];
    if (!a) { box.innerHTML = `<p class="small muted">Nothing selected.</p>`; return; }
    if (valuesOnly) {            // (while dragging: just the numbers)
      if ($("ar-x")) ["x", "y", "w", "h"].forEach((k, i) => { $("ar-" + k).value = a.rect[i]; });
      return;
    }
    const e = entry(), S = A.S;
    const byWorld = {};
    for (const l of cat().levels) (byWorld[l.world] ||= []).push(l);
    const levelSel = `<select id="ar-level" data-k="level"><option value="">(none)</option>${Object.entries(byWorld).map(([w, ls]) =>
      `<optgroup label="${esc(w)}">${options(ls.map((l) => [l.id, l.name]), a.level || "")}</optgroup>`).join("")}</select>`;
    const own = (levelOf(a.level) || {}).group;
    const inheritGroup = own || (e && (e.group || (levelOf(e.level) || {}).group)) || "";
    const groups = Object.entries(cat().groups).map(([g, v]) => [g, v.name]);
    const state = (k) => a[k] === true ? "1" : a[k] === false ? "0" : "";
    const toggles = TOGGLES.map(([k, t]) => `<label for="ar-${k}">${t}</label>
      <select id="ar-${k}" data-k="${k}">${options([["", `inherit (${inheritFact(k)})`], ["1", "on"], ["0", "off"]], state(k))}</select>`).join("");
    let smw = "";
    if (S.smw) {
      const bgs = S.smw.backgrounds, lvBg = e.background || "S00";
      const shift = a.bg_shift || [];
      const skies = S.smw.skies.map((c) => c.slice());
      for (const c of [e.sky, a.sky]) if (c && !skies.some((s) => s.join() === c.join())) skies.push(c);
      smw = `<label for="ar-bg">Background</label>
        <select id="ar-bg" data-k="background">${options([["", `inherit (this map: ${lvBg} · ${(bgs[lvBg] || {}).name || ""})`],
          ...Object.entries(bgs).map(([id, b]) => [id, `${id} · ${b.name}${b.fps ? " (animated)" : ""}`])], a.background || "")}</select>
        <label>Sky</label>
        <div class="ar-skies"><span class="ar-swatch ar-sky inherit ${a.sky ? "" : "on"}" data-sky="" title="inherit${e.sky ? " (this map: " + e.sky.join(", ") + ")" : ""}"
            style="background:rgb(${(e.sky || [0, 0, 0]).join(",")})">↺</span>${skies.map((c) =>
          `<span class="ar-swatch ar-sky ${a.sky && a.sky.join() === c.join() ? "on" : ""}" data-sky="${c.join(",")}" title="${c.join(", ")}" style="background:rgb(${c})"></span>`).join("")}</div>
        <label>Nudge</label>
        <div class="sp-xywh"><label>across <input type="number" id="ar-dx" step="8" placeholder="${((e && e.bg_shift) || [0, 0])[0]}" value="${shift.length ? shift[0] : ""}"></label>
          <label>down <input type="number" id="ar-dy" step="4" placeholder="${((e && e.bg_shift) || [0, 0])[1]}" value="${shift.length ? shift[1] : ""}"></label></div>
        ${a.background && tallSpan(a.background, a.rect[2], a.rect[1], a.rect[3], false) ? `<span></span>
        <label class="small"><input type="checkbox" id="ar-rep" ${a.bg_repeat ? "checked" : ""}> Background repeats down</label>` : ""}
        <span></span>${picker("ar-pick", "ar")}`;
    } else if (S.map) {
      smw = `<label>Sky</label>
        <div class="ar-skies"><span class="ar-swatch ar-sky inherit ${a.sky ? "" : "on"}" data-sky="" title="inherit${e.sky ? " (this map: " + e.sky.join(", ") + ")" : ""}"
            style="background:rgb(${(e.sky || [0, 0, 0]).join(",")})">↺</span>${a.sky ? `<span class="ar-swatch ar-sky on" data-sky="${a.sky.join(",")}" title="${a.sky.join(", ")}" style="background:rgb(${a.sky})"></span>` : ""}
          ${pickButton("area")}</div>`;
    }
    box.innerHTML = `<div class="sp-grid">
      <label for="ar-level">Level</label><div>${levelSel}<div class="small"><a href="#games" id="ar-togames">Edit levels in the Games tab</a></div></div>
      <label for="ar-part">Part</label><input type="text" id="ar-part" data-k="part" value="${esc(a.part || "")}" placeholder="main, bonus room, pipe room...">
      <label for="ar-group">Group</label>
      <select id="ar-group" data-k="group">${options([["", `inherit${inheritGroup ? " (" + ((cat().groups[inheritGroup] || {}).name || inheritGroup) + ")" : ""}`], ...groups], a.group || "")}</select>
      ${toggles}${smw}
      <label>Rectangle</label>
      <div class="sp-xywh"><label>x <input type="number" id="ar-x" value="${a.rect[0]}"></label><label>y <input type="number" id="ar-y" value="${a.rect[1]}"></label>
        <label>w <input type="number" id="ar-w" value="${a.rect[2]}"></label><label>h <input type="number" id="ar-h" value="${a.rect[3]}"></label></div>
    </div>
    ${S.smw ? `<canvas id="ar-prev" class="ar-prev" width="256" height="128" title="a scene here: the sky, the background, the stage"></canvas>` : ""}
    <div class="row"><button id="ar-del" type="button">Delete this area</button></div>`;
    if (S.smw) preview();
  }

  // "Doors, pipes and nets": the map's marks (its level's, in mario.json), a list, and the selected one's numbers
  function renderMarks() {
    const box = $("ar-marks");
    if (!box) return;
    const all = marksList(), known = all.filter((k) => k.known), unused = known.filter((k) => !usedBy(k).length);
    // (the known ones no scene uses are only counted, but for one selected on the map)
    const count = (ks) => {
      const n = (kind, one, many) => { const c = ks.filter((k) => k.kind === kind).length; return c ? [`${c} ${c === 1 ? one : many}`] : []; };
      const pipes = ks.filter((k) => k.kind === "exits" && isPipe(markOf(k)[0])).length, doors = ks.filter((k) => k.kind === "exits").length - pipes;
      const said = [...(doors ? [`${doors} door${doors === 1 ? "" : "s"}`] : []), ...(pipes ? [`${pipes} pipe${pipes === 1 ? "" : "s"}`] : []),
        ...(ks.some((k) => k.kind === "nets") ? ["nets"] : []), ...n("net_doors", "net door", "net doors"), ...n("lines", "line", "lines")];
      return said.length ? `This map has ${said.join(", ")}.` : "Nothing like that on this map.";
    };
    const rows = all.filter((k) => !unused.includes(k) || sameMark(k, A.mark)).map((k) => {
      const m = markOf(k), track = isTrack(k.kind, m), [x0, , wide] = mapMarks.rect(k.kind, m), [l, r] = track ? [x0, x0 + wide] : spanOf(k.kind, m);
      return `<div class="mk-row ${sameMark(k, A.mark) ? "on" : ""}" data-mk="${k.kind}:${k.i}:${k.known ? "map" : "added"}">
        <span class="mk-chip" style="background:${COLOR[k.kind]}"></span><span>${esc(markName(k.kind, m))}${k.known ? "" : " (added)"}</span>
        <span class="small muted">${resizable(k.kind) ? `${l} to ${r}` : l}, ${track ? `${m.length} point${m.length === 1 ? "" : "s"}` : `at ${m[yAt(k.kind)]}`}${usedBy(k).length ? "" : " (unused)"}</span></div>`;
    });
    const on = marksShown();
    box.innerHTML = `<strong class="small">Doors, pipes and nets</strong>
      <p class="small muted">${count(known)} ${unused.length < known.length ? "The ones in its scenes:" : known.length ? "None is in a scene." : ""}</p>
      <label class="check small"><input type="checkbox" id="mk-show" ${on ? "checked" : ""}> Show them on the map</label>
      ${!A.S.add_marks ? "" : !A.marks ? `<p class="small muted">Pick scenes for this map in the Scenes tab before adding any.</p>` : `<div class="row" id="mk-add">
        <button type="button" data-add="door" title="A door he can leave by">Add door</button>
        <button type="button" data-add="pipe" title="A pipe he can leave by, sinking down it">Add pipe</button>
        <button type="button" data-add="net" title="A fence a net Koopa climbs: from its left edge to its right, and the row of its bottom">Add net</button>
        <button type="button" data-add="net-door" title="A swivel door in a net">Add net door</button>
        <button type="button" data-add="line" title="The line a Grinder or Fuzzy rides: from its left end to its right, at a height">Add line</button>
        ${A.S.smw ? `<button type="button" data-add="track" class="${tracing ? "primary" : ""}" title="A line of any shape for a Grinder or Fuzzy to ride: click each corner of it on the map">Draw track</button>` : ""}
      </div>`}
      ${tracing ? `<p class="small">Click ${tracing.first ? "where the track starts, then each corner" : "each corner"} on the map. Double-click the last one, or press Enter, to finish; click the first again to make a loop.
        Backspace takes back a point. It snaps to 8 px (Alt: freely).</p>` : ""}
      <div>${rows.join("")}</div>
      <div id="mk-form"></div>
      <p class="small muted">The map's own stay where they are; a scene can turn one off, in the Scenes tab. He uses a door or pipe in a
        scene whose floor is at the door's foot or the pipe's mouth; a Grinder rides a line going right across one, just over the floor,
        or a track that comes in from outside it and goes out again.
        Where a net fills a scene, or goes right across low behind its floor, he climbs it himself. He swings round on a net door where it fills the scene.</p>
      ${!A.marks || !KINDS.some((kind) => A.marks[kind].length) ? "" : `<p class="small muted">Drag one you added to move it, or a net's or line's edges to resize it: it snaps to 8 px (Alt: freely).
        The arrow keys nudge it (Shift: 8 px; Alt moves its right edge) and Delete removes it. Hold Shift to reach an area under it.</p>`}`;
    renderMarkForm();
  }

  function renderMarkForm() {
    const box = $("mk-form");
    if (!box) return;
    const k = A.mark;
    if (!k) { box.innerHTML = ""; return; }
    const m = markOf(k);
    if (isTrack(k.kind, m)) return trackForm(box, k, m);
    const [l, r] = spanOf(k.kind, m);
    const num = (id, label, tip, v, extra = "") => `<label for="${id}" title="${esc(tip)}">${label}</label>
      <input type="number" id="${id}" value="${v}" ${extra} title="${esc(tip)}">`;
    const px = "From the map's left edge, in pixels", fixed = !resizable(k.kind), used = usedBy(k), pipe = isPipe(m[0]);
    const why = { exits: `with its floor at the ${pipe ? "pipe's mouth" : "door's foot"}`, nets: "with its bottom in view, or filled by it", lines: "right across, just over its floor", net_doors: "in reach, with nothing but net around it" }[k.kind];
    const where = `<p class="small ${used.length ? "muted" : "warn"}">${used.length ? `In scene ${used.map((s) => `x=${s.x}`).join(", ")}. The Scenes tab can turn it off there.`
      : `Not used: no scene has it ${why}.`}</p>`;
    if (k.known) { box.innerHTML = where; return; }
    box.innerHTML = `<div class="sp-grid">
      ${k.kind === "exits" ? `<label for="mk-kind" title="A door he walks through, or a pipe he sinks down">Kind</label>
        <select id="mk-kind">${Object.entries(EXITS).filter(([e]) => e === "door" || e === "pipe" || A.S.smw || m[0] === e)
          .map(([e, [name]]) => `<option value="${e}" ${m[0] === e ? "selected" : ""}>${name}</option>`).join("")}</select>` : ""}
      ${num("mk-l", "Left edge", px, l, 'min="0"')}
      ${fixed ? num("mk-y", k.kind === "net_doors" ? "Top" : pipe ? "Mouth" : "Foot", k.kind === "net_doors" ? "Its top, from the map's top edge, in pixels" : pipe ? "The row of its mouth, where he stands, from the map's top edge, in pixels" : "The row of the floor it stands on, from the map's top edge, in pixels", m[yAt(k.kind)], 'min="0"')
        : num("mk-w", "Width", "How wide it is, in pixels (at least 8)", r - l, `min="${MIN_W}"`) + num("mk-r", "Right edge", px, r)}
      ${k.kind === "nets" ? num("mk-y", "Bottom", "The row of the mesh's bottom, from the map's top edge, in pixels", m[2], 'min="0"')
        + num("mk-h", "Height", "How tall the mesh is, up from its bottom, in pixels (at least 8)", m[3], `min="${MIN_W}"`) : ""}
      ${k.kind === "lines" ? num("mk-y", "Height of the line", "How far down the map the line runs, from the map's top edge, in pixels", m[2], 'min="0"') : ""}
    </div>
    ${where}
    <div class="row"><button type="button" id="mk-del">Delete this ${esc(markName(k.kind, m).toLowerCase())}</button></div>`;
  }

  // a track's points, and what keeps the scenes near it from using it
  function trackForm(box, k, m) {
    const used = usedBy(k), WHY = { ends: "it stops inside the scene: take it past the edge", loop: "it goes round inside the scene, so nothing can come in along it", floor: "it runs into the floor" };
    const near = m.length < 2 ? [] : scenes().map((s) => [s, mapMarks.trackUse(m, s)]).filter(([, why]) => WHY[why]);
    const where = `${used.length ? `<p class="small muted">In scene ${used.map((s) => `x=${s.x}`).join(", ")}. A saw comes along it if Mario has a way past.</p>`
      : near.length ? "" : `<p class="small warn">Not used: it isn't in any scene.</p>`}
      ${near.map(([s, why]) => `<p class="small warn">Not used in scene x=${s.x}: ${WHY[why]}.</p>`).join("")}`;
    if (k.known) { box.innerHTML = where; return; }
    const last = m.length - 1;
    box.innerHTML = `<div class="mk-points">${m.map((p, i) => `<div class="mk-point ${i === A.point ? "on" : ""}">
        <span class="small muted">${i + 1}</span>
        <input type="number" id="mk-px-${i}" value="${p[0]}" min="0" aria-label="Point ${i + 1}, across" title="From the map's left edge, in pixels">
        <input type="number" id="mk-py-${i}" value="${p[1]}" min="0" aria-label="Point ${i + 1}, down" title="From the map's top edge, in pixels">
        ${i < last && cornerAt(m, i) >= 0 ? `<label class="check small" title="Round this corner off, as far as its two sides leave room for"><input type="checkbox" id="mk-pc-${i}" ${p[2] ? "checked" : ""}> Curved</label>` : ""}
      </div>`).join("")}</div>
    <p class="small muted">Drag a point to move it. Double-click a corner to curve it, or the line to add a point. Delete removes the point you clicked.</p>
    ${where}
    <div class="row"><button type="button" id="mk-more" ${tracing ? "disabled" : ""}>Draw on from its end</button> <button type="button" id="mk-del">Delete this track</button></div>`;
  }

  function fillMarkValues() {       // (while dragging: just the numbers)
    const t = trackOn();
    if (t) { t.forEach((p, i) => { if ($(`mk-px-${i}`)) { $(`mk-px-${i}`).value = p[0]; $(`mk-py-${i}`).value = p[1]; } }); return; }
    if (!A.mark || !$("mk-l")) return;
    const m = markOf(A.mark), [l, r] = spanOf(A.mark.kind, m);
    $("mk-l").value = l;
    if ($("mk-w")) { $("mk-w").value = r - l; $("mk-r").value = r; }
    if ($("mk-y")) $("mk-y").value = m[yAt(A.mark.kind)];
    if ($("mk-h")) $("mk-h").value = m[3];
    if ($("mk-kind")) $("mk-kind").value = m[0];
  }

  function renderList() {
    const box = $("ar-list");
    if (!box) return;
    const all = scenes(), rows = A.areas.map((a, i) => {
      const inn = all.filter((s) => sceneArea(s) === i);
      return `<div class="ar-row ${i === A.sel ? "on" : ""}" data-i="${i}">
        <span class="ar-chip" style="background:${color(groupOf(a), 1)}"></span>
        <span class="ar-name">${esc(label(a))}</span>
        <span class="small">${inn.length} scene${inn.length === 1 ? "" : "s"}</span>
        ${inn.length ? `<div class="small ar-scenes">${inn.map((s) => `${esc(s.level)} x ${s.x}`).join(", ")}</div>` : ""}</div>`;
    });
    const none = all.filter((s) => sceneArea(s) < 0).length;
    box.innerHTML = `<strong class="small">Areas of this map (${A.areas.length})</strong>
      ${rows.join("") || `<p class="small muted">None yet: this map behaves as its level says.</p>`}
      ${all.length ? `<p class="small muted">${none} of ${all.length} scene${all.length === 1 ? "" : "s"} outside every area (they take the level's own).</p>` : ""}`;
  }

  function renderActions() {
    const el = $("ar-actions");
    if (!el) return;
    el.hidden = false;
    el.innerHTML = `<div class="row">
        <button id="ar-save" class="primary" ${anyDirty() ? "" : "disabled"}>Save</button>
        <button id="ar-discard" ${anyDirty() ? "" : "disabled"}>Discard</button>
        <span class="grow"></span>
        <label class="small" for="ar-to">Save to</label>
        <select id="ar-to" title="games.json: yours, not committed, read over the repo's. The repo's: games.example.json itself.">
          <option value="mine" ${saveTo() === "mine" ? "selected" : ""}>my games.json</option>
          <option value="repo" ${saveTo() === "repo" ? "selected" : ""}>the repo's games.example.json</option></select></div>
      <div class="status ${status.kind}" id="ar-status">${esc(status.text)}</div>
      ${build ? `<div class="row small"><span class="warn">Backgrounds or water changed: the built scenes need a rebuild.</span>
        <button id="ar-build">Build scenes</button></div>` : ""}`;
  }

  function setStatus(text, kind = "") {
    status = { text, kind };
    const el = $("ar-status");
    if (el) { el.textContent = text; el.className = "status " + kind; }
  }

  // --- the SMW preview: sky, background, then the stage window -------------------------------

  const loadImage = (url) => images[url] ||= new Promise((ok) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null); i.src = url; });

  // one frame of a background, its placeholder sky filled with `sky` (null: left clear) (and what's under it, if it has an under panel)
  async function bgPanel(id, sky) {
    const bg = A.S.smw.backgrounds[id], im = await loadImage(sheetUrl(bg.sheet));
    if (!im) return null;
    const [x, y, w, h] = bg.frames[0], c = document.createElement("canvas");
    c.width = w; c.height = h;
    const cx = c.getContext("2d", { willReadFrequently: true });
    cx.drawImage(im, x, y, w, h, 0, 0, w, h);
    const d = cx.getImageData(0, 0, w, h), ph = A.S.smw.placeholder;
    let under = null;
    if (bg.under) {
      const u = document.createElement("canvas"); u.width = w; u.height = h;
      u.getContext("2d").drawImage(im, bg.under[0], bg.under[1], w, h, 0, 0, w, h);
      under = u.getContext("2d").getImageData(0, 0, w, h).data;
    }
    for (let i = 0; i < d.data.length; i += 4) {
      if (d.data[i] === ph[0] && d.data[i + 1] === ph[1] && d.data[i + 2] === ph[2]) {
        const from = under && !(under[i] === ph[0] && under[i + 1] === ph[1] && under[i + 2] === ph[2]) ? under : null;
        if (!from && !sky) { d.data[i + 3] = 0; continue; }
        const c3 = from ? [from[i], from[i + 1], from[i + 2]] : sky;
        d.data[i] = c3[0]; d.data[i + 1] = c3[1]; d.data[i + 2] = c3[2]; d.data[i + 3] = 255;
      } else if (bg.half) for (let j = i; j < i + 3; j++) d.data[j] >>= 1;
    }
    cx.putImageData(d, 0, 0);
    return c;
  }

  async function preview() {
    const a = A.areas[A.sel], c = $("ar-prev");
    if (!a || !c || !stage) return;
    const e = entry() || {};
    const id = a.background || e.background || "S00", sky = a.sky || e.sky || A.S.smw.skies[2], shift = a.bg_shift || e.bg_shift || [0, 0];
    const spot = scenes().find((s) => areaAt(s.x + AT_X, s.top + AT_Y) === A.sel) || { x: Math.round(a.rect[0] + a.rect[2] / 2 - AT_X), top: Math.round(a.rect[1] + a.rect[3] / 2 - AT_Y) };
    await paint(c, id, sky, shift, spot, () => A.areas[A.sel] === a, areaSpan(a));
  }

  // a scene of this panel's size at `spot` (x, top) on the stage, over the sky and the background panel, on canvas c
  async function paint(c, id, sky, shift, spot, still = () => true, span = null) {
    const smw = A.S.smw, panel = await bgPanel(id, sky);
    if (!panel || !still() || !c.isConnected) return;
    const small = document.createElement("canvas"); small.width = SCENE_W; small.height = SCENE_H;
    const cx = small.getContext("2d"), w = panel.width, h = panel.height;
    cx.fillStyle = `rgb(${sky})`; cx.fillRect(0, 0, SCENE_W, SCENE_H);
    const mod = (v, m) => ((v % m) + m) % m;
    const bx = mod(spot.x + (shift[0] || 0), w);
    const by = span ? mod(spanRow(span, spot.top, h, bgRow(id)) + (shift[1] || 0), h) : mod(spot.top - (smw.bg_y || 0) + (shift[1] || 0), h);
    for (let oy = -by; oy < SCENE_H; oy += h) for (let ox = -bx; ox < SCENE_W; ox += w) cx.drawImage(panel, ox, oy);
    cx.drawImage(stage, spot.x, spot.top, SCENE_W, SCENE_H, 0, 0, SCENE_W, SCENE_H);
    const f = frontOf(), over = f && frontShown && await panelFor(f.id, null);
    if (over && still() && c.isConnected) putFront(cx, 1, spot.x, spot.top, SCENE_W, SCENE_H, over);
    const out = c.getContext("2d");
    out.imageSmoothingEnabled = false;
    out.clearRect(0, 0, c.width, c.height);
    out.drawImage(small, 0, 0, c.width, c.height);
  }

  // --- this map: its own background, sky and nudge (the mario.json level) ----------------------

  // "Pick from the backgrounds…": a fold, closed until asked for, showing each background whole (its first
  // frame with the sky filled in), as the Scenes tab's picker did; the pictures are drawn when it opens
  const picker = (id, kind) => `<details id="${id}" class="bgp" data-kind="${kind}"><summary class="small">Pick from the backgrounds…</summary>
    <div class="bgp-grid"></div></details>`;

  async function fillPicker(box) {
    const grid = box.querySelector(".bgp-grid"), kind = box.dataset.kind, bgs = A.S.smw.backgrounds;
    const a = A.areas[A.sel], sky = (kind === "ar" ? a && a.sky : null) || A.map.sky || A.S.smw.skies[2];
    const now = kind === "ar" ? (a && a.background) || "" : A.map.background || "S00";
    grid.innerHTML = Object.entries(bgs).map(([id, b]) => {
      const [, , w, h] = b.frames[0];
      return `<button type="button" class="bgp-item ${id === now ? "on" : ""}" data-id="${id}" title="${esc(b.name)}">
        <canvas width="128" height="${Math.round(h / 4)}" data-id="${id}"></canvas>
        <span class="small">${esc(b.name)}</span><span class="small muted">${id}${b.fps ? " · animated" : ""}</span></button>`;
    }).join("");
    for (const cv of grid.querySelectorAll("canvas")) {
      const panel = await panelFor(cv.dataset.id, sky);
      if (!panel || !cv.isConnected) continue;
      const cx = cv.getContext("2d");
      cx.imageSmoothingEnabled = true;
      cx.drawImage(panel, 0, 0, cv.width, cv.height);
    }
  }

  function renderMap() {
    const box = $("ar-map");
    if (!box) return;
    if (!A.S.smw) {
      const sky = A.map.sky;
      box.innerHTML = `<p class="small">The color that's see-through on this map: its open sky, not water. A black room needs none of its own.</p>
        <div class="ar-skies">${sky ? `<span class="ar-swatch on" style="background:rgb(${sky})"></span><span class="small">${sky.join(", ")}</span>` : `<span class="small muted">None yet.</span>`}
          ${pickButton("map")}</div>`;
      return;
    }
    const bgs = A.S.smw.backgrounds, m = A.map;
    const skies = A.S.smw.skies.map((c) => c.slice());
    if (m.sky && !skies.some((c) => c.join() === m.sky.join())) skies.push(m.sky);
    const sh = m.bg_shift || [0, 0];
    const tall = tallSpan(m.background || "S00", mapSize()[0], 0, mapSize()[1], m.bg_repeat);
    box.innerHTML = `<p class="small">This map's background, sky and nudge, kept with the image; an area can set its own.</p>
      ${tall ? `<p class="small note">Tall map: the background moves with the camera (parallax), so it's shown in a TV-sized window around the selected scene or the mouse.</p>` : ""}
      <div class="sp-grid">
        <label for="mp-bg">Background</label>
        <select id="mp-bg">${options(Object.entries(bgs).map(([id, b]) => [id, `${id} · ${b.name}${b.fps ? " (animated)" : ""}`]), m.background || "S00")}</select>
        <span></span>${picker("mp-pick", "mp")}
        <label>Sky</label>
        <div class="ar-skies">${skies.map((c) => `<span class="ar-swatch mp-sky ${m.sky && m.sky.join() === c.join() ? "on" : ""}" data-sky="${c.join(",")}"
          title="${c.join(", ")}" style="background:rgb(${c})"></span>`).join("")}</div>
        <label>Nudge</label>
        <div class="sp-xywh"><label>across <input type="number" id="mp-dx" step="8" value="${sh[0]}"></label>
          <label>down <input type="number" id="mp-dy" step="4" value="${sh[1]}"></label></div>
        ${tallSpan(m.background || "S00", mapSize()[0], 0, mapSize()[1], false) ? `<span></span>
        <label class="small"><input type="checkbox" id="mp-rep" ${m.bg_repeat ? "checked" : ""}> Background repeats down</label>` : ""}
        ${frontOf() ? `<label>In front</label>
        <label class="small" title="It drifts left over everything. It's still here; Live shows it moving, and each scene can say where it starts (Scenes tab)"><input type="checkbox" id="mp-front" ${frontShown ? "checked" : ""}> Show the ${frontOf().adds ? "mist" : "fish"}</label>` : ""}
      </div>
      <canvas id="mp-prev" class="ar-prev" width="256" height="128" title="a scene on this map: the sky, the background, the stage"></canvas>`;
    previewMap();
  }

  async function previewMap() {
    const c = $("mp-prev"), e = entry();
    if (!c || !e || !stage) return;
    const s = scenes()[0] || { x: 0, top: (saved() || {}).top || 0 };
    await paint(c, e.background || "S00", e.sky || A.S.smw.skies[2], e.bg_shift || [0, 0], s, undefined, mapSpan());
  }

  async function post(url, body) {
    try {
      const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      return await r.json();
    } catch (err) {
      return { ok: false, error: String(err) };
    }
  }

  // --- saving -------------------------------------------------------------------------------

  async function save() {
    stopTracing();
    setStatus("Saving…");
    let mapOut = null, out = { ok: true, rebuild: false }, nameOut = null, marksOut = null;
    if (marksChanged()) {
      marksOut = await post("api/sheets/marks/save", { sheet: A.id, marks: A.marks });
      if (!marksOut.ok) { setStatus(marksOut.error || "Couldn't save.", "err"); return; }
      const pk = $("picker");                    // (the Scenes tab's page reads them again when it's next shown)
      if (pk && pk.getAttribute("src")) pk.removeAttribute("src");
    }
    if (nameChanged()) {
      nameOut = await post("api/sheets/name/save", { sheet: A.id, name: A.name, to: saveTo() });
      if (!nameOut.ok) { setStatus(nameOut.error || "Couldn't save.", "err"); return; }
    }
    if (mapChanged()) {
      mapOut = await post("api/sheets/map/save", !A.S.smw ? { sheet: A.id, sky: A.map.sky, to: saveTo() } : { sheet: A.id, background: A.map.background || "S00", sky: A.map.sky || A.S.smw.skies[2], bg_shift: A.map.bg_shift || null, bg_repeat: A.map.bg_repeat || null, to: saveTo() });
      if (!mapOut.ok) { setStatus(mapOut.error || "Couldn't save.", "err"); return; }
    }
    if (A.dirty) {
      out = await post("api/sheets/areas/save", { sheet: A.id, areas: A.areas, to: saveTo() });
      if (!out.ok) { setStatus((mapOut ? "This map saved, but the areas didn't: " : "") + (out.error || "Couldn't save."), "err"); return; }
    }
    const sel = A.sel, was = A.areas.length, areasSaved = A.dirty, mark = A.mark;
    await open(A.id);
    A.sel = Math.min(sel, A.areas.length - 1);
    if (mark && (mark.known || (A.marks && A.marks[mark.kind][mark.i]))) { A.mark = mark; A.sel = -1; }
    build = !!(out.rebuild || (mapOut && mapOut.rebuild));
    const parts = [];
    if (marksOut) parts.push("its doors, pipes and nets to mario.json");
    if (nameOut) parts.push(`its name to ${saveTo() === "mine" ? "games.json" : "games.example.json"}`);
    if (mapOut) parts.push(`this map's ${A.S.smw ? "background" : "sky"} to ${saveTo() === "mine" ? "games.json" : "games.example.json"}`);
    if (areasSaved) parts.push(`${A.areas.length} area${A.areas.length === 1 ? "" : "s"} to ${saveTo() === "mine" ? "games.json" : "games.example.json"}`);
    status = { text: `Saved ${parts.join(" and ")}. The board has ${parts.length > 1 || !(mapOut || nameOut) ? "them" : "it"} now.${out.note || (mapOut && mapOut.note) ? " " + (out.note || mapOut.note) : ""}`, kind: "ok" };
    if (areasSaved && A.areas.length !== was) status.text += ` (${was - A.areas.length} off the image dropped.)`;
    render();
    redraw();
  }

  async function runBuild() {
    setStatus("Building scenes… (a few minutes)");
    const out = await post("scenes/api/build", {});
    build = !out.ok;
    setStatus(out.ok ? "Built. The board has the new scenes." : "Build failed: " + (out.output || out.error || ""), out.ok ? "ok" : "err");
    if (out.ok && window.studio) window.studio.control({ action: "reload" });
    renderActions();
  }

  // --- the form's events (it's redrawn often: listening on the form itself) ---------------------

  const form = $("sh-form");

  form.addEventListener("click", (ev) => {
    if (!on()) return;
    const t = ev.target, row = t.closest(".ar-row"), pick = t.closest(".bgp-item");
    if (pick) {                                              // a background from the fold: it's the map's, or the selected area's
      if (pick.closest("#mp-pick")) { A.map.background = pick.dataset.id; return mapEdited(); }
      const a = A.areas[A.sel];
      if (!a) return;
      a.background = pick.dataset.id;
      changed(); renderAreaForm(); renderList(); renderActions(); redraw();
      return;
    }
    const mrow = t.closest(".mk-row"), add = t.closest("[data-add]");
    if (mrow) { const [kind, i, own] = mrow.dataset.mk.split(":"); selectMark({ kind, i: +i, known: own === "map" }); return redraw(); }
    if (add) return addMark(add.dataset.add);
    if (t.id === "mk-del") return removeMark(A.mark);
    if (t.id === "mk-more") { tracing = {}; A.point = trackOn().length - 1; renderMarks(); return redraw(); }
    if (row) return select(+row.dataset.i);
    if (t.id === "ar-togames") { sessionStorage.setItem("gamesSection", "worlds"); return; }   // (the link goes on to #games)
    if (t.id === "ar-del") return remove();
    if (t.id === "ar-save") return save();
    if (t.id === "ar-build") return runBuild();
    if (t.id === "ar-discard") {
      A.areas = JSON.parse(JSON.stringify(A.S.areas)); A.sel = -1; A.dirty = false; picking = null; A.map = mapOf(); A.name = A.S.name || "";
      A.marks = A.S.marks ? JSON.parse(JSON.stringify(A.S.marks)) : null; A.mark = A.point = tracing = null;
      status = { text: "", kind: "" };
      render(); redraw();
      return;
    }
    if (t.classList.contains("ar-picksky")) {
      picking = picking === t.dataset.what ? null : t.dataset.what;
      renderMap(); renderAreaForm();
      return;
    }
    if (t.classList.contains("mp-sky")) {
      A.map.sky = t.dataset.sky.split(",").map(Number);
      mapEdited();
      return;
    }
    if (t.classList.contains("ar-sky")) {
      const a = A.areas[A.sel];
      if (t.dataset.sky) a.sky = t.dataset.sky.split(",").map(Number); else delete a.sky;
      changed(); renderAreaForm(); renderActions(); redraw();
      return;
    }
  });

  // the fold opens: its backgrounds are drawn then
  form.addEventListener("toggle", (ev) => {
    const d = ev.target;
    if (on() && d.classList && d.classList.contains("bgp") && d.open && A.S.smw) fillPicker(d);
  }, true);

  // text as it's typed (the list and the map follow); the rest on change
  form.addEventListener("input", (ev) => {
    if (!on()) return;
    const t = ev.target;
    if (t.id === "ar-name") {
      A.name = t.value;
      status = { text: anyDirty() ? "Not saved yet." : "", kind: "" };
      renderActions();
      return;
    }
    const a = A.areas[A.sel];
    if (!a || t.id !== "ar-part") return;
    if (t.value.trim()) a.part = t.value; else delete a.part;
    changed(); renderList(); renderActions(); redraw();
  });

  form.addEventListener("change", (ev) => {
    if (!on()) return;
    const t = ev.target;
    if (t.id === "ar-to") { localStorage.setItem("levelsSaveTo", t.value); return; }
    if (t.id === "mp-front") { frontShown = t.checked; preview(); previewMap(); return redraw(); }
    if (t.id === "mp-bg") { A.map.background = t.value; return mapEdited(); }
    if (t.id === "mp-rep") { if (t.checked) A.map.bg_repeat = true; else delete A.map.bg_repeat; return mapEdited(); }
    if (t.id === "mp-dx" || t.id === "mp-dy") {
      const dx = Math.round(+$("mp-dx").value) || 0, dy = Math.round(+$("mp-dy").value) || 0;
      if (dx || dy) A.map.bg_shift = [dx, dy]; else delete A.map.bg_shift;
      return mapEdited();
    }
    if (t.id === "mk-show") { renderMarks(); return redraw(); }
    if (t.id.startsWith("mk-")) return markField(t);
    const a = A.areas[A.sel];
    if (!a) return;
    if (["ar-x", "ar-y", "ar-w", "ar-h"].includes(t.id)) {
      const r = a.rect.slice(), i = ["x", "y", "w", "h"].indexOf(t.id.slice(3));
      r[i] = Math.max(i > 1 ? 1 : 0, Math.round(+t.value) || 0);
      a.rect = clampRect(r);
    } else if (t.id === "ar-rep") {
      if (t.checked) a.bg_repeat = true; else delete a.bg_repeat;
    } else if (t.id === "ar-dx" || t.id === "ar-dy") {
      const dx = $("ar-dx").value, dy = $("ar-dy").value;
      if (dx === "" && dy === "") delete a.bg_shift; else a.bg_shift = [Math.round(+dx) || 0, Math.round(+dy) || 0];
    } else if (t.dataset.k) {
      const k = t.dataset.k;
      if (TOGGLES.some(([n]) => n === k)) {
        if (t.value === "") delete a[k]; else a[k] = t.value === "1";
      } else if (t.value) a[k] = t.value; else delete a[k];
    } else return;
    changed();
    renderAreaForm(); renderList(); renderActions(); redraw();
  });

  // a number or the kind of the selected mark was typed: left edge moves it, width and right edge resize it
  function markField(t) {
    const k = A.mark;
    if (!k) return;
    const m = markOf(k), v = Math.round(+t.value) || 0;
    if (isTrack(k.kind, m)) {
      const [, what, i] = t.id.split("-"), p = m[+i];
      if (what === "pc") curve(m, +i, t.checked);
      else { const [x, y] = inMap(what === "px" ? [v, p[1]] : [p[0], v]); setPoint(m, +i, x, y, m.slice()); }
      A.point = +i;
      return marksEdited();
    }
    let [l, r] = spanOf(k.kind, m);
    if (t.id === "mk-kind") m[0] = t.value;
    else if (t.id === "mk-l") { r = Math.max(0, v) + (r - l); l = Math.max(0, v); }
    else if (t.id === "mk-w") r = l + Math.max(MIN_W, v);
    else if (t.id === "mk-r") r = Math.max(l + MIN_W, v);
    else if (t.id === "mk-y") m[yAt(k.kind)] = Math.max(0, v);
    else if (t.id === "mk-h") m[3] = Math.max(MIN_W, v);
    if (["mk-l", "mk-w", "mk-r"].includes(t.id)) setSpan(k.kind, m, l, r);
    marksEdited();
  }

  // leaving the page with changes not saved (the areas, this map's facts, its name, its marks)
  window.addEventListener("beforeunload", (ev) => { if (anyDirty()) { ev.preventDefault(); ev.returnValue = ""; } });

  const style = document.createElement("style");       // (the marks list's own: the studio's sheets are another's)
  style.textContent = `.mk-row { display: flex; align-items: center; gap: 8px; padding: 4px 6px; border-radius: 6px; cursor: pointer; font-size: 13px; }
    .mk-row:hover { background: var(--panel); } .mk-row.on { background: #33383e; }
    .mk-chip { width: 12px; height: 12px; border-radius: 3px; flex: none; }
    #mk-form { display: flex; flex-direction: column; gap: 8px; } #mk-form input[type=number] { width: 80px; }
    .mk-points { max-height: 260px; overflow-y: auto; } .mk-point { display: flex; align-items: center; gap: 8px; padding: 2px 4px; border-radius: 4px; }
    .mk-point.on { background: #33383e; } .mk-point input[type=number] { width: 64px !important; } .mk-point > span { min-width: 16px; text-align: right; }`;
  document.head.appendChild(style);

  // where to scroll to on opening: the first scene
  const focus = () => { const s = A && scenes()[0]; return s ? [s.x, s.top] : null; };

  window.sheetAreas = {
    open, close, html, render, draw, drawBackground, drawFront, focus,
    get active() { return on(); },
    get dirty() { return anyDirty(); },
    get live() { return A ? A.live : false; },
    set live(v) { if (A) A.live = v; },
  };
})();
