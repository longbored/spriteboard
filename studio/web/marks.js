// What's marked on a map: its doors and pipes ("exits"), nets, the swivel doors in them, and line
// guides, as docs/DATA.md has them. Drawn, named and matched to scenes here for the Sheets tab
// (areas.js) and the Scenes tab.
"use strict";
window.mapMarks = (() => {
  const W = (window.PANEL && window.PANEL.w) || 64, H = (window.PANEL && window.PANEL.h) || 32, GROUND = H - 7, FLOOR_NEAR = 4, RIDER = 16;      // (stage.py: a scene's floor row, its width, how near a foot must be; a Grinder's clearance)
  const NET_DOOR = 48;
  const EXITS = { door: ["Door", 16, 32], boss_door: ["Boss door", 32, 48], ghost_door: ["Ghost house door", 32, 48], pipe: ["Pipe", 32, 32], boss_pipe: ["Boss's pipe", 32, 32] };   // name, size
  const KINDS = ["nets", "net_doors", "lines", "exits"];      // (in the order they're drawn)
  const COLOR = { exits: "#4ade80", nets: "#fb923c", net_doors: "#facc15", lines: "#a78bfa", off: "#9ca3af" };
  const NAME = { nets: "Net", net_doors: "Net door", lines: "Line" };
  const name = (kind, m) => kind === "exits" ? EXITS[m[0]][0] : NAME[kind];
  const isPipe = (e) => e === "pipe" || e === "boss_pipe";

  function rect(kind, m) {                                    // [x, y, w, h] on the map
    if (kind === "exits") {                                   // (a door's up from its floor, a pipe's down from its mouth)
      const [e, x, y] = m, [, w, h] = EXITS[e];
      return [x, isPipe(e) ? y : y - h, w, h];
    }
    if (kind === "net_doors") return [m[0], m[1], NET_DOOR, NET_DOOR];
    if (kind === "nets") return [m[0], m[2] - m[3], m[1] - m[0], m[3]];
    return [m[0], m[2] - 4, m[1] - m[0], 8];
  }

  // whether a net is all there is in a scene: he climbs it, and swings its doors (climbing.py)
  const fills = (m, s) => m[0] <= s.x && m[1] >= s.x + W - 1 && m[2] - m[3] <= s.top && m[2] >= s.top + H - 1;

  // whether a scene {x, top, lo, hi} uses one, as stage.py has it. nets: all the map's
  function usedIn(kind, m, s, nets) {
    if (kind === "exits") {
      const [e, x, y] = m, w = EXITS[e][1], at = x - s.x, mid = at + w / 2;
      if (Math.abs(s.top + GROUND - y) > FLOOR_NEAR) return false;
      if (e === "boss_pipe") return mid >= 0 && mid <= W;
      if (!(at >= 0 && at <= W - w)) return false;
      const stand = mid - 8;
      if (s.walk) return s.walk.some((t) => stand >= t - 8 && stand <= t + 8);
      return stand >= s.lo - 8 && stand <= s.hi + 8;
    }
    if (kind === "net_doors") {
      const mid = m[0] + NET_DOOR / 2 - s.x, feet = s.top + GROUND - m[1] - 34;
      return nets.some((n) => fills(n, s)) && mid >= 8 && mid <= W - 8 && feet >= -13 && feet <= 11;
    }
    if (nets.some((n) => fills(n, s))) return kind === "nets" && fills(m, s);
    const l = m[0] - s.x, r = m[1] - s.x, down = m[2] - s.top;
    if (kind === "nets") return down >= 0 && down < GROUND && r >= 4 && l <= W - 5 && (l <= 0 || r >= W - 1);
    return l <= 0 && r >= W - 1 && down >= 0 && down <= GROUND - RIDER;
  }

  // list: [{kind, m, known, on (selected), off (turned off in the selected scene)}, ...]
  function draw(cx, z, list) {
    cx.save();
    cx.setLineDash([]);
    cx.font = "bold 11px system-ui, sans-serif";
    const box = (kind, m) => rect(kind, m).map((v) => v * z);
    const label = (t, x, y, c) => {
      cx.fillStyle = "#000b"; cx.fillRect(x, y, cx.measureText(t).width + 6, 16);
      cx.fillStyle = c; cx.fillText(t, x + 3, y + 12);
    };
    // a map's own net is several boxes, overlapping: filled as one shape, with one label
    const nets = list.filter((d) => d.kind === "nets" && d.known), named = [];
    for (const off of [false, true]) {
      const shape = new Path2D();
      for (const d of nets) if (!!d.off === off) shape.rect(...box("nets", d.m));
      cx.fillStyle = COLOR[off ? "off" : "nets"] + "55"; cx.fill(shape);
    }
    for (const d of [...nets].sort((a, b) => a.m[2] - a.m[3] - b.m[2] + b.m[3] || a.m[0] - b.m[0])) {
      const [x, y, w, h] = box("nets", d.m);
      if (!named.some((n) => x < n.x + n.w && x + w > n.x && y < n.y + n.h && y + h > n.y)) label("Net", x, y - 17, COLOR[d.off ? "off" : "nets"]);
      named.push({ x, y, w, h });
    }
    for (const { kind, m, known, on, off } of list) {
      const [x, y, w, h] = box(kind, m), c = COLOR[off ? "off" : kind], line = kind === "lines";
      cx.lineWidth = on ? 3 : 2; cx.strokeStyle = c; cx.fillStyle = c + "44";
      if (line) {
        const yy = m[2] * z;
        cx.beginPath(); cx.moveTo(x, yy); cx.lineTo(x + w, yy); cx.stroke();
        cx.fillStyle = c; cx.fillRect(x - 3, yy - 3, 6, 6); cx.fillRect(x + w - 3, yy - 3, 6, 6);
      } else if (kind !== "nets" || !known) { cx.fillRect(x, y, w, h); cx.strokeRect(x, y, w, h); }
      else if (on) cx.strokeRect(x, y, w, h);
      if (kind !== "nets" || !known) label(name(kind, m) + (known ? "" : " (added)"), x, line ? m[2] * z - 22 : y - 17, c);
      if (on && !known && (line || kind === "nets")) {        // handles on its edges
        cx.fillStyle = "#fff"; cx.strokeStyle = "#000"; cx.lineWidth = 1;
        const my = line ? m[2] * z : y + h / 2, hs = [[x, my], [x + w, my]];
        if (!line) hs.push([x + w / 2, y + h], [x + w / 2, y]);
        for (const [hx, hy] of hs) { cx.fillRect(hx - 4, hy - 4, 8, 8); cx.strokeRect(hx - 3.5, hy - 3.5, 7, 7); }
      }
    }
    cx.restore();
  }

  return { GROUND, W, NET_DOOR, EXITS, KINDS, COLOR, name, isPipe, rect, usedIn, draw };
})();
