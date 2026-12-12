// What the studio's pages share in script: the game picked (SMB1, SMB3 or SMW), kept
// from page to page, and the Sprite Board Studio wordmark, drawn as LEDs.
(() => {
  // --- the game picked ------------------------------------------------------------------
  //
  // One choice for every page that has one (Live, Scenes, Sprites, Sheets), in
  // localStorage, so it holds across pages and reloads. The scene picker, in its own
  // frame, reads and writes the same key, and hears the others' changes as storage events.
  const KEY = "studioGame", GAMES = ["SMB1", "SMB3", "SMW"];

  function game(fallback = "SMB3") {
    const g = localStorage.getItem(KEY) || localStorage.getItem("pickerGame") || localStorage.getItem("sheetsGame");
    return GAMES.includes(g) ? g : fallback;
  }

  function setGame(g) {
    if (!GAMES.includes(g) || localStorage.getItem(KEY) === g) return;
    localStorage.setItem(KEY, g);
    localStorage.setItem("pickerGame", g);             // (the scene picker, run on its own)
  }

  // --- the wordmark ----------------------------------------------------------------------
  //
  // "SPRITE BOARD" in a 3×5 pixel font, each letter lit in its own color on a dark LED
  // panel, the unlit LEDs faintly showing: an SVG, so it's crisp at any size.
  const FONT = {
    S: ["111", "100", "111", "001", "111"], P: ["110", "101", "110", "100", "100"],
    R: ["110", "101", "110", "101", "101"], I: ["111", "010", "010", "010", "111"],
    T: ["111", "010", "010", "010", "010"], E: ["111", "100", "110", "100", "111"],
    B: ["110", "101", "110", "101", "110"], O: ["010", "101", "101", "101", "010"],
    A: ["010", "101", "111", "101", "101"], D: ["110", "101", "101", "101", "110"],
  };
  // the games' own colors: Mario's red, coin gold, pipe green, sky blue...
  const COLORS = ["#e5533d", "#f08a24", "#f5c542", "#6fd08c", "#4fb3ff", "#c58af9"];

  function wordmark(text = "SPRITE BOARD", { dot = 3, title = "Sprite Board" } = {}) {
    const cols = [];                                   // [{bits per row, color}] column by column
    let letter = 0;
    for (const ch of text) {
      if (ch === " ") { cols.push(null, null); continue; }
      const rows = FONT[ch];
      for (let c = 0; c < 3; c++) cols.push({ on: rows.map((r) => r[c] === "1"), color: COLORS[letter % COLORS.length] });
      cols.push(null);
      letter++;
    }
    cols.pop();
    const pad = 1, w = cols.length + pad * 2, h = 5 + pad * 2, r = 0.45;
    const dots = [];
    for (let x = 0; x < cols.length; x++) {
      for (let y = 0; y < 5; y++) {
        const lit = cols[x] && cols[x].on[y];
        dots.push(`<circle cx="${x + pad + 0.5}" cy="${y + pad + 0.5}" r="${lit ? r : 0.3}" fill="${lit ? cols[x].color : "#ffffff0d"}"/>`);
      }
    }
    return `<svg class="wordmark" role="img" aria-label="${title}" viewBox="0 0 ${w} ${h}" width="${w * dot}" height="${h * dot}">`
      + `<rect width="${w}" height="${h}" rx="1.2" fill="#000"/>${dots.join("")}</svg>`;
  }

  // every <span data-wordmark="dot size"> on the page
  function drawWordmarks(root = document) {
    root.querySelectorAll("[data-wordmark]").forEach((el) => { el.innerHTML = wordmark("SPRITE BOARD", { dot: +el.dataset.wordmark || 3 }); });
  }
  drawWordmarks();

  window.studioShared = { game, setGame, GAMES, wordmark, drawWordmarks };
})();
