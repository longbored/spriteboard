// The Live tab: plays the board's frames at its own pace.
//
// The server only draws frames when asked. We keep a short queue of them
// (about 0.4 s), top it up a batch at a time, and show them on our own clock:
// if the queue runs dry the picture waits rather than catching up, so it never
// plays fast. Every control bumps the server's "gen"; frames from an older gen
// are dropped, so a change shows at once.
(() => {
  const $ = (id) => document.getElementById(id);
  const { w: W, h: H } = window.PANEL, FPS = 20;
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
  let onLive = true;             // frames are only fetched while Live (or the home page's panel) is showing
  let tab = "home";
  let listGame = null;           // the game whose scenes the sidebar lists
  let curScene = null, curGame = null;
  const recent = [];             // the frames last shown, for a GIF of the last few seconds
  const RECENT_MAX = 10 * FPS;

  // --- drawing ----------------------------------------------------------------------

  const TEXT_H = 196;            // px the readout takes, at its 8 rows
  let size = localStorage.getItem("liveSize") || "text";   // "text", "panel", or px to an LED
  function fit() {
    // as big as shows whole, with the buttons under it, and the readout too with "text"; or as big
    // as was picked, if that's no wider than there's room for. What's left at the sides is black
    const wrap = canvas.parentElement, body = wrap.closest(".work-body");
    const across = wrap.clientWidth - 28;
    const down = Math.min(body.clientHeight, window.innerHeight) - 32 - 28 - (wrap.nextElementSibling.offsetHeight + 24)
      - (size === "text" ? TEXT_H : 0);
    scale = Math.max(4, Math.min(+size || Math.min(24, Math.floor(down / H)), Math.floor(across / W)));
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
    if (tab === "home") drawHome(frame);
    showInfo(frame.info);
    shown++;
    if (recent[recent.length - 1] !== frame) {
      recent.push(frame);
      if (recent.length > RECENT_MAX) recent.shift();
    }
  }

  // the home page's small panel: the same frames, as LEDs, a fixed size
  $("home-panel").height = $("home-panel").width * H / W;
  const homeCanvas = $("home-panel"), hctx = homeCanvas.getContext("2d");
  let homeMask = null;
  function drawHome(frame) {
    const k = homeCanvas.width / W;
    if (!homeMask) {
      homeMask = document.createElement("canvas");
      homeMask.width = homeCanvas.width; homeMask.height = homeCanvas.height;
      const c = homeMask.getContext("2d");
      c.fillStyle = "#000"; c.fillRect(0, 0, homeMask.width, homeMask.height);
      c.globalCompositeOperation = "destination-out";
      for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { c.beginPath(); c.arc((x + 0.5) * k, (y + 0.5) * k, k * 0.42, 0, Math.PI * 2); c.fill(); }
    }
    hctx.imageSmoothingEnabled = false;
    hctx.drawImage(small, 0, 0, homeCanvas.width, homeCanvas.height);
    hctx.drawImage(homeMask, 0, 0);
    const i = frame.info;
    $("home-now").textContent = i && i.scene !== null && state ? `Now: ${state.scenes[i.scene]}` : "";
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
    exportReady();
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
    showTour(i.tour);
    showReasons(i.tour, i.notes);
    if (i.scene !== curScene) showScene(i.scene, i.game);
  }

  // --- the sidebar: the games, then the picked one's scenes -----------------------------
  //
  // The same list as the Scenes tab's (scene-list.js): each world, every level in it with
  // how many scenes it has, and under the playing scene's level its scenes by x (a level of
  // several map images lists them, as the Sheets tab does, the playing one's scenes under it).
  // Only what has scenes is listed. A level or an image jumps to its first scene; a scene, to it.
  // The game picked is the studio's one choice (shared.js), kept from page to page; the list doesn't jump to another game by itself:
  // the bar's title takes it to the scene playing.

  function showScene(i, game) {
    if (curScene !== undefined && curScene !== null) recent.length = 0;   // (a GIF of the last seconds stays in one scene)
    curScene = i; curGame = game;
    $("lv-title").textContent = i === null ? "Live" : `${state.scenes[i]}  ·  ${i + 1} of ${state.scenes.length}`;
    $("lv-title").title = i === null ? "" : "Show it in the list";
    renderList();
    window.sceneList.reveal($("lv-scenes"));
  }

  // the list's entries: the server's, or (from a studio started before it sent them)
  // read back out of the labels, "SMB3 6-1, x=512 (ice)", by game only
  function sceneList() {
    if (state.scene_list) return state.scene_list;
    return state.scenes.map((label, i) => {
      const m = /^(.*), x=(-?\d+)(?: \((.*)\))?$/.exec(label) || [null, label, "?", ""];
      return { game: (state.scene_games || [])[i], world: "", level: m[1], x: m[2], tags: m[3] ? m[3].split(", ") : [] };
    });
  }
  const levelKey = (sc) => sc.stage || "level:" + sc.level;

  let listFirst = new Map();                     // level or image key -> its first scene (the list's last drawing)
  function setListGame(g) {
    listGame = g;
    window.studioShared.setGame(g);
    renderList();
  }

  function renderList() {
    if (!state) return;
    const games = state.all_games || [];
    if (!games.includes(listGame)) listGame = window.studioShared.game(curGame || state.games[0] || games[0]);
    $("lv-games").innerHTML = games.map((g) => {
      const n = (state.scene_games || []).filter((x) => x === g).length;
      const off = !state.games.includes(g);
      return `<button data-game="${g}" class="${g === listGame ? "on" : ""} ${off ? "off" : ""}"
        title="${off ? `${g} isn't in the mix` : `${g}: ${n} scenes`}">${g}</button>`;
    }).join("");
    if (!state.games.includes(listGame)) {
      $("lv-scenes").innerHTML = `<div class="lv-out">${listGame} isn't in the mix, so it has no scenes here.
        <button data-add="${listGame}">Add ${listGame} to the mix</button></div>`;
      return;
    }
    // this game's scenes by map image; the levels (the Games catalog's order, as the Sheets tab
    // lists them) that have any, each with its images that do; then the maps that are no
    // catalog level's, "Other maps", and any level that isn't a map of the Scenes tab's
    const all = sceneList(), byImage = new Map();
    all.forEach((sc, i) => { if (sc.game === listGame) { const k = levelKey(sc); if (!byImage.has(k)) byImage.set(k, []); byImage.get(k).push(i); } });
    const short = (name) => (name.startsWith(listGame + " ") ? name.slice(listGame.length + 1) : name);
    const tree = (state.stages || {})[listGame] || { levels: [], other: [] };
    const q = $("lv-filter").value.trim().toLowerCase();
    const sceneText = (i) => `x=${all[i].x} ${all[i].tags.join(" ")}`.toLowerCase();
    const levels = [], owner = new Map(), first = new Map();       // (owner: image -> its level's key)
    const keep = (hit, imgs) => !q || hit.toLowerCase().includes(q) || imgs.some((im) => im.label.toLowerCase().includes(q)
      || (byImage.get(im.key) || []).some((i) => sceneText(i).includes(q)));
    const add = (lv, images) => {
      const total = images.reduce((n, im) => n + im.count, 0);
      for (const im of images) { owner.set(im.key, lv.key); first.set(im.key, byImage.get(im.key)[0]); }
      first.set(lv.key, Math.min(...images.map((im) => first.get(im.key))));
      levels.push({ ...lv, count: total, images });
    };
    const known = new Set();
    for (const lv of tree.levels) {
      const images = lv.images.map((im) => ({ key: im.sheet, label: im.label, title: im.title, count: (byImage.get(im.sheet) || []).length }));
      images.forEach((im) => known.add(im.key));
      const here = images.filter((im) => im.count);
      const hit = `${lv.world} ${lv.name}`;
      if (here.length && keep(hit, here)) {
        const shownImages = !q || hit.toLowerCase().includes(q) ? here : here.filter((im) => keep("", [im]));
        add({ key: lv.id, world: lv.world, name: lv.name }, shownImages);
      }
    }
    // (a map of no level, and a level of mario.json that isn't a map here: a row of its own)
    const others = tree.other.map((im) => ({ key: im.sheet, name: im.label, title: im.title }));
    for (const [k, list] of byImage) if (!known.has(k) && !others.some((o) => o.key === k)) others.push({ key: k, name: short(all[list[0]].level) });
    for (const o of others) {
      const im = { key: o.key, label: o.name, title: o.title, count: (byImage.get(o.key) || []).length };
      if (im.count && keep(`Other maps ${o.name}`, [im])) add({ key: o.key, world: "Other maps", name: o.name, title: o.title }, [im]);
    }
    for (const lv of levels) if (lv.images.length < 2) delete lv.images;      // (one image: its scenes list under the level)
    listFirst = first;
    const cur = curScene === null || curScene === undefined ? null : all[curScene];
    const openImage = cur && cur.game === listGame ? levelKey(cur) : null;
    const open = openImage && owner.get(openImage);
    window.sceneList.render($("lv-scenes"), {
      levels,
      open,
      openImage,
      // (the tags the Scenes tab sets, as it shows them; night and indoor, which the board works out, are in the title)
      pieces: open ? (byImage.get(openImage) || []).map((i) => ({ key: String(i), x: all[i].x, title: state.scenes[i],
        tags: all[i].tags.filter((t) => t !== "night" && t !== "indoor").join(", ") })) : [],
      active: open ? String(curScene) : null,
      empty: q ? "Nothing matches." : "Nothing here.",
    });
  }

  $("lv-games").onclick = (ev) => {
    const b = ev.target.closest("button[data-game]");
    if (!b || b.dataset.game === listGame) return;
    setListGame(b.dataset.game);
    $("lv-scenes").closest(".side").scrollTop = 0;
    window.sceneList.reveal($("lv-scenes"));
  };
  $("lv-scenes").addEventListener("click", (ev) => {
    const add = ev.target.closest("button[data-add]");
    if (add) control({ action: "games", games: [...state.games, add.dataset.add] });
  });
  window.sceneList.listen($("lv-scenes"), {
    // (a level or an image jumps to its first scene)
    onLevel: (key) => { if (listFirst.has(key)) control({ action: "goto", scene: listFirst.get(key) }); },
    onImage: (key) => { if (listFirst.has(key)) control({ action: "goto", scene: listFirst.get(key) }); },
    onPiece: (i) => control({ action: "goto", scene: +i }),
  });
  $("lv-filter").oninput = renderList;
  // the bar's title: the list goes to the scene playing (its game, its level open)
  $("lv-title").onclick = () => { if (curGame) setListGame(curGame); window.sceneList.reveal($("lv-scenes")); };

  const escape = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  // --- controls ---------------------------------------------------------------------

  async function control(body) {
    const r = await fetch("/api/control", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    const data = await r.json();
    if (data.error) { console.warn(data.error); $("note").textContent = data.error; return; }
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
    $("home-lacking").hidden = !s.lacking;
    document.querySelector(".home-panel").hidden = !!s.lacking;
    if (s.lacking) {
      $("lacking-why").textContent = s.lacking;
      return;
    }
    if (scenesChanged) curScene = undefined;     // (marked again with the next frame)
    renderList();
    $("lv-mix").innerHTML = s.all_games.map((g) =>
      `<label><input type="checkbox" value="${g}" ${s.games.includes(g) ? "checked" : ""}> ${g}</label>`).join("");
    fillEnemies();
    $("note").textContent = s.note || "";
    showTour(s.tour);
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
  $("size").value = size;
  if (!$("size").value) $("size").value = size = "text";
  $("size").onchange = (e) => { size = e.target.value; localStorage.setItem("liveSize", size); fit(); };
  $("look").onchange = (e) => { look = e.target.value; mask = makeMask(); if (lastFrame) draw(lastFrame); };
  $("prev").onclick = () => control({ action: "next_scene", by: -1 });
  $("next").onclick = () => control({ action: "next_scene", by: 1 });
  $("leave").onclick = () => control({ action: "leave" });
  $("auto").onchange = (e) => control({ action: "auto", on: e.target.checked });
  $("lv-mix").onchange = () => {
    const games = [...$("lv-mix").querySelectorAll("input:checked")].map((i) => i.value);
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

  // --- the tour: every scene, or every enemy, in turn (studio/tour.py) ---
  //
  // The server runs it on the frames it draws, so its progress comes with each frame's
  // readout. When it's over we fetch its results once; the table stays until the next tour.

  let tourEnded = false, tourRunning = false, lastResults = null, reasonsKey = null;

  function showTour(t) {
    const running = !!t && !t.done;
    $("tour-stop").disabled = !running;
    $("tour-back").disabled = !running;
    $("tour-next").disabled = !running;
    if (running && !tourRunning) $("tour-table").hidden = true;      // a new tour: its results come at the end
    tourRunning = running;
    if (!t || !t.done) tourEnded = false;
    if (!t) { $("tour-progress").textContent = ""; return; }
    const flagged = `${t.flagged_so_far} flagged`;
    const unit = t.mode === "scenes" ? "scenes" : "enemies";
    $("tour-progress").textContent = t.done
      ? `${t.stopped ? `Stopped at ${t.i} of ${t.n}` : `Done: ${t.n} ${unit}`} · ${flagged}`
      : `${t.mode === "scenes" ? "Scene" : "Enemy"} ${t.i} of ${t.n}: ${t.label} · ${flagged}`;
    if (t.done && !tourEnded) { tourEnded = true; loadResults(); }
  }

  // what he decides, latest last: while a tour that keeps notes is running
  function showReasons(t, notes) {
    const box = $("reasons");
    box.hidden = !(t && t.notes && !t.done);
    if (box.hidden) return;
    const list = notes && notes.length ? notes : ["Nothing yet."];
    const key = list.join("\n");
    if (key === reasonsKey) return;
    reasonsKey = key;
    box.innerHTML = list.map((n) => `<li>${escape(n)}</li>`).join("");
  }

  // a result's cells, as the table and the copy show them
  const yesNo = (v) => (v === null || v === undefined ? "—" : v ? "yes" : "no");
  function resultCells(r) {
    return [r.item, r.scene || "—",
      r.kind ? yesNo(r.came_in) : "—",
      r.came_in ? yesNo(r.seen) : "—",
      String(r.touched),
      r.stuck || "no",
      `${r.lasted} s`,
      r.ended || "—",
      r.error || "—",
      r.flags.join("; ") || "—"];
  }
  const RESULT_HEAD = ["Item", "Scene", "Came in", "Seen", "Touched (frames)", "Stuck", "Lasted", "Ended", "Error", "Flagged"];

  async function loadResults() {
    try {
      renderResults(await (await fetch("/api/tour")).json());
    } catch (err) {
      $("tour-status").textContent = `Couldn't fetch them: ${err.message}`;
      $("tour-status").className = "status err";
    }
  }

  function renderResults(t) {
    lastResults = t;
    const box = $("tour-table");
    if (!t) {
      $("tour-status").textContent = "No tour yet.";
      $("tour-status").className = "status";
      return;
    }
    box.hidden = false;
    $("tour-status").textContent = "";
    $("tour-count").textContent = `${t.results.length} of ${t.n} ${t.mode === "scenes" ? "scenes" : "enemies"} · ${t.flagged_so_far} flagged`;
    $("tour-rows").innerHTML = t.results.map((r) => {
      // (red: an enemy that didn't come in, or came in and wasn't seen)
      const missed = [r.kind && r.came_in === false, r.kind && r.came_in && r.seen === false];
      const cells = resultCells(r).map((c, k) => `<td class="${k === 2 && missed[0] || k === 3 && missed[1] ? "no" : ""}">${escape(c)}</td>`);
      return `<tr class="${r.flagged ? "flag" : ""}">${cells.join("")}</tr>`;
    }).join("");
  }

  $("tour-mode").onchange = () => {
    const scenes = $("tour-mode").value === "scenes";
    $("tour-dwell").disabled = !scenes;
    $("tour-enemy").disabled = !scenes;
    $("tour-ways").disabled = scenes;
  };
  $("tour-mode").onchange();
  $("tour-start").onclick = () => {
    const scenes = $("tour-mode").value === "scenes";
    control({ action: "tour", mode: $("tour-mode").value, dwell: +$("tour-dwell").value,
      with_enemy: scenes && $("tour-enemy").checked, ways: !scenes && $("tour-ways").checked, audit: $("tour-audit").checked, notes: $("tour-notes").checked });
  };
  $("tour-stop").onclick = () => control({ action: "tour_stop" });
  $("tour-back").onclick = () => control({ action: "tour_step", by: -1 });
  $("tour-next").onclick = () => control({ action: "tour_step", by: 1 });
  $("tour-results").onclick = () => { $("tour-table").hidden = false; loadResults(); };
  $("tour-hide").onclick = () => { $("tour-table").hidden = true; };
  // the clipboard's API where the page may use it (https, or this machine); else a selected
  // field and the copy command, which still works over the network on plain http
  async function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      try { await navigator.clipboard.writeText(text); return true; } catch (err) { /* (the fallback below) */ }
    }
    const field = document.createElement("textarea");
    field.value = text;
    field.style.position = "fixed"; field.style.opacity = "0";
    document.body.appendChild(field);
    field.select();
    const ok = document.execCommand("copy");
    field.remove();
    return ok;
  }

  $("tour-copy").onclick = async () => {
    if (!lastResults) return;
    const lines = [RESULT_HEAD.join("\t"), ...lastResults.results.map((r) => resultCells(r).join("\t"))];
    const ok = await copyText(lines.join("\n"));
    $("tour-status").textContent = ok ? `Copied ${lastResults.results.length} rows` : "Couldn't copy: the browser said no";
    $("tour-status").className = ok ? "status ok" : "status err";
  };

  async function refresh() { applyState(await (await fetch("/api/state")).json()); }

  document.addEventListener("keydown", (e) => {
    if (tab !== "live" || e.target.matches("input, select, textarea")) return;
    if (e.key === " ") { e.preventDefault(); setPlaying(!playing); }
    else if (e.key === "ArrowRight") { e.preventDefault(); stepOne(); }
    else if (e.key === "n") control({ action: "next_scene", by: 1 });
    else if (e.key === "b") control({ action: "next_scene", by: -1 });
  });

  // --- export: this frame as an SVG, or a few seconds as a GIF, while paused ------------

  const busy = { on: false };
  function exportReady() {
    const ok = !playing && !!lastFrame && !busy.on;
    $("ex-svg").disabled = !ok;
    $("ex-gif").disabled = !ok;
    $("ex-why").textContent = busy.on ? "Making the GIF…" : playing ? "Pause to export this moment."
      : +$("ex-scale").value === 1 ? "This moment, one pixel for each LED."
      : "This moment, drawn in the Look picked under the panel.";
    const k = +$("ex-scale").value;
    $("ex-size").textContent = k === 1 ? `${W} × ${H} px, plain pixels` : `${W * k} × ${H * k} px`;
  }
  $("ex-scale").onchange = exportReady;

  function fileName(ext) {
    const i = lastFrame && lastFrame.info;
    const where = i && i.scene !== null && state.scenes[i.scene] ? state.scenes[i.scene].replace(/\s*\(.*\)$/, "") : "live";
    const slug = where.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    return `${slug}-frame${i ? i.frame : 0}.${ext}`;
  }

  function exStatus(text, cls = "") { $("ex-status").textContent = text; $("ex-status").className = "status " + cls; }

  $("ex-svg").onclick = () => {
    if (!lastFrame) return;
    const name = fileName("svg");
    window.studioExport.download(new Blob([window.studioExport.svg(lastFrame.rgb, look, +$("ex-scale").value)], { type: "image/svg+xml" }), name);
    exStatus(`Saved ${name}`, "ok");
  };

  // from here on: the frames still queued, then more from the board (the panel ends that
  // much further on, as if it had played); the last seconds: the ones just shown
  async function framesFrom(from, n) {
    if (from === "last") return recent.slice(-n);
    const out = [lastFrame];
    while (queue.length && out.length < n) out.push(queue.shift());
    const atGen = gen;
    while (out.length < n) {
      inFlight = true;
      let data;
      try { data = await (await fetch(`/api/frames?n=${Math.min(40, n - out.length)}&skip=1`)).json(); }
      finally { inFlight = false; }
      if (data.gen !== atGen || gen !== atGen) throw new Error("the scene changed while it was being made");
      out.push(...data.frames.map((f) => ({ rgb: decode(f.px), info: f.info })));
      setProgress(0.3 * out.length / n);
    }
    return out;
  }

  function setProgress(f) {
    $("ex-progress").hidden = f === null;
    if (f !== null) $("ex-progress").firstElementChild.style.width = `${Math.round(f * 100)}%`;
  }

  $("ex-gif").onclick = async () => {
    if (!lastFrame || playing || busy.on) return;
    const seconds = +$("ex-len").value, from = $("ex-from").value, k = +$("ex-scale").value;
    const name = fileName("gif");
    busy.on = true; exportReady(); exStatus(""); setProgress(0);
    try {
      const frames = await framesFrom(from, seconds * FPS);
      if (from === "next") draw(frames[frames.length - 1]);   // where the board is now
      const blob = await window.studioExport.gif(frames.map((f) => f.rgb), look, k,
        (p) => setProgress(from === "next" ? 0.3 + 0.7 * p : p));
      window.studioExport.download(blob, name);
      exStatus(`Saved ${name}: ${frames.length} frames, ${(frames.length / FPS).toFixed(1)} s, ${Math.round(blob.size / 1024)} KB`
        + (from === "last" && frames.length < seconds * FPS ? " (all that was shown)" : ""), "ok");
    } catch (err) {
      exStatus(`Couldn't make it: ${err.message}`, "err");
    } finally {
      busy.on = false; setProgress(null); exportReady();
    }
  };
  window.addEventListener("resize", fit);

  // --- tabs -------------------------------------------------------------------------

  const TABS = ["home", "live", "scenes", "sprites", "sheets", "games", "moves", "settings"];
  function showTab() {
    tab = TABS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "home";
    document.querySelectorAll(".view").forEach((v) => { v.hidden = v.id !== tab; });
    document.querySelectorAll("header .tab").forEach((a) => a.classList.toggle("on", a.hash === "#" + tab));
    document.title = tab === "home" ? "Sprite Board Studio" : `${tab[0].toUpperCase() + tab.slice(1)} · Sprite Board Studio`;
    const wasLive = onLive;
    onLive = tab === "live" || tab === "home";
    if (tab === "scenes" && !$("picker").src) $("picker").src = "scenes/";
    if (tab === "live" && state && window.studioShared.game(listGame) !== listGame) {   // picked on another page
      listGame = window.studioShared.game(listGame);
      renderList();
    }
    if (onLive) {
      fit();
      if (!wasLive) control({ action: "reload" });   // pick up what the picker saved or built
    }
  }
  window.addEventListener("hashchange", showTab);

  // for the other tabs: the Sprites tab sends what it's working on into Live
  window.studio = { control, go: (tab) => { location.hash = "#" + tab; } };

  refresh().then(() => { showTab(); fit(); tick(); exportReady(); });
})();
