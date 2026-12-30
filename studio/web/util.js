// The small things every page's script needs: finding an element, putting text into HTML,
// posting JSON, and the box edges that are dragged on the Sprites and Sheets tabs. The
// scene picker (scenes.html) loads it too, in its own frame.
(() => {
  const $ = (id) => document.getElementById(id);

  const ENTITIES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ENTITIES[c]);

  const clone = (o) => JSON.parse(JSON.stringify(o));

  // a sheet's image, by its id ("smw/stages/...")
  const sheetUrl = (id) => "sheets/" + id.split("/").map(encodeURIComponent).join("/");

  // the Response, for a caller that looks at its status; postJson for one that only wants the answer
  const post = (url, body) => fetch(url, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const postJson = async (url, body) => (await post(url, body)).json();

  // --- a box's edges --------------------------------------------------------------------

  // the edges of a box ([x, y, w, h] in screen px) within `near` px of a point, as
  // {l, r, t, b}; null when it's on none
  function edgesNear([x, y, w, h], mx, my, near) {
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

  // the box with those edges moved to (gx, gy) and the others where they were, at least 1 px each way
  function dragEdges([x, y, w, h], e, gx, gy) {
    let x0 = x, y0 = y, x1 = x + w, y1 = y + h;
    if (e.l) x0 = Math.min(gx, x1 - 1);
    if (e.r) x1 = Math.max(gx, x0 + 1);
    if (e.t) y0 = Math.min(gy, y1 - 1);
    if (e.b) y1 = Math.max(gy, y0 + 1);
    return [x0, y0, x1 - x0, y1 - y0];
  }

  window.studioUtil = { $, esc, clone, sheetUrl, post, postJson, edgesNear, edgeCursor, dragEdges };
})();
