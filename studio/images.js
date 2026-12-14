// The image browser, for the Games tab (a game's images, and what each is for) and the
// Sheets tab (choose an image for a sheet): a game's images folder as a tree of folders,
// each file a thumbnail (loaded as it scrolls into view), and a viewer that zooms.
//
//   studioImages.browser(el, {game, onPick})   the tree, in el; onPick(path) when a file is clicked
//   studioImages.viewer(el)                    a zoomable image in el; .show(path)
//   studioImages.modal({game, title, onPick})  the tree over the page, for picking one
//
// Paths are the files' paths inside the sprites folder, as api/sheets/file takes them.
(() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const fileUrl = (path) => "api/sheets/file?path=" + encodeURIComponent(path);
  const thumbUrl = (path) => fileUrl(path) + "&thumb=96";

  // folders: {dirs: {name: node}, files: [path]} from the paths, the folder the game's images are in taken off
  function tree(files, strip) {
    const root = { dirs: {}, files: [], count: 0 };
    for (const f of files) {
      const parts = (strip && f.startsWith(strip + "/") ? f.slice(strip.length + 1) : f).split("/");
      let node = root;
      node.count++;
      for (const d of parts.slice(0, -1)) { node = node.dirs[d] ||= { dirs: {}, files: [], count: 0 }; node.count++; }
      node.files.push(f);
    }
    return root;
  }

  function browser(el, { game, onPick, selected = null, filter = true }) {
    let data = null, sel = selected, q = "";
    const open = new Set();                              // folders open (by their path)
    const api = {
      async reload() {
        el.innerHTML = `<p class="small muted">Loading…</p>`;
        data = await (await fetch("api/images?game=" + encodeURIComponent(game))).json();
        if (sel) for (let i = sel.lastIndexOf("/"); i > 0; i = sel.lastIndexOf("/", i - 1)) open.add(sel.slice(0, i));
        draw();
      },
      select(path) { sel = path; el.querySelectorAll(".im-file").forEach((f) => f.classList.toggle("on", f.dataset.path === sel)); },
      get files() { return data ? data.files : []; },
      get data() { return data; },
    };

    function folder(node, path, name) {
      const dirs = Object.keys(node.dirs).sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
      const inner = dirs.map((d) => folder(node.dirs[d], path ? path + "/" + d : d, d)).join("")
        + node.files.map(file).join("");
      if (!name) return inner;
      return `<details class="im-dir" data-dir="${esc(path)}" ${open.has(path) || q ? "open" : ""}>
        <summary>${esc(name)} <span class="muted">${node.count}</span></summary>${inner}</details>`;
    }

    function file(path) {
      const used = data.used[path] || [];
      return `<div class="im-file ${path === sel ? "on" : ""}" data-path="${esc(path)}" title="${esc(path)}">
        <img src="${thumbUrl(path)}" alt="" loading="lazy">
        <div><div class="im-name">${esc(path.split("/").pop().replace(/\.png$/i, ""))}</div>
          ${used.length ? `<div class="im-used" title="${esc(used.join(", "))}">${esc(used.length === 1 ? used[0] : used.length + " sheets")}</div>` : ""}</div>
      </div>`;
    }

    function draw() {
      const strip = data.whole ? "" : data.folder.replace(/\/+$/, "");
      const files = q ? data.files.filter((f) => f.toLowerCase().includes(q)) : data.files;
      const head = data.whole
        ? `<p class="small muted">${data.folder ? `No folder “${esc(data.folder)}” in ${esc(data.dir)}: ` : ""}every image in ${esc(data.dir)}.</p>` : "";
      el.innerHTML = (filter ? `<input type="search" class="im-filter" placeholder="Filter the names" value="${esc(q)}">` : "") + head
        + `<div class="im-tree">${files.length ? folder(tree(files, strip), "", "") : `<p class="small muted">${data.files.length ? "None match." : "No PNG images here."}</p>`}</div>`;
      const f = el.querySelector(".im-filter");
      if (f) f.oninput = () => { q = f.value.trim().toLowerCase(); const at = f.selectionStart; draw(); const g = el.querySelector(".im-filter"); g.focus(); g.setSelectionRange(at, at); };
    }

    el.classList.add("im-browser");
    el.addEventListener("toggle", (e) => {
      const d = e.target.closest && e.target.closest(".im-dir");
      if (d) d.open ? open.add(d.dataset.dir) : open.delete(d.dataset.dir);
    }, true);
    el.addEventListener("click", (e) => {
      const f = e.target.closest(".im-file");
      if (!f) return;
      api.select(f.dataset.path);
      onPick && onPick(f.dataset.path);
    });
    api.reload();
    return api;
  }

  // an image, zoomable, in el
  function viewer(el) {
    el.classList.add("im-viewer");
    el.innerHTML = `<div class="row im-bar"><strong class="im-title small"></strong><label class="small">Zoom
        <select class="im-zoom"><option value="0.25">¼</option><option value="0.5" selected>½</option><option value="1">1</option>
          <option value="2">2</option><option value="3">3</option></select></label>
        <span class="small muted im-size"></span></div>
      <div class="im-scroll"><img class="im-img" alt=""></div>`;
    const img = el.querySelector(".im-img"), zoom = el.querySelector(".im-zoom");
    const fit = () => { if (img.naturalWidth) img.style.width = img.naturalWidth * +zoom.value + "px"; };
    zoom.onchange = fit;
    img.onload = () => { fit(); el.querySelector(".im-size").textContent = `${img.naturalWidth}×${img.naturalHeight}`; };
    return {
      show(path) {
        el.querySelector(".im-title").textContent = path ? path.split("/").pop() : "";
        el.querySelector(".im-size").textContent = "";
        img.hidden = !path;
        if (path) { img.removeAttribute("style"); img.src = fileUrl(path); }
      },
    };
  }

  // the tree over the page: pick a file, or close it
  function modal({ game, title = "Choose an image", onPick }) {
    const back = document.createElement("div");
    back.className = "im-modal";
    back.innerHTML = `<div class="im-panel" role="dialog" aria-label="${esc(title)}">
      <div class="row"><strong class="grow">${esc(title)}</strong><button class="im-close">Close</button></div>
      <div class="im-body"><div class="im-list"></div><div class="im-look"></div></div></div>`;
    document.body.appendChild(back);
    const close = () => { back.remove(); document.removeEventListener("keydown", onKey); };
    const onKey = (e) => { if (e.key === "Escape") close(); };
    document.addEventListener("keydown", onKey);
    back.addEventListener("click", (e) => { if (e.target === back || e.target.closest(".im-close")) close(); });
    const look = viewer(back.querySelector(".im-look"));
    let picked = null;
    const bar = document.createElement("div");
    bar.className = "row im-choose";
    bar.innerHTML = `<button class="primary" disabled>Try this image</button><span class="small muted">Click one to look at it.</span>`;
    back.querySelector(".im-look").prepend(bar);
    bar.querySelector("button").onclick = () => { const p = picked; close(); onPick(p); };
    browser(back.querySelector(".im-list"), {
      game, onPick(path) {
        picked = path;
        look.show(path);
        bar.querySelector("button").disabled = false;
        bar.querySelector("span").textContent = path;
      },
    });
    return { close };
  }

  window.studioImages = { browser, viewer, modal, fileUrl, thumbUrl };
})();
