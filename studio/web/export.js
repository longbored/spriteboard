// The Live page's exports: a frame as an SVG, a run of frames as an animated GIF.
//
// Both are drawn from the panel's own frames (RGB, as the server sends them) in
// the Look picked under the panel: LEDs (round), pixels with gaps, or plain pixels.
// The GIF is drawn without smoothing, so its colors are exactly the frames' colors
// and black; it's written here (GIF89a, LZW), with no library. At ×1 both are the bare
// scene's pixels, whatever the Look.
(() => {
  const { w: W, h: H } = window.PANEL;

  // --- SVG --------------------------------------------------------------------------


  // Kept small: each color is written once, as one path of the fewest rectangles that
  // cover its LEDs (runs along a row, stacked down while the rows below match); black
  // is the background. The LEDs' shape (round, or squares with gaps) is one pattern
  // masking the whole picture, not a shape for each LED.
  function svg(rgb, look, scale) {
    if (scale === 1) look = "pixel";                // (one pixel an LED: no room for its shape)
    const at = (x, y) => { const i = (y * W + x) * 3; return (rgb[i] << 16) | (rgb[i + 1] << 8) | rgb[i + 2]; };
    const done = new Uint8Array(W * H), paths = new Map();
    for (let y = 0; y < H; y++) {
      for (let x = 0; x < W; x++) {
        const c = at(x, y);
        if (!c || done[y * W + x]) continue;      // black, or in a rectangle already
        let w = 1;
        while (x + w < W && !done[y * W + x + w] && at(x + w, y) === c) w++;
        let h = 1;
        const rowMatches = (yy) => { for (let k = 0; k < w; k++) if (done[yy * W + x + k] || at(x + k, yy) !== c) return false; return true; };
        while (y + h < H && rowMatches(y + h)) h++;
        for (let yy = y; yy < y + h; yy++) done.fill(1, yy * W + x, yy * W + x + w);
        const d = `M${x} ${y}h${w}v${h}h-${w}z`;
        paths.set(c, (paths.get(c) || "") + d);
      }
    }
    const fill = (c) => { const h6 = (c | 1 << 24).toString(16).slice(1);  // #rgb when it can be
      return "#" + (h6[0] === h6[1] && h6[2] === h6[3] && h6[4] === h6[5] ? h6[0] + h6[2] + h6[4] : h6); };
    const body = [...paths].map(([c, d]) => `<path fill="${fill(c)}" d="${d}"/>`).join("\n");
    let defs = "", open = "", close = "";
    if (look === "led" || look === "grid") {
      const gap = Math.max(1, Math.round(scale * 0.12)) / scale, g = +(gap / 2).toFixed(3), s = +(1 - gap).toFixed(3);
      const cell = look === "led" ? `<circle cx=".5" cy=".5" r=".42" fill="#fff"/>` : `<rect x="${g}" y="${g}" width="${s}" height="${s}" fill="#fff"/>`;
      defs = `<defs><pattern id="l" width="1" height="1" patternUnits="userSpaceOnUse">${cell}</pattern>` +
        `<mask id="m"><rect width="${W}" height="${H}" fill="url(#l)"/></mask></defs>\n`;
      open = `<g mask="url(#m)">\n`; close = "\n</g>";
    }
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${W * scale}" height="${H * scale}" viewBox="0 0 ${W} ${H}"` +
      `${look === "led" ? "" : ' shape-rendering="crispEdges"'}>\n${defs}<rect width="${W}" height="${H}"/>\n${open}${body}${close}\n</svg>\n`;
  }

  // --- drawing a frame big, as palette indexes ---------------------------------------

  // which pixels of an LED's square are lit: the same shapes as the panel's mask
  function cellMask(look, scale) {
    const m = new Uint8Array(scale * scale);
    const gap = Math.max(1, Math.round(scale * 0.12));
    for (let y = 0; y < scale; y++) {
      for (let x = 0; x < scale; x++) {
        let on = true;
        if (look === "led") {
          const dx = x + 0.5 - scale / 2, dy = y + 0.5 - scale / 2;
          on = dx * dx + dy * dy <= (scale * 0.42) ** 2;
        } else if (look === "grid") {
          on = x >= gap / 2 && x < scale - gap / 2 && y >= gap / 2 && y < scale - gap / 2;
        }
        m[y * scale + x] = on ? 1 : 0;
      }
    }
    return m;
  }

  // the colors of a run of frames: one table for them all if they fit in 256 (with black
  // first), else each frame its own; a frame with more than 256 is cut down to 3-3-2 bits
  function palettes(frames) {
    const key = (rgb, i) => (rgb[i] << 16) | (rgb[i + 1] << 8) | rgb[i + 2];
    const all = new Map([[0, 0]]);
    for (const f of frames) {
      for (let i = 0; i < f.length && all.size <= 256; i += 3) {
        const k = key(f, i);
        if (!all.has(k)) all.set(k, all.size);
      }
    }
    if (all.size <= 256) return { global: all, local: frames.map(() => null) };
    return {
      global: null,
      local: frames.map((f) => {
        const m = new Map([[0, 0]]);
        for (let i = 0; i < f.length; i += 3) {
          const k = key(f, i);
          if (!m.has(k)) m.set(k, m.size);
          if (m.size > 256) return null;
        }
        return m;
      }),
    };
  }

  const reduce = (k) => (k & 0xe0e0c0);           // 3-3-2 bits: at most 256 colors
  function reduced() {
    const m = new Map();
    for (let r = 0; r < 8; r++) for (let g = 0; g < 8; g++) for (let b = 0; b < 4; b++) m.set((r << 21) | (g << 13) | (b << 6), m.size);
    return m;
  }

  // the LEDs that differ between two frames, as [x0, y0, x1, y1] (inclusive), or null
  function changed(prev, rgb) {
    let x0 = W, y0 = H, x1 = -1, y1 = -1;
    for (let y = 0, i = 0; y < H; y++) {
      for (let x = 0; x < W; x++, i += 3) {
        if (rgb[i] !== prev[i] || rgb[i + 1] !== prev[i + 1] || rgb[i + 2] !== prev[i + 2]) {
          if (x < x0) x0 = x; if (x > x1) x1 = x;
          if (y < y0) y0 = y; y1 = y;
        }
      }
    }
    return x1 < 0 ? null : [x0, y0, x1, y1];
  }

  // a frame drawn big, as palette indexes, over the LEDs in rect [x0, y0, x1, y1]: with a
  // prev frame and a see-through index (trans >= 0), an LED that hasn't changed is left
  // see-through, so the frame before shows there
  function indexes(rgb, table, mask, scale, cut, rect, prev = null, trans = -1) {
    const [x0, y0, x1, y1] = rect;
    const w = (x1 - x0 + 1) * scale, h = (y1 - y0 + 1) * scale, out = new Uint8Array(w * h);
    const idx = new Int16Array(W * H);
    for (let p = 0, i = 0; p < W * H; p++, i += 3) {
      if (prev && trans >= 0 && rgb[i] === prev[i] && rgb[i + 1] === prev[i + 1] && rgb[i + 2] === prev[i + 2]) { idx[p] = -1; continue; }
      const k = (rgb[i] << 16) | (rgb[i + 1] << 8) | rgb[i + 2];
      idx[p] = table.get(cut ? reduce(k) : k);
    }
    const black = table.get(0);
    for (let Y = 0; Y < h; Y++) {
      const y = y0 + ((Y / scale) | 0), my = (Y % scale) * scale;
      for (let X = 0; X < w; X++) {
        const v = idx[y * W + x0 + ((X / scale) | 0)];
        out[Y * w + X] = v < 0 ? trans : mask[my + (X % scale)] ? v : black;
      }
    }
    return out;
  }

  // --- GIF ----------------------------------------------------------------------------

  class Bytes {
    constructor() { this.buf = new Uint8Array(1 << 16); this.n = 0; }
    byte(b) {
      if (this.n === this.buf.length) { const nb = new Uint8Array(this.buf.length * 2); nb.set(this.buf); this.buf = nb; }
      this.buf[this.n++] = b;
    }
    bytes(list) { for (const b of list) this.byte(b); }
    u16(v) { this.byte(v & 255); this.byte((v >> 8) & 255); }
    text(s) { for (const c of s) this.byte(c.charCodeAt(0)); }
    done() { return this.buf.subarray(0, this.n); }
  }

  function colorTable(out, table, bits) {
    const cols = new Array(1 << bits).fill(0);
    for (const [k, i] of table) cols[i] = k;
    for (const k of cols) out.bytes([(k >> 16) & 255, (k >> 8) & 255, k & 255]);
  }

  const bitsFor = (n) => Math.max(1, Math.ceil(Math.log2(Math.max(2, n))));

  // LZW, as GIF has it: variable code size from minCode + 1 up to 12 bits
  function lzw(out, pixels, minCode) {
    const clear = 1 << minCode, eoi = clear + 1;
    let size = minCode + 1, next = eoi + 1, dict = new Map();
    const block = [];
    let cur = 0, nbits = 0;
    const flush = () => { out.byte(block.length); out.bytes(block); block.length = 0; };
    const emit = (code) => {
      cur |= code << nbits; nbits += size;
      while (nbits >= 8) { block.push(cur & 255); cur >>>= 8; nbits -= 8; if (block.length === 255) flush(); }
    };
    out.byte(minCode);
    emit(clear);
    let prefix = pixels[0];
    for (let i = 1; i < pixels.length; i++) {
      const k = pixels[i], key = (prefix << 8) | k;
      const found = dict.get(key);
      if (found !== undefined) { prefix = found; continue; }
      emit(prefix);
      if (next === 4096) {
        emit(clear);
        dict = new Map(); size = minCode + 1; next = eoi + 1;
      } else {
        if (next >= 1 << size) size++;
        dict.set(key, next++);
      }
      prefix = k;
    }
    emit(prefix);
    emit(eoi);
    if (nbits > 0) block.push(cur & 255);
    if (block.length) flush();
    out.byte(0);
  }

  // frames: [rgb], at the panel's 20 a second. Each frame after the first stores only the
  // rectangle that changed, its unchanged LEDs see-through, and leaves the picture as it
  // is for the next (disposal 1), so it plays back exactly; a frame that changes nothing
  // just holds the one before longer. delta: false stores every frame whole (to compare).
  // onProgress(fraction) as it goes (it yields to the page now and then, so the page stays live).
  async function gif(frames, look, scale, onProgress = () => {}, { delta = true } = {}) {
    const w = W * scale, h = H * scale, mask = cellMask(scale === 1 ? "pixel" : look, scale);
    const kept = [];                                  // [{f, delay}], delay in 1/100 s
    for (let f = 0; f < frames.length; f++) {
      const last = kept[kept.length - 1];
      if (delta && last && !changed(frames[last.f], frames[f])) last.delay += 5;
      else kept.push({ f, delay: 5 });
    }
    const pal = palettes(kept.map((k) => frames[k.f]));
    const out = new Bytes();
    out.text("GIF89a");
    out.u16(w); out.u16(h);
    const gsize = pal.global ? pal.global.size : 0;
    const gtrans = pal.global && gsize < 256 ? gsize : -1;           // the see-through index: the slot after the colors
    const gbits = pal.global ? bitsFor(gsize + (gtrans >= 0 ? 1 : 0)) : 1;
    out.byte(pal.global ? 0xf0 | (gbits - 1) : 0x70);   // a global table or not; 8-bit color
    out.byte(0); out.byte(0);
    if (pal.global) colorTable(out, pal.global, gbits);
    out.bytes([0x21, 0xff, 11]); out.text("NETSCAPE2.0"); out.bytes([3, 1, 0, 0, 0]);   // loop forever
    let reducedTable = null;
    for (let n = 0; n < kept.length; n++) {
      const { f, delay } = kept[n], rgb = frames[f], prev = n && delta ? frames[kept[n - 1].f] : null;
      let table = pal.global || pal.local[n], cut = false;
      if (!table) { table = reducedTable ||= reduced(); cut = true; }
      const trans = !prev ? -1 : pal.global ? gtrans : table.size < 256 && !cut ? table.size : -1;
      const rect = prev ? changed(prev, rgb) : [0, 0, W - 1, H - 1];
      out.bytes([0x21, 0xf9, 4, (1 << 2) | (trans >= 0 ? 1 : 0)]); out.u16(delay); out.bytes([Math.max(trans, 0), 0]);
      out.byte(0x2c); out.u16(rect[0] * scale); out.u16(rect[1] * scale);
      out.u16((rect[2] - rect[0] + 1) * scale); out.u16((rect[3] - rect[1] + 1) * scale);
      let bits = gbits;
      if (pal.global) out.byte(0);
      else { bits = bitsFor(table.size + (trans >= 0 ? 1 : 0)); out.byte(0x80 | (bits - 1)); colorTable(out, table, bits); }
      lzw(out, indexes(rgb, table, mask, scale, cut, rect, prev, trans), Math.max(2, bits));
      onProgress((n + 1) / kept.length);
      if (n % 4 === 3) await new Promise((ok) => setTimeout(ok, 0));
    }
    out.byte(0x3b);
    return new Blob([out.done()], { type: "image/gif" });
  }

  function download(blob, name) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  }

  window.studioExport = { svg, gif, download };
})();
