// The list of a game's scenes, one for the Live page and the Scenes tab (the scene
// picker, in its own frame, loads this too), so the two always look and behave alike:
//
//   WORLD 1                 a heading for each world, in the game's order
//     1-1             3     each level, with how many scenes it has ("–": none yet)
//       x=544               the open level's scenes, by where they are on its map
//       x=960  ice
//     1-2             2
//
// (The Sheets tab lists a level's images the same way: a level with one image selects it, one
// with several opens to list them, each piece labeled with its image's name.)
//
// Each page says what a click does: onLevel(key) for a level, onPiece(key) for a scene.
(() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  // levels: [{key, world, name, count, title?}] in order; open: the key of the level whose
  // pieces show, pieces: [{key, x, tags, title?, muted?}] for it; active: the piece (or level) marked
  function render(el, { levels, open = null, pieces = [], active = null, empty = "Nothing here." }) {
    let html = "", world = null;
    for (const lv of levels) {
      if (lv.world !== world) { world = lv.world; html += `<h3 class="sl-world">${esc(world)}</h3>`; }
      const isOpen = lv.key === open;
      html += `<button class="side-item sl-level${isOpen ? " open" : ""}${lv.key === active ? " on" : ""}" data-level="${esc(lv.key)}"
        title="${esc(lv.title || lv.name)}"><span>${esc(lv.name)}</span><span class="n ${lv.count ? "has" : ""}">${lv.count || "–"}</span></button>`;
      if (isOpen && pieces.length) {
        html += '<div class="sl-pieces">' + pieces.map((p) => `<button class="side-item in sl-piece${p.key === active ? " on" : ""}${p.muted ? " muted" : ""}"
          data-piece="${esc(p.key)}" title="${esc(p.title || "")}"><span><span class="x">${p.label != null ? esc(p.label) : "x=" + esc(p.x)}</span>${p.tags
          ? ` <span class="tags">${esc(p.tags)}</span>` : ""}</span></button>`).join("") + "</div>";
      }
    }
    el.innerHTML = html || `<p class="small">${esc(empty)}</p>`;
    el.classList.add("scene-list");
  }

  // the marked row, scrolled into view in whatever scrolls the list
  function reveal(el) {
    const on = el.querySelector(".sl-piece.on") || el.querySelector(".sl-level.on, .sl-level.open");
    if (!on) return;
    let box = el;
    while (box && box !== document.body && !(box.scrollHeight > box.clientHeight && getComputedStyle(box).overflowY !== "visible")) box = box.parentElement;
    if (!box || box === document.body) return;
    const r = on.getBoundingClientRect(), b = box.getBoundingClientRect();
    if (r.top < b.top + 60 || r.bottom > b.bottom - 10) box.scrollTop += r.top - b.top - box.clientHeight / 2;
  }

  // clicks: on the list element, once
  function listen(el, { onLevel, onPiece }) {
    el.addEventListener("click", (ev) => {
      const p = ev.target.closest("[data-piece]");
      if (p) return onPiece && onPiece(p.dataset.piece);
      const l = ev.target.closest("[data-level]");
      if (l) return onLevel && onLevel(l.dataset.level);
    });
  }

  window.sceneList = { render, reveal, listen };
})();
