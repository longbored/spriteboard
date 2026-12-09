// The Live tab: plays the board's frames at its own pace.
//
// The server only draws frames when asked. We keep a short queue of them
// (about 0.4 s), top it up a batch at a time, and show them on our own clock:
// if the queue runs dry the picture waits rather than catching up, so it never
// plays fast. Every control bumps the server's "gen"; frames from an older gen
// are dropped, so a change shows at once.
(() => {
  const $ = (id) => document.getElementById(id);
  const W = 64, H = 32, FPS = 20;
  const QUEUE_SECONDS = 0.4, BATCH = 8;

  const canvas = $("panel");
  const ctx = canvas.getContext("2d");
  const small = document.createElement("canvas");
  small.width = W; small.height = H;
  const sctx = small.getContext("2d");
  const pixels = sctx.createImageData(W, H);

  let gen = -1, queue = [], inFlight = false;
  let playing = true, speed = 1, look = "led", scale = 12;
  let mask = null, lastTick = null, owed = 0;
  let shown = 0, shownSince = performance.now();
  let state = null;
  let onLive = true;             // frames are only fetched while the Live tab is showing

  // --- drawing ----------------------------------------------------------------------

  function fit() {
    const room = canvas.parentElement.clientWidth - 28;
    scale = Math.max(4, Math.min(24, Math.floor(room / W)));
    canvas.width = W * scale; canvas.height = H * scale;
    mask = makeMask();
    if (lastFrame) draw(lastFrame);
  }

  function makeMask() {
    if (look === "pixel") return null;
    const m = document.createElement("canvas");
    m.width = canvas.width; m.height = canvas.height;
    const c = m.getContext("2d");
    c.fillStyle = "#000";
    c.fillRect(0, 0, m.width, m.height);
    c.globalCompositeOperation = "destination-out";
    const gap = Math.max(1, Math.round(scale * 0.12));
    for (let y = 0; y < H; y++) {
      for (let x = 0; x < W; x++) {
        if (look === "led") {
          c.beginPath();
          c.arc((x + 0.5) * scale, (y + 0.5) * scale, scale * 0.42, 0, Math.PI * 2);
          c.fill();
        } else {
          c.fillRect(x * scale + gap / 2, y * scale + gap / 2, scale - gap, scale - gap);
        }
      }
    }
    return m;
  }

  let lastFrame = null;
  function draw(frame) {
    lastFrame = frame;
    const src = frame.rgb, dst = pixels.data;
    for (let i = 0, j = 0; i < src.length; i += 3, j += 4) {
      dst[j] = src[i]; dst[j + 1] = src[i + 1]; dst[j + 2] = src[i + 2]; dst[j + 3] = 255;
    }
    sctx.putImageData(pixels, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(small, 0, 0, canvas.width, canvas.height);
    if (mask) ctx.drawImage(mask, 0, 0);
    showInfo(frame.info);
    shown++;
  }

  function decode(b64) {
    const bin = atob(b64), out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  // --- the frame queue --------------------------------------------------------------

  // At ×2 and up the server runs that many game steps per frame it sends, so we still
  // show 20 a second; below ×1 we show them more slowly.
  const skip = () => Math.max(1, Math.round(speed));
  const interval = () => 1000 / (FPS * Math.min(speed, 1));

  async function fetchFrames(n) {
    inFlight = true;
    try {
      const r = await fetch(`/api/frames?n=${n}&skip=${skip()}`);
      const data = await r.json();
      if (data.gen !== gen) return [];           // drawn before the last change
      return data.frames.map((f) => ({ rgb: decode(f.px), info: f.info }));
    } catch (err) {
      console.warn("frames:", err);
      await new Promise((ok) => setTimeout(ok, 1000));
      return [];
    } finally {
      inFlight = false;
    }
  }

  async function topUp() {
    if (!playing || inFlight || !onLive || !state || state.lacking) return;
    const want = Math.ceil(QUEUE_SECONDS * 1000 / interval());
    if (queue.length >= want) return;
    const atGen = gen;
    const frames = await fetchFrames(BATCH);
    if (atGen === gen) queue.push(...frames);
  }

  // A plain timer rather than requestAnimationFrame, which a hidden or background pane
  // slows to a crawl. After a stall we show at most one extra frame to catch up: the
  // picture can run slow, never fast.
  function tick() {
    const t = performance.now();
    const iv = interval();
    if (playing && lastTick !== null) owed = Math.min(owed + (t - lastTick), 2 * iv);
    lastTick = t;
    if (owed >= iv) {
      if (queue.length) {
        draw(queue.shift());
        owed -= iv;
      } else {
        owed = iv;                               // waiting on the server: hold, don't rush after
      }
    }
    topUp();
    if (t - shownSince > 1000) {
      $("fps").textContent = playing ? `${(shown * 1000 / (t - shownSince)).toFixed(1)} fps shown` : "paused";
      shown = 0; shownSince = t;
    }
    setTimeout(tick, Math.max(4, Math.min(iv - owed, iv) / 2));
  }

  async function stepOne() {
    if (playing) setPlaying(false);
    if (queue.length) return draw(queue.shift());
    if (inFlight) return;
    const atGen = gen;
    inFlight = true;
    try {
      const data = await (await fetch("/api/frames?n=1&skip=1")).json();
      if (data.gen === atGen && atGen === gen) draw({ rgb: decode(data.frames[0].px), info: data.frames[0].info });
    } finally { inFlight = false; }
  }

  function setPlaying(on) {
    playing = on;
    $("play").textContent = on ? "⏸" : "▶";
  }

  // --- the readout ------------------------------------------------------------------

  function showInfo(i) {
    if (!state) return;
    const rows = [
      ["Scene", i.scene === null ? "—" : `${i.scene + 1} of ${state.scenes.length}: ${state.scenes[i.scene]}`],
      ["Game", i.game],
      ["Time", `${i.time}  (panel shows ${i.shown})`],
      ["Next minute", `${i.to_minute.toFixed(1)} s`],
      ["Hero", `${i.hero || "?"}: ${i.hero_state}`],
      ["Enemy", i.enemy ? `${i.enemy}: ${i.enemy_state}` : "—"],
      ["On scene", `${i.on_scene.toFixed(0)} s  (moves on after ${i.leaves_after} s)`],
    ];
    if (i.floor) rows.push(["Floor", i.floor]);
    $("readout").innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${escape(v)}</dd>`).join("");
    const sel = $("scene");
    if (i.scene !== null && document.activeElement !== sel && sel.value !== String(i.scene)) sel.value = i.scene;
  }

  const escape = (s) => String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]);

  // --- controls ---------------------------------------------------------------------

  async function control(body) {
    const r = await fetch("/api/control", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    const data = await r.json();
    if (data.error) { console.warn(data.error); return; }
    if (data.changed === false && data.gen === gen) return;   // (a reload with nothing new, and nothing missed)
    applyState(data);
    if (!playing) stepOne();                     // show the change even while paused
  }

  function applyState(s) {
    const scenesChanged = !state || state.scenes.join("\n") !== s.scenes.join("\n");
    state = s;
    gen = s.gen;
    queue = [];
    // not enough sheets for a scene yet: say so, and where to say which file is which
    $("lacking").hidden = !s.lacking;
    $("live").classList.toggle("lacking", !!s.lacking);
    if (s.lacking) {
      $("lacking-why").textContent = s.lacking;
      return;
    }
    if (scenesChanged) {
      // by game (the server sorts them by game, then level, then x)
      let html = "", game = null;
      s.scenes.forEach((l, i) => {
        const g = (s.scene_games || [])[i];
        if (g !== game) { html += `${game === null ? "" : "</optgroup>"}<optgroup label="${escape(g || "")}">`; game = g; }
        html += `<option value="${i}">${escape(l)}</option>`;
      });
      $("scene").innerHTML = html + (game === null ? "" : "</optgroup>");
    }
    $("games").innerHTML = s.all_games.map((g) =>
      `<label><input type="checkbox" value="${g}" ${s.games.includes(g) ? "checked" : ""}> ${g}</label>`).join("");
    fillEnemies();
    $("note").textContent = s.note || "";
    $("auto").checked = s.auto;
    $("time").value = s.time;
    $("clock-rate").value = String(s.clock_rate);
  }

  // everything the Sprites tab has: this level's mix first, then every enemy by game,
  // then the characters (one walks the scene in place of the hero)
  function fillEnemies() {
    const was = $("enemy").value;
    const opt = (k, label = k) => `<option value="${escape(k)}">${escape(label)}</option>`;
    const group = (label, items) => (items.length ? `<optgroup label="${escape(label)}">${items.join("")}</optgroup>` : "");
    const byGame = {};
    for (const k of state.all_enemies) (byGame[k.split("_")[0].toUpperCase()] ||= []).push(k);
    let html = group("This level", state.enemies.map((k) => opt(k === "oneup" ? "oneup" : k, k === "oneup" ? "1-up" : k)));
    for (const g of Object.keys(byGame)) html += group(`${g} enemies`, byGame[g].map((k) => opt(k)));
    html += group("Characters", (state.characters || []).map((k) => opt(`hero:${k}`, k)));
    $("enemy").innerHTML = html;
    if ([...$("enemy").options].some((o) => o.value === was)) $("enemy").value = was;
  }

  $("play").onclick = () => setPlaying(!playing);
  $("step").onclick = stepOne;
  $("speed").onchange = (e) => { speed = +e.target.value; queue = []; };
  $("look").onchange = (e) => { look = e.target.value; mask = makeMask(); if (lastFrame) draw(lastFrame); };
  $("prev").onclick = () => control({ action: "next_scene", by: -1 });
  $("next").onclick = () => control({ action: "next_scene", by: 1 });
  $("scene").onchange = (e) => control({ action: "goto", scene: +e.target.value });
  $("leave").onclick = () => control({ action: "leave" });
  $("auto").onchange = (e) => control({ action: "auto", on: e.target.checked });
  $("games").onchange = () => {
    const games = [...$("games").querySelectorAll("input:checked")].map((i) => i.value);
    if (games.length) control({ action: "games", games });
    else applyState(state);                      // (at least one)
  };
  $("spawn").onclick = () => {
    const v = $("enemy").value;
    if (v.startsWith("hero:")) control({ action: "hero", name: v.slice(5) });
    else control({ action: "spawn", kind: v });
  };
  $("set-time").onclick = () => control({ action: "time", time: $("time").value });
  $("now").onclick = () => control({ action: "time", now: true });
  $("clock-rate").onchange = (e) => control({ action: "clock_rate", rate: +e.target.value });

  async function refresh() { applyState(await (await fetch("/api/state")).json()); }

  document.addEventListener("keydown", (e) => {
    if (!onLive || e.target.matches("input, select, textarea")) return;
    if (e.key === " ") { e.preventDefault(); setPlaying(!playing); }
    else if (e.key === "ArrowRight") { e.preventDefault(); stepOne(); }
    else if (e.key === "n") control({ action: "next_scene", by: 1 });
    else if (e.key === "b") control({ action: "next_scene", by: -1 });
  });
  window.addEventListener("resize", fit);

  // --- tabs -------------------------------------------------------------------------

  function showTab() {
    const tab = ["live", "scenes", "sprites", "sheets", "games"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "live";
    document.querySelectorAll(".view").forEach((v) => { v.hidden = v.id !== tab; });
    document.querySelectorAll("nav .tab").forEach((a) => a.classList.toggle("on", a.hash === "#" + tab));
    const wasLive = onLive;
    onLive = tab === "live";
    if (tab === "scenes" && !$("picker").src) $("picker").src = "scenes/";
    if (onLive) {
      fit();
      if (!wasLive) control({ action: "reload" });   // pick up what the picker saved or built
    }
  }
  window.addEventListener("hashchange", showTab);

  // for the other tabs: the Sprites tab sends what it's working on into Live
  window.studio = { control, go: (tab) => { location.hash = "#" + tab; } };

  refresh().then(() => { showTab(); fit(); tick(); });
})();
