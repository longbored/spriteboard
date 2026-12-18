// The list of a game's scenes, one for the Live page and the Scenes tab (the scene
// picker, in its own frame, loads this too), so the two always look and behave alike:
//
//   WORLD 1                 a block with a header for each world, in the game's order
//     1-1             3     each level, with how many scenes it has ("–": none yet)
//       x=544               the open level's scenes, by where they are on its map
//       x=960  ice
//     1-2             2
//
// A level with several images opens to list them (each with its scene count, labeled by what
// tells it from the others), and an open image lists its scenes under it:
//
//     #2 Morton's Castle   12      (the Sheets tab lists a level's images the same way)
//       (1/3)               4
//         x=544                    the open image's scenes
//       (2/3)               8
//
// Each page says what a click does: onLevel(key) for a level, onImage(key) for one of its
// images, onPiece(key) for a scene (or for an image, in the Sheets tab's list: see pieces).
(() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  // levels: [{key, world, name, count, title?, images?: [{key, label, count, title?}]}] in order;
  // open: the key of the level that's open, openImage: the key of its image that is (when it has
  // several); pieces: [{key, x | label, tags, title?, muted?}] for the open one (under the image
  // if there is one, else under the level); active: the piece, image or level marked
  function render(el, { levels, open = null, openImage = null, pieces = [], active = null, empty = "Nothing here." }) {
    const count = (n) => `<span class="n ${n ? "has" : ""}">${n || "–"}</span>`;
    const rows = (list, cls) => '<div class="sl-pieces">' + list.map((p) => `<button class="side-item ${cls} sl-piece${p.key === active ? " on" : ""}${p.muted ? " muted" : ""}"
      data-piece="${esc(p.key)}" title="${esc(p.title || "")}"><span><span class="x">${p.label != null ? esc(p.label) : "x=" + esc(p.x)}</span>${p.tags
      ? ` <span class="tags">${esc(p.tags)}</span>` : ""}</span></button>`).join("") + "</div>";
    let html = "", world = null;
    for (const lv of levels) {
      if (lv.world !== world) {      // each world is a group of its own (base.css: .side-group)
        if (world !== null) html += "</section>";
        world = lv.world; html += `<section class="side-group"><h3 class="sl-world">${esc(world)}</h3>`;
      }
      const isOpen = lv.key === open;
      html += `<button class="side-item sl-level${isOpen ? " open" : ""}${lv.key === active ? " on" : ""}" data-level="${esc(lv.key)}"
        title="${esc(lv.title || lv.name)}"><span>${esc(lv.name)}</span>${count(lv.count)}</button>`;
      if (!isOpen) continue;
      if (lv.images && lv.images.length > 1) {          // several images: they list under it, the open one's scenes under it
        html += '<div class="sl-pieces">';
        for (const im of lv.images) {
          html += `<button class="side-item in sl-image${im.key === openImage ? " open" : ""}${im.key === active ? " on" : ""}" data-image="${esc(im.key)}"
            title="${esc(im.title || im.label)}"><span>${esc(im.label)}</span>${count(im.count)}</button>`;
          if (im.key === openImage && pieces.length) html += rows(pieces, "in2");
        }
        html += "</div>";
      } else if (pieces.length) {
        html += rows(pieces, "in");
      }
    }
    if (world !== null) html += "</section>";
    el.innerHTML = html || `<p class="small">${esc(empty)}</p>`;
    el.classList.add("scene-list");
  }

  // the marked row, scrolled into view in whatever scrolls the list
  function reveal(el) {
    const on = el.querySelector(".sl-piece.on") || el.querySelector(".sl-image.on") || el.querySelector(".sl-level.on, .sl-level.open");
    if (!on) return;
    let box = el;
    while (box && box !== document.body && !(box.scrollHeight > box.clientHeight && getComputedStyle(box).overflowY !== "visible")) box = box.parentElement;
    if (!box || box === document.body) return;
    const r = on.getBoundingClientRect(), b = box.getBoundingClientRect();
    if (r.top < b.top + 60 || r.bottom > b.bottom - 10) box.scrollTop += r.top - b.top - box.clientHeight / 2;
  }

  // clicks: on the list element, once
  function listen(el, { onLevel, onImage, onPiece }) {
    el.addEventListener("click", (ev) => {
      const p = ev.target.closest("[data-piece]");
      if (p) return onPiece && onPiece(p.dataset.piece);
      const im = ev.target.closest("[data-image]");
      if (im) return onImage && onImage(im.dataset.image);
      const l = ev.target.closest("[data-level]");
      if (l) return onLevel && onLevel(l.dataset.level);
    });
  }

  // a list another page fills with flat headings (h3) and rows: wrap each heading and the rows
  // after it in a group block, as render() does, whenever the list changes
  function autoGroup(el) {
    const wrap = () => {
      if (![...el.children].some((c) => c.tagName === "H3")) return;
      let g = null;
      for (const c of [...el.children]) {
        if (c.tagName === "H3") { g = document.createElement("section"); g.className = "side-group"; el.insertBefore(g, c); }
        if (g) g.appendChild(c);
      }
    };
    new MutationObserver(wrap).observe(el, { childList: true });
    wrap();
  }

  window.sceneList = { render, reveal, listen, autoGroup };
  document.querySelectorAll("[data-autogroup]").forEach(autoGroup);
})();
