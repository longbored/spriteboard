// The Settings page (the gear): the board's settings (its config file), where it runs
// (.env), and deploying to the Pi or restarting the service, depending on where the
// studio runs. The server says whether this browser may change anything, and why.
(function () {
  const $ = (id) => document.getElementById(id);
  const MODES = { dev: "on your computer", pi: "on the Pi" };
  const LABELS = { SPRITEBOARD_MODE: "Mode", PI_HOST: "Pi host", PI_USER: "Pi user", PI_PATH: "Folder on the Pi",
                   PI_SSH_HOST_KEY_ALIAS: "Host key alias", SERVICE_NAME: "Service", DEPLOY_EXCLUDE: "Also leave out",
                   DEPLOY_AFTER: "After copying, run", STUDIO_TOKEN: "Studio token" };
  let S = null;            // the server's settings
  let busy = false;

  const el = (tag, { dataset, ...props } = {}, kids = []) => {
    const e = Object.assign(document.createElement(tag), props);
    Object.assign(e.dataset, dataset || {});
    for (const k of [].concat(kids)) e.append(k);
    return e;
  };
  const status = (id, text, kind) => { const s = $(id); s.textContent = text || ""; s.className = "status" + (kind ? " " + kind : ""); };
  const chip = (id, text, kind) => { const c = $(id); c.textContent = text; c.className = "st-chip" + (kind ? " " + kind : ""); c.title = text; };

  async function api(path, body) {
    const opts = body === undefined ? {} : {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Studio-Request": "1",
                 "X-Studio-Token": sessionStorage.getItem("studioToken") || "" },
      body: JSON.stringify(body),
    };
    const r = await fetch(path, opts);
    const out = await r.json().catch(() => ({ ok: false, error: `the studio answered ${r.status}` }));
    if (!r.ok && out.ok === undefined) out.ok = false;
    if (r.status === 404 && !out.error) out.error = "this studio is older than the page: restart it";
    return out;
  }

  async function waitForPanel() {
    const scale = +$("st-scale").value || 1, [w, h] = displaySize();
    for (let i = 0; i < 40; i++) {
      await new Promise((ok) => setTimeout(ok, 150));
      try {
        const text = await (await fetch("/panel.js", { cache: "no-store" })).text();
        const now = JSON.parse(text.replace(/^window\.PANEL = /, "").replace(/;\s*$/, ""));
        if (now.display[0] === w && now.display[1] === h && now.scale === scale) return true;
        if (now.restarting) i = 0;                           // (once a deploy or build is done: however long that takes)
      } catch (e) { /* studio is restarting */ }
    }
    return false;
  }

  async function load() {
    const out = await api("/api/settings");
    if (out.error || out.can === undefined) {
      chip("st-access", out.error || "The studio has no Settings yet: restart it.", "err");
      return;
    }
    S = out;
    render();
  }

  // --- what's set ----------------------------------------------------------------------

  function render(saved) {
    chip("st-where", `Studio ${MODES[S.mode]}` + (S.set_mode === "auto" ? " (found by itself)" : " (set in .env)") +
         (S.mock ? " · commands not run" : ""), S.mock ? "warn" : "");
    chip("st-access", S.can ? `You can change these: ${S.why}.` : `Read only: ${S.why}.`, S.can ? "ok" : "err");
    $("st-token-row").hidden = S.where !== "lan" || !S.token_set;
    for (const id of ["st-board", "st-env", "st-run"]) $(id).classList.toggle("st-locked", !S.can);
    $("st-config-file").textContent = S.config_file + (S.config_exists ? "" : " (made when saved)");
    $("st-env-file").textContent = S.env_file + (S.env_exists ? "" : " (made when saved)");

    // Saving one form must not throw away edits in the other.
    if (saved !== "env") renderBoard();
    if (saved !== "board") renderEnv();
    renderRun();
  }

  function renderBoard() {
    const b = S.board, c = S.choices;
    $("st-tzs").replaceChildren(...c.timezones.map((z) => el("option", { value: z })));
    $("st-tz").value = b.timezone;
    const dark = b.dark.length === 2;
    $("st-dark-on").checked = dark;
    $("st-dark-from").value = dark ? b.dark[0] : "23:00";
    $("st-dark-to").value = dark ? b.dark[1] : "06:30";
    $("st-clock-hours").value = b.clock_hours;
    $("st-clock-delay").value = b.clock_max_delay;
    $("st-games").replaceChildren(...c.games.map((g) => el("label", {}, [el("input", { type: "checkbox", value: g, checked: b.games.includes(g) }), g])));
    const cast = c.characters.length ? c.characters : b.cast;
    $("st-cast").replaceChildren(...(cast.length ? cast.map((n) => el("label", {}, [
      el("input", { type: "checkbox", value: n, checked: b.cast.length ? b.cast.includes(n) : true }),
      n.replace(/^smb1_/, "")[0].toUpperCase() + n.replace(/^smb1_/, "").slice(1)])) : [el("span", { className: "small", textContent: "no characters.json" })]));
    $("st-sprites").value = b.sprites_dir;
    $("st-add-marks").checked = b.add_marks;
    $("st-scene-sizes").checked = b.scene_sizes;
    $("st-chaos").checked = b.chaos;
    $("st-cols").value = b.cols; $("st-rows").value = b.rows;
    $("st-chain").value = b.chain_length; $("st-parallel").value = b.parallel;
    $("st-mapper").value = b.pixel_mapper; $("st-scale").value = b.scale;
    showFit();
    $("st-gpio").replaceChildren(...c.gpio_mappings.map((k) => el("option", { value: k, textContent: k })));
    $("st-gpio").value = b.gpio_mapping;
    $("st-slow").value = b.gpio_slowdown;
    $("st-bright").value = b.brightness;
    $("st-bright-n").textContent = b.brightness + "%";
  }

  function renderEnv() {
    // (on the Pi, where the Pi is doesn't matter: those stay in the file as they are)
    const fields = S.env.filter((f) => f.known && !(S.mode === "pi" && /^(PI|DEPLOY)_/.test(f.key))).map((f) => {
      let input;
      if (f.key === "SPRITEBOARD_MODE") {
        input = el("select", { name: f.key }, ["auto", "dev", "pi"].map((m) => el("option", { value: m,
          textContent: m === "auto" ? `auto (this is ${S.detected === "pi" ? "a Pi" : "not a Pi"})` : m === "dev" ? "dev: deploys to a Pi" : "pi: runs the board here" })));
        input.value = f.value || "auto";
      } else if (f.secret) {
        input = el("div", { className: "st-secret" }, [
          el("input", { type: "password", name: f.key, autocomplete: "new-password", placeholder: f.set ? "set (type to change)" : "not set" }),
          ...(f.set ? [el("label", { className: "small" }, [el("input", { type: "checkbox", name: "clear:" + f.key }), "unset"])] : []),
        ]);
      } else {
        input = el("input", { name: f.key, value: f.value, placeholder: f.default || "", spellcheck: false,
                              readOnly: f.key === "DEPLOY_AFTER" && S.where !== "local" });
      }
      return el("div", { className: "st-field", dataset: { key: f.key } }, [
        el("label", { textContent: LABELS[f.key] || f.key, title: f.key, htmlFor: `env-${f.key}` }), input,
        el("span", { className: "small", textContent: f.what })]);
    });
    $("st-env-fields").replaceChildren(...fields);
    for (const input of $("st-env-fields").querySelectorAll("[name]")) input.id = `env-${input.name}`;
    const other = S.env.filter((f) => !f.known);
    $("st-env-other").replaceChildren(...(other.length ? [el("p", { className: "small", textContent:
      "Also in it, kept as they are: " + other.map((f) => f.key + (f.secret ? " (secret)" : "")).join(", ") })] : []));
  }

  function renderRun() {
    const env = Object.fromEntries(S.env.map((f) => [f.key, f.value]));
    const svc = env.SERVICE_NAME || "spriteboard";
    $("st-run-dev").hidden = S.mode !== "dev";
    $("st-run-pi").hidden = S.mode !== "pi";
    $("st-svc").textContent = svc;
    if (S.mode === "dev") {
      $("st-run-title").textContent = "Deploy to the Pi";
      const at = env.PI_HOST ? `${env.PI_USER || "?"}@${env.PI_HOST}:${env.PI_PATH || "spriteboard"}` : null;
      $("st-run-what").textContent = at
        ? `Copies this folder to ${at} with rsync (not the .venv, .git, this .env, your config.json, the full level maps or the sheets the board doesn't use` +
          (env.DEPLOY_EXCLUDE ? `, nor ${env.DEPLOY_EXCLUDE}` : "") + ")" +
          (env.DEPLOY_AFTER ? `, runs ${env.DEPLOY_AFTER} in its folder there` : "") +
          `, then restarts ${svc} there over ssh. The dry run lists what would change and copies and runs nothing.`
        : "Say where the Pi is (host and user) under Where it runs first.";
      for (const id of ["st-dry", "st-deploy", "st-restart-remote", "st-status-remote"]) $(id).disabled = !at || busy;
    } else {
      $("st-run-title").textContent = "The board's service";
      $("st-run-what").textContent = `Restarts ${svc} on this Pi (sudo -n systemctl restart ${svc}: see docs/SETUP.md for the sudoers line that allows just that), so it reads its settings again.`;
      for (const id of ["st-restart", "st-status"]) $(id).disabled = busy;
    }
  }

  // the whole display's size, and how the scene fits it (as spriteboard/panel.py has it)
  function displaySize() {
    const n = (id) => Math.round(+$(id).value) || 0;
    const cols = n("st-cols"), rows = n("st-rows"), chain = n("st-chain");
    let w = cols * chain, h = rows * n("st-parallel");
    for (const m of $("st-mapper").value.split(";")) {
      const [name, arg] = m.trim().toLowerCase().split(":");
      if (name === "u-mapper") [w, h] = [Math.floor(w / 2), h * 2];
      else if (name === "v-mapper") [w, h] = [cols, rows * chain];
      else if (name === "rotate" && ["90", "270", "-90"].includes((arg || "").trim())) [w, h] = [h, w];
    }
    return [w, h];
  }
  function showFit() {
    const [w, h] = displaySize();
    const scale = +$("st-scale").value, sides = [32, 64, 96, 128], now = window.PANEL;
    const sized = w >= 64 && sides.includes(w) && sides.includes(h), fits = sized && w >= 64 * scale && h >= 32 * scale;
    const [sw, sh] = [Math.min(64, w / scale), Math.min(64, h / scale)];
    const resize = now.display[0] !== w || now.display[1] !== h || now.scale !== scale;
    $("st-fit").textContent = `${w} × ${h} LEDs in all` + (
      !sized ? (w === 32 && sides.includes(h) ? ": too narrow. A scene is at least 64 across." : ": each side has to be 32, 64, 96 or 128.")
      : !fits ? `: too small for pixels of ${scale} × ${scale} LEDs. That takes ${64 * scale} × ${32 * scale}.`
      : `. The scene is ${sw} × ${sh}, ${sw / 16} × ${sh / 16} blocks` + (scale > 1 ? `, each of its pixels ${scale} × ${scale} LEDs` : "") +
        (sw * scale < w || sh * scale < h ? ", with black round it" : "") + "." +
        (resize
          ? ` This studio is showing ${now.display[0]} × ${now.display[1]}${now.scale > 1 ? ` at ${now.scale} × ${now.scale}` : ""}: saving restarts it at the new size.` : ""));
    $("st-fit").classList.toggle("dirty", !fits);
    return resize;
  }
  for (const id of ["st-cols", "st-rows", "st-chain", "st-parallel", "st-mapper", "st-scale"]) $(id).addEventListener("input", showFit);

  // --- saving ----------------------------------------------------------------------------

  $("st-bright").addEventListener("input", () => { $("st-bright-n").textContent = $("st-bright").value + "%"; });

  $("st-board").addEventListener("submit", async (e) => {
    e.preventDefault();
    const checked = (id) => [...$(id).querySelectorAll("input:checked")].map((i) => i.value);
    const board = {
      timezone: $("st-tz").value.trim(), sprites_dir: $("st-sprites").value.trim(),
      games: checked("st-games"), cast: checked("st-cast"), chaos: $("st-chaos").checked,
      clock_hours: +$("st-clock-hours").value, add_marks: $("st-add-marks").checked,
      scene_sizes: $("st-scene-sizes").checked,
      clock_max_delay: +$("st-clock-delay").value,
      dark: $("st-dark-on").checked ? [$("st-dark-from").value, $("st-dark-to").value] : [],
      gpio_mapping: $("st-gpio").value, gpio_slowdown: +$("st-slow").value, brightness: +$("st-bright").value,
      cols: +$("st-cols").value, rows: +$("st-rows").value, chain_length: +$("st-chain").value,
      parallel: +$("st-parallel").value, pixel_mapper: $("st-mapper").value.trim(), scale: +$("st-scale").value,
    };
    if (S.choices.timezones.length && board.timezone && !S.choices.timezones.includes(board.timezone)) {
      return status("st-board-status", `${board.timezone} isn't a timezone (e.g. Europe/London)`, "err");
    }
    // (a cast with everyone ticked is the same as none given: keep the config short)
    if (board.cast.length === S.choices.characters.length && !S.board.cast.length) board.cast = [];
    status("st-board-status", "Saving…");
    const out = await api("/api/settings/save", { board });
    if (!out.ok) return status("st-board-status", out.error, "err");
    S = out; render("board");
    const resize = showFit();
    if (resize) {
      status("st-board-status", "Saved. Studio restarts for the new size, once any deploy or build is done…", "ok");
      if (await waitForPanel()) { location.reload(); return; }
      status("st-board-status", "Saved. Restart Studio for the new size.", "ok");
      return;
    }
    status("st-board-status", "Saved. " +
      (S.mode === "pi" ? "Restart the board service to use it." : "To update the Pi, tick “Send the board’s settings” when deploying."), "ok");
  });

  $("st-env").addEventListener("submit", async (e) => {
    e.preventDefault();
    const env = {}, clear = [];
    for (const i of $("st-env").querySelectorAll("input[name], select[name]")) {
      if (i.name.startsWith("clear:")) { if (i.checked) clear.push(i.name.slice(6)); continue; }
      env[i.name] = i.value;
    }
    $("st-env").querySelectorAll(".st-field").forEach((f) => f.classList.remove("err"));
    status("st-env-status", "Saving…");
    const out = await api("/api/settings/save", { env, clear });
    if (!out.ok) {
      const key = (out.error || "").split(":")[0];
      $("st-env").querySelector(`.st-field[data-key="${CSS.escape(key)}"]`)?.classList.add("err");
      return status("st-env-status", out.error, "err");
    }
    S = out; render("env");
    status("st-env-status", "Saved.", "ok");
  });

  $("st-token").value = sessionStorage.getItem("studioToken") || "";
  $("st-token").addEventListener("change", () => { sessionStorage.setItem("studioToken", $("st-token").value); load(); });

  // --- deploying and restarting ----------------------------------------------------------

  function show(steps) {
    const out = $("st-out");
    out.hidden = false;
    out.replaceChildren(...steps.flatMap((s) => [
      el("div", { className: "cmd", textContent: "$ " + s.cmd }),
      el("div", { className: s.code ? "bad" : "", textContent: (s.output || "").replace(/\s+$/, "") + (s.code ? `\n(exit ${s.code})` : "") }),
    ]));
    out.scrollTop = out.scrollHeight;
  }

  async function run(action, extra = {}, says) {
    if (busy) return;
    busy = true; renderRun();
    status("st-run-status", says + "…");
    try {
      const out = await api("/api/settings/run", { action, ...extra });
      if (out.steps) show(out.steps);
      const active = (out.steps || []).find((st) => / is-active /.test(st.cmd));
      if (S.mode === "pi" && active) {
        const state = (active.output || "").trim() || "unknown";
        chip("st-svc-state", out.mock ? "not checked" : state, state === "active" ? "ok" : out.mock ? "warn" : "err");
      }
      status("st-run-status", !out.steps ? out.error : out.mock ? "Shown, not run: the studio was started with --mock-commands."
        : out.ok ? "Done." : "It didn't work: the output says why.", out.ok ? "ok" : "err");
    } catch (err) {
      status("st-run-status", err.message, "err");
    } finally {
      busy = false; renderRun();
    }
  }

  $("st-dry").onclick = () => run("deploy", { dry_run: true, config_too: $("st-config-too").checked }, "Checking what would change");
  $("st-deploy").onclick = () => {
    const env = Object.fromEntries(S.env.map((f) => [f.key, f.value]));
    if (!S.mock && !confirm(`Copy this folder to ${env.PI_USER}@${env.PI_HOST}` +
        ($("st-restart-after").checked ? ` and restart ${env.SERVICE_NAME || "spriteboard"} there` : "") + "?")) return;
    run("deploy", { config_too: $("st-config-too").checked, restart: $("st-restart-after").checked }, "Deploying");
  };
  $("st-restart-remote").onclick = () => run("restart", {}, "Restarting on the Pi");
  $("st-status-remote").onclick = () => run("status", {}, "Asking the Pi");
  $("st-restart").onclick = () => run("restart", {}, "Restarting");
  $("st-status").onclick = () => run("status", {}, "Checking");

  let loaded = false;
  function onTab() {
    if (location.hash !== "#settings") return;
    load().then(() => {
      if (!loaded && S && S.mode === "pi" && S.can) run("status", {}, "Checking");
      loaded = true;
    });
  }
  window.addEventListener("hashchange", onTab);
  onTab();
})();
