// An SMW background as the scene build draws it (tools/smw.py: panel, tall_span, window), for the
// Scenes and Sheets tabs. A rule about where one goes or how it looks belongs in both files;
// tests/test_smw_background.py holds the two to the same answers.
(() => {
  // The TV screen (the game's camera) a tall place's background moves with
  const TV = [256, 224];
  const mod = (v, m) => ((v % m) + m) % m;

  // One frame of a background as a canvas, off its sheet (an image): what's "under" it (the Arches,
  // under their flames) shows through its placeholder, then `sky` does (null: left clear). A "half"
  // one is at half brightness, but not its sky.
  function panel(sheet, bg, frame, placeholder, sky) {
    const [x, y, w, h] = frame;
    const cut = (sx, sy) => {
      const c = document.createElement("canvas"); c.width = w; c.height = h;
      const cx = c.getContext("2d", { willReadFrequently: true });
      cx.drawImage(sheet, sx, sy, w, h, 0, 0, w, h);
      return [c, cx, cx.getImageData(0, 0, w, h)];
    };
    const [c, cx, image] = cut(x, y), d = image.data;
    const under = bg.under ? cut(bg.under[0], bg.under[1])[2].data : null;
    const [pr, pg, pb] = placeholder;
    const empty = (px, i) => px[i] === pr && px[i + 1] === pg && px[i + 2] === pb;
    for (let i = 0; i < d.length; i += 4) {
      if (under && empty(d, i)) for (let j = i; j < i + 3; j++) d[j] = under[j];
      if (!empty(d, i)) {
        if (bg.half) for (let j = i; j < i + 3; j++) d[j] >>= 1;
      } else if (sky) {
        [d[i], d[i + 1], d[i + 2], d[i + 3]] = [...sky, 255];
      } else d[i + 3] = 0;
    }
    cx.putImageData(image, 0, 0);
    return c;
  }

  // The span [y0, h] of a tall place (a map, or an area with its own background): taller than its
  // background, no wider, and not "bg_repeat"; else null. In one the background doesn't repeat down
  // but moves with the camera (parallax).
  function tallSpan(bg, w, y0, h, repeat) {
    const [, , bw, bh] = bg.frames[0];
    return h > bh && w <= bw && !repeat ? [y0, h] : null;
  }

  // The camera's top in a tall place, centered on map row cy but kept inside it...
  const camTop = ([y0, h], cy) => Math.max(y0, Math.min(y0 + h - TV[1], Math.round(cy - TV[1] / 2)));

  // ...and the background's row at the top of the screen then: the same share of the way down it as
  // the camera is down the place, or always its "row", if it stays put on the screen
  function camRow([y0, h], cam, bg) {
    if (bg.row !== undefined) return bg.row;
    const room = h - TV[1], bgRoom = bg.frames[0][3] - TV[1];
    return Math.max(0, Math.min(bgRoom, Math.floor((2 * (cam - y0) * bgRoom + room) / (2 * room))));
  }

  // Where a scene at map (x, top) sits on its background: [x, y] on the panel. bgY: the map row the
  // background starts at, where it isn't in a tall `span`; shift: the nudge.
  function place(bg, x, top, { span = null, shift = [0, 0], bgY = 0 } = {}) {
    const [, , w, h] = bg.frames[0];
    let row = top - bgY;
    if (span) {
      const cam = camTop(span, top + 16);
      row = camRow(span, cam, bg) + top - cam;
    }
    return [mod(x + shift[0], w), mod(row + shift[1], h)];
  }

  // The panel repeated over a box [x, y, w, h] of a canvas drawn at `z`, its point `at` in the box's
  // top left corner
  function tile(cx, img, at, [x, y, w, h], z = 1) {
    cx.save();
    cx.imageSmoothingEnabled = false;
    cx.beginPath(); cx.rect(x * z, y * z, w * z, h * z); cx.clip();
    for (let oy = y - mod(at[1], img.height); oy < y + h; oy += img.height)
      for (let ox = x - mod(at[0], img.width); ox < x + w; ox += img.width)
        cx.drawImage(img, ox * z, oy * z, img.width * z, img.height * z);
    cx.restore();
  }

  window.studioBackground = { TV, panel, tallSpan, camTop, camRow, place, tile };
})();
