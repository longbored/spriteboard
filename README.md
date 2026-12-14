# Sprite Board

Animated scenes from Super Mario Bros., Super Mario Bros. 3 and Super Mario
World, with a small clock in a corner, on a 64×32 RGB LED panel driven by a
Raspberry Pi: Mario or Luigi walks through 64×32 windows of the games' levels
and deals with the enemies that come along, the way the games move. It's a
non-interactive loop, meant to be left running on a wall or a shelf.

It comes with a **studio**, a local web app to watch the board as the panel
draws it, cut new scenes from the level maps, place sprites on their sheets,
tune how each game moves, and set up, deploy and restart the board.

The sprite sheets and level maps aren't in the repo: you bring your own (see
Sprite sheets below; the studio's Sheets tab says which file is which).

**Quick start** (on your computer, no panel needed):

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python studio.py       # then open http://localhost:8890
```

Then see "On the Pi" at the end to put it on a panel. For where things stand
now (how it's put together, what's been checked, what's still open), see
[docs/STATE.md](docs/STATE.md); to work on the code, [docs/DEVELOPING.md](docs/DEVELOPING.md).

## Mario theme

- **Levels:** `mario.json` lists levels, each with its 64×32 scenes (where they
  are on the level's map) and the enemies that appear there. The board draws
  each scene from tiles of the tileset sheet, as listed in `scenes.json`, so it
  needs only four sheets: characters, enemies, items and tileset. The level maps
  are only needed where you cut new scenes (your computer, not the Pi): after changing `pieces`, run
  `.venv/bin/python tools/build_scenes.py`. It splits each scene into the
  level's 16 px tiles and finds each one on its game's tileset by its pattern
  (SMB1's tileset is in tidy cells; SMB3's is searched as a whole, and the
  few tiles it only shows with colored frames over their edges are redrawn
  from the map in its palette, into `SMB3/scene-tiles.png`); the maps
  and tileset use different emulator palettes, so colors come out in the
  tileset's palette (the same one the sprites use). There are 36
  scenes. From Super Mario Bros., 20 from 13 levels: World 1 (hills,
  underground, treetops, the castle and Bowser's bridge), plus 2-1 (cloud floor,
  trees), 2-2 (seabed), 2-3 (bridge), 3-1 (night trees and bridge), 3-3 (night
  treetop), 4-3 (mushroom top), 5-1 (white trees), 6-2 (night hill) and 6-3
  (night ground and snowy treetop). From Super Mario Bros. 3, 16 from 8 levels:
  Grass Land 1-1 (the raised wooden ground, bushes, and on top of the
  white/pink blocks, the floating pink block, the brick stack and the cloud
  row), 1-2 (a big hill, round bushes), 1-3 (pastel blocks, a tree hill), 1-4,
  1-5 and 1-6 (hills and bushes), and Desert Land 2-1 (pyramids) and 2-4
  (desert ground, and on top of the block wall between palms), walked by SMB3's small Mario
  and Luigi among SMB3 Goombas and Koopas, under each level's own sky. All the
  scenes are shuffled together. Scenes only use flat ground with
  nothing solid, no coins and no blocks to bump into, since the hero can't
  interact with those.
- **Sky:** every scene is drawn over its level's own sky color (`sky`), as
  the game draws it, at any hour: there's no weather and no day or night on
  the board. Maps with a black night sky drawn in (`"night": true`: 3-1, 3-3,
  6-2, 6-3) are in the shuffle like any other. A piece with no sky
  (underground, castle, underwater) has its enemies
  use the level's indoor colors (`"indoor": "castle"` for 1-4, underground
  otherwise). A mostly-black scene counts as indoors even with a few
  sky-colored pixels in it; `"underwater": true` marks a level whose water is
  its sky color (SMB3 3-1), or a single scene of a level that's partly
  underwater (see `pieces` below).
- **The loop:** the hero walks in from one side and wanders. Every so often an
  enemy walks on from either side: Goombas mostly, green Koopas now and then,
  and rarer Buzzy Beetles (Goomba-sized, but they leave a shell like a Koopa).
  The hero watches it come part of the way in, then heads for it, jumps and
  lands on it. A Goomba flattens; a Koopa or Beetle drops into its shell, which
  the hero kicks off the screen. On 2-3's bridges, red Cheep-Cheeps shoot up from
  below instead while the hero stands still: they hit the soles of his feet,
  bump him up a little, flip over and drop away. Others fly past, up and away or
  down and in, on paths planned so they never touch him. Now and then a
  Paratroopa bounces through in big, evenly sized bounces (mostly off the top):
  the hero steps to the middle and stands still, and one bounce carries it
  clean over him and on off the other side. On 5-1 and 6-3, Bullet Bills fly
  straight across at ground height: the hero either jumps onto one (it drops
  away) or springs straight up and lets it shoot underneath. On the seabed, a Cheep-Cheep now and
  then swims straight across just over the hero's head (its lower half shows). In
  the castle (1-4), one of Bowser's flames now and then roars in from the right,
  just over his head.
  SMB3's fortresses have Dry Bones: stomped, one falls into a heap of bones
  (the hero steps back from it), shakes, pulls itself together and walks off
  away from him. A Boo creeps up behind the hero; when it gets there he turns
  round, it hides its face and freezes, then floats up and away. The airship
  has cannonballs and Bullet Bills, and Rocky Wrenches that pop up out of a
  hatch in the deck, throw a spinning wrench along the ground for the hero to hop
  over, then duck back down and go; and in 3-1's water red Cheep-Cheeps swim
  over his head while Bloopers pulse in, bob in front of him and pulse off up
  and away. Green Cheep-Cheeps swim slowly past, bobbing, in the water rooms
  of 2-2, 3-5, 3-9 and 6-6 (teal-outlined there, a dark area), and light blue
  in 3-Fortress 1 and 2's (the fortresses' sprite colors give the green one
  $2C cyan); in 7-4's water Spike Cheeps, the spiky black fish, drift across
  from either edge, twice as fast leftwards as rightwards, as on the game's
  screen. Passers-by wait for the hero to stop walking before they come.
  In 3-8 the Boss Bass, the giant red fish, swims after the hero under the
  water just below the panel (unseen, at the game's speeds: faster than he
  runs) and leaps up out of it at him, mouth open, to swallow him, from the
  game's 32 px off him and on across most of the panel. He either hops clear
  over it or times a jump to come down on its head as it comes up under him,
  and it flips over and drops back in, then comes back a few seconds later.
  It stays about, chasing him, until it swims off (before a minute change, or
  when he leaves 3-8); 3-8's other enemy is the odd green Koopa.
  3-8's water rises and falls at the game's speeds (its AutoScroll_Floating:
  ramping up to 1/4 px a frame and back), on both scenes, each time to one of
  three heights: just under his feet, just over his head (the waves still in
  view: he can jump up out of it), or over everything, as the game's own rise
  goes in the lower scene (half as often as the other two); or, for a scene
  with its own `tide` (see "Moving parts in scenes"), always between two limits
  you set. It's the game's own water (the Stage Tiles
  sheet's animated wave block over plain water, the theme's
  `floating_water`): in front of the floor's blocks and the hills (its body is
  opaque; only above the waves does the scene show), behind him and the enemies,
  and he swims while he's under it. With the water well up, the Boss Bass can't leap
  at him from under him: it comes swimming in from the side, low, mouth open
  to swallow him, past him and back again and again, through the floor's
  blocks; he hops straight up over it each time, or up out of the water
  (swimming, he can't stomp it). While the water's only part way up it keeps
  under, and it's back to leaping once the water's down below his feet.
  SMB3's throwers, which the hero dodges (he looks ahead at everything in the
  air and ducks, steps aside or hops straight up, whichever keeps him clear of
  all of it, as late as still works; nothing is thrown that he has no way out
  of): Hammer Bros (the Hammer Bro rooms, 8-Hand Trap 1) pace back and forth
  lobbing hammers and hop now and then; Boomerang Bros (1-3, 1-4, 2-4,
  2-Pyramid, 8-Tank 1, the Hand Trap) throw boomerangs that fly out, turn and
  come back just over his head; the Fire Bro (8-Hand Trap 1) spits fireballs,
  two at a time, that bounce along the floor at him, and he hops them. Each
  Bro walks on from the far side and, after a few throws, either walks back
  off (he lets it go) or stops throwing for him to stomp. Spike (3-7, 6-6)
  brings a spike ball up out of his mouth and throws it level, just over the
  hero's head, then comes at him to be stomped. A Buster Beetle (5-1, 5-2,
  6-5, 6-10) runs on holding an ice block, throws it so it comes down just
  short of him and slides at him (he hops it), then gets stomped. A walking
  Ptooie (6-1, 7-8) walks on, juggling its spike ball on its breath (mostly
  above the panel), and walks back off; it can't be stomped, so he keeps
  clear. With the star he runs into any of them (they come in then too):
  a Bro, Spike or the Buster Beetle is knocked over and away, and the Ptooie
  vanishes in SMB3's puff of smoke (a Piranha Plant's "poof" death in the
  game: 8 frames a step, big to little, flipping upside down every 2). What
  they've thrown that he runs into puffs away as well (as the game's star
  does to a hammer or spike ball), and what's still in the air once its
  thrower's knocked out puffs away then (the game's flies on). The puff is
  `puff` under `games` → `SMB3` in `mario.json`; the scene hands it to that
  game's enemies as their `poof`. SMB3 has its own air bubble under water
  too (`bubble` there, the Particles sheet's). A Paragoomba (1-1, 1-2, 1-3, 2-4, 3-4, 6-1, 6-10, 7-9) hops at him,
  three little hops and a big one, then rests: he goes for it while it rests,
  the first stomp takes its wings, the second flattens it. A Bomber Paragoomba
  (1-2, 1-3, 3-4, 3-9, 5-1, 5-5, 8-2) flies over high dropping Micro-Goombas:
  one that lands on him sticks, circling him, and he does lots of little hops
  till each has shaken off (the ones that miss walk off). Para-Beetles (5-6)
  mostly come in low enough to hop onto: he rides one (it dips under him, then
  climbs, carrying him across) and hops off before its top reaches the panel's,
  the green ones twice as fast as the red. The rest fly by over his head. In 3-1 and
  3-5 a Blooper comes now and then with its babies trailing after it.
  A stomped SMB3 Koopa leaves a shell that shakes for its last 96 frames and
  wakes (414 frames in all: `"wake": 414`) to walk at him again; kicked, it
  doesn't wake. The red Koopas (1-1, 1-3, 2-1, 2-3, 2-5, 6-2, 6-9, and more) turn
  at a ledge. The green Paratroopa (1-1, 2-4, 3-6, 3-7, 3-9, 5-2, 7-3, and more)
  hops along, its one wing on its back; the red one (1-4, 1-6, 5-6, 5-8, 6-3, and
  more) hangs in the air bobbing a few px, since the game's 112 px swing is more
  than the 32 px panel; the green flier (2-2, 8-2) sweeps side to side. World 4's
  giants (4-1, 4-2, 4-6) are the Koopas, a Paratroopa and a Goomba at 24x32.
  And on donut lifts (3-6, 4-Fortress 2, 6-7, 7-6, Bowser's Castle) he never
  stands long enough for one to drop.
- **The clock as the score:** when an enemy is stomped, the time pops out of it,
  floats to the top and stays there until the next stomp (before the first
  stomp it sits in its configured corner).
- **The minute turns over on a stomp:** the clock only changes to a new minute
  when the hero lands on something right as the minute changes. For the last
  15 s of each minute no new enemies come; then the hero stops, one is sent in
  from the side that gives the right timing, and he jumps so he lands on it
  0.1 s after the minute. On 2-3 it's a Cheep-Cheep up into his feet; on the
  airship, a cannonball or Bullet Bill he stomps (up to 0.6 s late); on the
  seabed, the fish passing over his head drops the new time; in a ghost house,
  a Boo creeps up behind him and drops it as he turns and it hides. If what's
  sent in falls behind schedule (he was busy when it should have set off), he
  walks to meet it, just till it's on time. If that ever fails, the clock
  catches up 6 s late rather than stay wrong. The hero only walks off
  to the next scene well clear of a minute change.
- **1-ups:** on the hour, a 1-up mushroom slides in instead and the hero catches
  it right as the hour changes: "1UP" floats up and the new time comes with it.
  Now and then (`oneup.chance`) one slides in at random for him to go and grab.
- **Underwater**, an air bubble (from the character sheet's tilemap) rises from
  the hero every couple of seconds.
- **Wading, waterfalls and ice** (SMB3; set per scene in the picker, see
  `pieces` below):
  - *Wading* (`"surface": 8`: the water starts at that panel row, the top of
    the water tiles; World 3's Hammer Bros. 2 & 3 and 7-2): the game looks
    for water 12 px up a small Mario (`WET_AT`), so standing in it he's in
    the water. He walks it at his swim speed. A jump out of it is the game's
    swim stroke out of the water's surface (up+A: −$34 near the top, then
    ordinary gravity in the air), so it's a slow, low jump; coming back down
    into the water, it stops dead (the game zeroes his speed going in) and he
    sinks slowly (1/16 every other frame, up to $20) with swim frames. A
    splash (the Particles sheet's 6 steps over 32 frames) plays where he goes
    in or out, and bubbles only rise while his mouth is under.
  - *Waterfall* (`"waterfall": true`: 4-1's falls): the game's InWater 2,
    which adds 1.5/16 a frame of pull down, up to $3C. Each stroke starts from
    a standstill and the falls stall it at about 13 px, so he climbs to a head
    stroke by stroke and is pushed back down fast; his bounce is weaker too.
    The spray plays on his head, and there are no bubbles. Enemies in a
    waterfall aren't in water (the game's rule).
  - *Ice* (`"ice": true` for the whole floor, or `"ice": [[32, 64]]` for
    stretches of the panel, x 0–64; a level's `"slippery": true` is the whole
    floor of every scene): he slides wherever his middle is over ice. The
    game has two grades (snow tops a little slippery, ice blocks very), which
    are one here: the snow's. He gets going as quickly as anywhere, to his
    usual walk, but takes far longer to stop (`ICE_ACCEL`, `ICE_FRICTION`).
  - *Conveyor belt* (`"belt": -1` for a left belt, `1` for a right one, on a
    piece's options: SMB3 6-Fortress 3): on the floor he's carried along at
    `BELT_SPEED` on top of his own walk, and held at the floor's ends, as the game does.
- **Teal outlines in SMB3's dark areas** (`"outlines": "teal"`, a level's or a
  scene's own; the picker's "Enemy outlines"): each level's header picks one
  of its tileset's four sprite palettes, and the dark areas (8-1, 7-5, 7-1's
  pipe maze, 5-2, the undergrounds of 1-5, 4-3 and 6-5, the 2-Pyramid's
  inside, the 8 Hand Traps, 2-Fortress) pick one with dark teal ($0C) where the
  usual one has black ($0F), so the enemies' outlines don't vanish into the
  black. The enemies there are drawn with black swapped for the sheet's teal
  (which gives exactly the sheet's own teal rows).
- **Scenes:** after `piece_minutes` (1) the hero walks off one edge (mostly the nearer one; on the next scene he walks on from the other, as if he kept going) and
  the next scene starts, always well clear of a minute change, so each scene
  gets about a minute and one minute-turnover stomp. Scenes from all levels are shuffled together; each plays
  once before any repeats (`"order": "levels"` plays them level by level). The
  run is saved in `.playlist.json` (on the Pi; not in git, and left out of the
  deploy), so a restart carries on with it rather than reshuffling; scenes added
  since slip into what's left of it. Mario walks about three scenes to
  Luigi's one (`cast_weights`), picked at random.
- **The jump goes off the top:** the panel has 7 rows of ground, so to land on a
  16 px Goomba (or a 24 px Koopa) the hero leaves the top edge for a moment.
- **`mario.json` keys:**
  - each level: `sheet`, `sky` (its sky color: see-through on the map, and
    drawn behind its scenes), `top` (the map
    row the slice starts at), `pieces` (`[x, walk_from, walk_to]`: where his
    walk stops short of the panel's 0..48, the floor ends under his front foot,
    with a drop past it. Enemies on foot come in only from the floored side and
    walk off the edge and fall, or turn back (`"edges": "turn"`: red Koopas, as
    in every game); kicked shells slide off it; hopping Paratroopas land only on
    the floor, and he steps over first if they couldn't. With an
    optional 4th number overriding `top`, and after it optionally the scene's
    own settings where they differ from the level's: `{"underwater": true}`,
    `{"surface": 8}`, `{"waterfall": true}`, `{"ice": true}`,
    `{"ice": [[32, 64]]}`, `{"outlines": "teal"}`, `{"group": "sky"}` (a scene
    that's another kind of place than its level: usually the Sheets tab's areas say
    this instead), `{"enemies": {...}}` (the fish in a
    land level's water room: see the level catalog below) or `{"no_enemies": [...]}`),
    `level` (its ID in the level catalog), `group` (for a whole image that's another
    kind of area than its level), `enemies` (what it adds to its group's pool: kind →
    how often it's picked), `no_enemies` (pool enemies to hold back), and optionally
    `game` (`SMB1` if not given), `night`, `indoor`,
    `underwater`, `slippery` (ice on every scene's floor), `outlines`
    (`"teal"`: SMB3's dark-area enemy colors, every scene),
    and `erase` (map boxes `[x0, y0, x1, y1]` whose black pixels become sky, for
    things the window cuts off, like palm trunks whose fronds sit above it).
  - `games`: each game's `cast` (characters from `characters.json`), and its
    own items (1-up, star, bubble, SMB3's splash and spray).
  - **The game catalog** (`games.example.json`; your own `games.json`, not committed,
    goes over it the way `sheets.json` goes over `sheets.example.json`: its groups and
    levels are added, or replace the example's of the same name, and a game of yours
    that says `"arranged": true` has its worlds as all of them): each game's `name`,
    its `images` folder (inside `sprites_dir`: the studio's image browser looks there),
    its `page` on The Spriters Resource, its levels by world, each with a stable `id` that mario.json's levels point to
    (`"level": "smb3-1-1"`), and its groups of look-alike levels (SMB3's plains,
    fortress, water, sky...), each with a pool of enemies, `{kind: weight}`. A
    scene's group is the first of its own `group`, its area's (below), its level's
    `group`, its catalog level's. Who comes in a scene: its group's pool, then its level's `enemies` and its
    own added (a kind the pool has: that weight instead), less their `no_enemies`. So a
    level's `enemies` is only what belongs to it (a boss, Boss Bass, a Grinder on its
    line, the fish in a land level's water room). The pool is cut to the water there: a
    seabed (under water, no `surface` or `waterfall`) has only enemies that swim (the
    `swims` setting of the enemy: Cheep-Cheeps, Bloopers, Blurps, Torpedo Ted...), and
    nowhere else has them; a floating level isn't cut. What a level or scene lists
    itself isn't cut. The studio's Sprites tab shows each level's group and pool, and
    each enemy's groups.

    **Areas:** one map image often holds several kinds of place (SMB3's bonus rooms,
    a flooded stretch of a cave). Each game's `sheets` in the catalog has, per stage image
    (by its sheet ID), `{"level": the level the whole image is (for an image mario.json doesn't list; mario.json's own `level` comes first), "role": "moving" (see below), "size": [w, h],
    for an SMW map "background", "sky" and "bg_shift" (its own, see below),
    "areas": [{"rect": [x, y, w, h], "level": id,
    "part": "bonus room", "group": ..., "underwater" / "slippery" / "night" /
    "indoor": true or false, and for SMW "background", "sky", "bg_shift"}]}`. They're
    drawn in the studio's Sheets tab (pick a stage map), which saves them to your
    `games.json` (your areas for an image replace the example's) or to
    `games.example.json`. A scene is in the smallest area that holds the center of its
    64×32 window, and takes each of those facts from the first that sets it: its own
    settings, its area, its image's own (an SMW map's background, sky and nudge), its
    level in mario.json (older files), then the catalog. So an image with no
    areas works as it always did. If the image isn't the size the areas were drawn on,
    the board skips them (and says so in the log, and the tab). `tools/build_scenes.py`
    uses the same resolution, so an area's SMW background is what gets built: after
    changing a background or water, the tab offers to build the scenes again.

    **Moving parts:** some SMW stage images aren't maps but the moving elements or layers
    of another level (a castle's movable stage objects, a scrolling water overlay, a
    layer of its background). Their entry says `"role": "moving"` and keeps its `level`:
    the studio lists them under that level, marked "moving part", with no areas; the scene
    picker and the build never treat them as maps. The board keeps them still, except
    water, which drifts and can rise and fall (see "Moving parts in scenes" below).
    The hero is in that water too, as the game has it: it takes him in once it's over his head and keeps
    him while it's over his middle (swimming, jumping out with a splash), and its current pushes him left
    (`CURRENT_SPEED`: idle 1 px a frame swimming, 1/2 on the floor, slowed like belts).
  - `enemies` at the top level: where each enemy's frames are (`walk`, then
    `squished` or `shell`; Dry Bones' `collapse`, `pile` and `shake`), `faces: left` if the sheet draws it facing left,
    `underground` / `castle` for the same frames in those colors, and
    `behavior` for the ones that don't walk on: `leap` (up into the
    hero's feet), `arc` (flies past), `hop` (hops over him), `bullet` (flies
    across; stomped or jumped over), `swim` (swims over his head), `flame`
    (Bowser's fire, over his head), `bones` (walks on; stomped, falls apart and
    gets up again), `float` (a Boo, creeping up behind him), `fly` (SMW's red
    Paratroopa: flies in low, bobbing, turns back short of him and flies off,
    never below the ground), `pipe` (Wendy or a puppet of her, up out of one
    of the level's `pipes`), `zigzag` (a Zigzag Lava Bubble), `overhead`
    (straight across just over his head: `speed`, `bob`, and `followers`/`lag`
    for a line of them, `trail` frames streaming behind), `bubble` (floats in
    and pops against him; what's in it hops about on the ground, `flop`, and
    he kicks it once it's really against him), `big_bubble` (SMW's big green
    bubble: drifts across on the game's wave, down over his head and back up),
    `thwimp` (hops in, pauses, hops back out), `grinder` (rolls along
    the level's `grinder_line`), `magikoopa`, `chuck`, `blooper` or `wrench` (Rocky
    Wrench, with `aim`, `throw`, `duck` and the thrown `wrench`'s spin).
    SMB3's enemy sheet is full of notes and palette swatches: take frames only
    from cells on the plain light-blue background (pink are unused enemies,
    purple are palettes that don't appear), and the palette of the level they're for.
  - `oneup`: where the 1-up and its "1UP" are on the items sheet, and `chance`.
  - `order`, `piece_minutes` and `enemy_every` (seconds) set the pace.

### Super Mario World: stage over background

SMW's stage maps (`SMW/Stages/`) are foreground only, transparent where the
background shows, so an SMW scene has three layers: the panel's sky, one of
the game's backgrounds, then the stage. `tools/smw.py` holds what the build
and the picker share:

- **The backgrounds:** the two sheets in `SMW/Backgrounds/` are grids of
  512-wide panels, each a whole background that repeats across. The animated
  sheet has one background per row, its 4 frames side by side (shown at 7.5 fps, the game's every 8 frames).
  The exception is Arches (`A17`): its row is the arches, then the wall
  torches' two flame frames on their own, so its two frames are the flame
  frames with the arches showing through their placeholder (`under` in
  `tools/smw.py`).
  Each has an id (`S00`... still, `A0`... animated) and a name. The panels'
  labels are only palette swatches, so the names are ours.
- **Their sky:** every panel's sky is a placeholder teal (0, 132, 132) that
  the sheet's notes say to replace with one of 8 sky colors. It's filled
  with the level's `sky` color, so every SMW scene looks as the game draws
  it.
- **Which background:** a map names its own: its image's entry under `sheets` in
  `games.example.json` has the `background`, `sky` and `bg_shift` of every SMW map
  (from `smw_levels.json` where it knows them, else a guess below; `games.json`
  can change them, and an area can set its own). The sheets
  don't say which goes where, but a Lunar Magic export of every level does
  (whole levels as the game draws them, named by level number: `105.png` is
  Yoshi's Island 1). `tools/lunar_magic.py` matches each stage sheet to its
  export, then finds the background panel and sky color that show through its
  holes, and writes `tools/smw_levels.json`:

  ```bash
  .venv/bin/python tools/lunar_magic.py "/path/to/SMW Lunar Magic Data/Exported"
  ```

  It finds 121 of the 183 stages' backgrounds (about 4 minutes). The rest
  (some castles, boss rooms, sub-areas) draw theirs on the stage's own layer
  or have no export. Where it's missing, the guess is by world and kind of
  stage (ghost houses get the ghost lights, castles the pillars...) on SMW's
  blue sky; change any in the Sheets tab. The export folder isn't needed after that.

  Lunar Magic's saved levels (`Levels/a 105.mwl`...) add where the game puts
  each enemy, read from the level's sprite list. The table gets
  `"enemies_at": [[x, y, sprite number], ...]` per stage, in pixels on the
  stage sheet; `smw.ENEMIES` names the numbers. The command also lists the
  enemies by how many stages have them:

  ```bash
  .venv/bin/python tools/lunar_magic.py --levels "/path/to/SMW Lunar Magic Data/Levels"
  ```

  Each `.mwl` also holds the level's full 256-color palette, which we don't
  need: the ripped sheets already have their colors. Lunar Magic's
  `Graphics/GFX*.bin` are the game's raw 8×8 tiles, with no colors (those
  are in the ROM's palettes). The ripped sheets already have their colors,
  so we don't use the `.bin` files.
- **Where on it:** as the game draws it (and Lunar Magic's exports show it).
  The background lies on the stage pixel for pixel, repeating every panel
  across and down, from the top of the stage, or from `bg_y` rows down it for
  the few tall stages where the game puts it lower (`smw_levels.json`). So a
  scene shows just the background around it on the map, and the picker's map,
  preview and the panel agree. A map's (or an area's) `bg_shift` `[dx, dy]` nudges it.
- **The fish:** the still sheet's "Stars" panel (`S82`) is really SMW's layer 3
  fish: the whole 512×512 layer 3 tilemap of little fish, as the game draws
  it. The game shows it in three levels (tileset 9 with layer 3 setting 3,
  from SMWDisX's `Layer3Ptr`): Soda Lake, Star World 2 and Forest of Illusion
  4's water (`smw.FISH_LEVELS`). The fish don't animate. The layer lies on the
  level vertically (it scrolls up and down with the stage) and drifts left at
  15 px/s. The build cuts the 512×32 band at the scene's rows into
  `scenes.json`'s `drift`, and the scene slides it left at 3.5 px/s (the
  shared slowdown, `DRIFT_SCALE`), wrapping round. As in the game, the fish go
  in front of everything, Mario and the enemies included. Our Soda
  Lake and Star World 2 scenes get one fish row at head height, a fish
  every 73 s or so. The Forest of Illusion 4 scene sits just below it and
  gets none.
- **Building:** the stage maps are in the same colors as SMW's sheets, so
  the build splits each scene's stage window into the stage's 16 px tiles and
  looks each one up exactly (the sheets' magenta, or the pipes sheet's dark
  red, for the stage's see-through pixels) on every sheet in `SMW/Tilesets/` (Athletic, Castle, Cloud, Forest,
  Ghost House, Ground, Switch Palace, Underground, Yoshi's House) and on the
  loose foreground tiles, pipes and objects in `SMW/Miscellaneous/`. A tile on
  several sheets comes from the one most of its level's tiles come from. A
  tile on none of them that's one flat color is drawn as that color (the
  Bonus Game's tan sky, painted on the stage). Otherwise it's looked for again
  in slightly other colors: a sheet's color may be a shade off the stage's
  (Donut Secret 2's ice, a used block's highlight), up to two pixels may be
  odd ones out (that block's highlight is a pixel longer on the stage), and
  what's nothing on a sheet (its see-through, its plain background, Switch
  Palace's light pink) may be the tile's see-through or one backdrop color
  (the Bonus Game's blocks sit 3 px down the grid, over the stage's tan); the
  board swaps those colors back and sets those pixels. Failing that, it's
  looked for in 8x8 quarters (Wendy's Castle's midway goal post, half a tile
  wide, from the animated sheet's 8x8 pieces). A tile on none even so would be
  cut from the stage into `SMW/scene-tiles.png`; today all 521 stage tiles in
  view come from the sheets (22 with colors swapped or pixels set, 2 in
  quarters) or are a plain color (8), and every scene is drawn from them. The
  background window (every frame) is cut into `SMW/scenes.png`.
- **Animated tiles:** the stage sheets are stills, each ?-block, coin and so
  on caught in one frame. The game's animated tiles sheet
  (`SMW/Miscellaneous/... Foreground Tiles (Animated).png`) has every frame, so
  `smw.find_tiles` finds those tiles on a stage by an exact match on any frame
  (`smw.TILE_ANIMS`: berries in the bushes, ?-blocks, coins, blue coins, Yoshi coins,
  note blocks, munchers, escalators, water surface). A tile's see-through
  pixels (a ?-block's rounded corners) match anything, so blocks against a
  solid backdrop (Bonus Game) are found too, and what's behind those corners
  stays put as they animate. A scene with any in view
  lists them (`anims` in `scenes.json`, the frames in its `tile_anims`) and the
  board draws them cycling, 8 steps at the game's 7.5 fps; the picker's preview cycles them too.
- SMW scenes star SMW's small Mario and Luigi (`smw_mario`, `smw_luigi` in
  `characters.json`). In SMW, Luigi is
  Mario in other colors, so his entry is Mario's sheet and frames with a
  `recolor`: each `[Mario's color, Luigi's]`, from the game's 10-color Mario
  and Luigi palettes (its shared palette, entries 276–295). Any entry can have
  one, and yours can change it (see Sprite sheets).
  On their sheets each frame sits in a 48×48 box with a 16 px wide frame
  drawn around the sprite, all in teal shades (they mark tile edges and
  bounding boxes). Frames are cut from the 16 px frame with the feet on the
  bottom row, and every teal shade is see-through.
- SMW's enemies (the `smw_` kinds in `mario.json`): Koopas in all
  four colors, green Paratroopas (hop over) and red ones (fly past), the
  round Goomba, Rex, Buzzy Beetle, Boo, Dry Bones, Cheep-Cheeps (leaping and
  swimming) and Bullet Bill. Each uses one of the behaviors the other games'
  enemies already have, except the round Goomba (a Galoomba, `"stomped":
  "flip"`): stomped, it flips upside down and kicks its feet in place (its walk
  frames upside down) until the hero kicks it, and it flies off in an arc
  rather than sliding like a shell. Now and then (`SPIN_CHANCE`) he spin-jumps
  onto it instead (the `spin` frames in `characters.json`) and it goes up in a
  puff of smoke, the clock coming out as the smoke clears. A Rex (`"stomped":
  "shrink"`) takes two stomps: the first squashes it (its `shrink` frame for a
  moment) into a small Rex (`small`) that walks on faster, and the hero's
  bounce comes straight back down on it to flatten it. A spin jump puffs a
  Rex away in one, too. The clock pops out on the first stomp only. SMW's
  Mario has a kick pose (`kick` in `characters.json`) for kicking a shell or a
  Galoomba, and SMW has its own green 1-up mushroom (`oneup` under `games` →
  `SMW` in `mario.json`; a game without one uses the theme's).
- **Keeping clear:** a bone, magic or baseball still on its way over him, he
  waits (ducked) till it's past before going for the one who threw it. A
  Spiny timed to the minute (a level with nothing else) comes all the way
  across from the far side with him at the near edge, so there's room behind
  it for him to come down. The hero keeps `SAFE_GAP` (14 px) between himself and an
  enemy he'd be hurt by touching. He takes off for a stomp from as far off as
  his run in the air brings him down on it (`takeoff_gap`, also when the jump
  is timed to the minute), never so close that he'd be into its side before
  he's up over its head, and steers in over its middle. While something he's done with is still walking off (a Dry Bones back on
  its feet, a Spiny), nothing new comes in till it's gone, and one timed to
  the minute comes from the other side. Off a Dry Bones' heap he comes
  down just beside it (`HEAP_GAP`, on the roomier side) and steps back clear
  while it lies there, and he won't walk into one walking off.
- **Which levels get what:** Rexes only in Chocolate Island 1, 2, 4 and 5
  (`smw.REX_LEVELS`), swimming Cheep-Cheeps, Blurps and Torpedo Ted only in scenes
  marked underwater, and open water (not a ghost house or castle) gets only
  those (`smw.WATER_ENEMIES` for a new one): Mario can't jump there as he
  does on land, and the bubbles only in Chocolate Island 2, the Forest
  Secret Area, Forest of Illusion 1 and 3, and Outrageous. New levels saved in
  the picker follow the same rules (`smw.default_enemies`). Super Koopas (the
  yellow-caped ones: the red-caped ones drop a power-up) fly in on Butter
  Bridge 1 and Donut Plains 1, either just over the hero's head (he ducks) or
  gliding in level with him (he hops up and comes down on it).
- **Wendy's castle:** the boss room's scenes (`SMW #6 Wendy's Castle (3/3)`,
  and `SMW #3 Lemmy's Castle (4/4)`, whose `pipes` are just the ones level
  with the floor)
  have only Wendy, Lemmy, their puppets and Zigzag Lava Bubbles. A level's
  `one_of` lists groups that never meet in a scene: each scene picks Wendy
  (and her puppets) or Lemmy (and his). If the hero is on or beside every pipe
  in view, he steps over to leave one clear first. The level lists its
  `pipes` (`[x, width]` on the stage sheet). Wendy or a puppet rises out of a
  pipe in view (at least half of it) that the hero isn't on, at least 4 px
  clear of him, hidden behind the pipe's lip as she comes up. Wendy taunts him
  (one of her `taunt_` animations, looping) and a puppet just stands there.
  Either he stomps her (squashed: her `hit` frames, the sheet's Taunt H, then
  back down the pipe; in the game it takes three stomps, here each just sends
  her back down) or he
  watches until she goes back down by herself. On the minute, one rises from
  a pipe a jump away from him, so the stomp turns the clock over; if no pipe
  is in reach he steps over to one first. A Zigzag Lava Bubble bounces through
  at 45 degrees, off the pipes and back up, planned never to touch him.
- **More SMW enemies:** things thrown over the hero's head fly level at
  `SHOT_LIFT` (16 px: clear of him ducked): a Dry Bones' bone (now and then,
  `shot.chance`), Magikoopa's magic (he fades in, casts, then is stomped or
  fades out) and a Chuck's baseballs (he steps in at the far edge, throws
  `shot.count`, then turns round and charges back off the way he came, `run`; the sheet has him both ways, so `_r` frames
  face right). Torpedo Ted (underwater, picking up speed as it goes, `accel` up to `top`, as in the
  game, and staying till its trail of bubbles is off too), the Boo Buddies and
  bubbles with a Goomba or Bob-omb go straight over him; a Cheep-Cheep's
  bubble floats in and pops as it touches him (as in the game; left alone,
  it pops by itself after 8.5 s, flashing for the last 3), and the fish hops
  about on the ground, now and then flipping over, till he kicks it away,
  knocked out and upside down (only once their art touches: not from a step
  off, nor while it's hopping past his head). SMW's big green bubble (Vanilla
  and Valley Ghost Houses; sprite 90 in the disassembly) drifts across toward
  him at the game's 1 px a frame (14 here), rising and falling on the game's
  wave (its speed changing 1/16 px a frame every 4 frames, between +-1: 64 px
  top to bottom, 256 px across from one low to the next), timed so its low is
  right over him, just clear of his head ducked; he ducks under it. It's
  64 px tall, so only its bottom ever shows. It squashes and stretches 1-2-3-2,
  8 frames a step, as in the game. A Thwimp hops in,
  lands short of him and mostly hops back. A Grinder rolls along a line guide
  (`grinder_line: [x0, x1, y]` on the stage, in Wendy's Castle 1/3's first
  scene): he jumps clean over it or spin-bounces off it. A Spiny (`spiky`)
  can't be stomped: he backs off till there's room behind it, spin-jumps off
  its back and lands behind it. A stomped Koopa with `naked_` frames slides
  on out of its shell, away from him, while he bounces back the way he came,
  SAFE_GAP clear of the shell. It mostly walks back and hops in (a whole Koopa
  again, facing him, and he stomps it again) unless he kicks the shell at it,
  or walks off. A blue one (`catches`) stops a shell kicked at it under its
  foot and kicks it back at him (`naked_kick`), and he stomps it to a stop. In
  the game it's the blue shell-less Koopa that does this. Masked Koopas
  spin away (`spin`) when kicked. A Bob-omb (`explodes`) is stomped like a
  Galoomba, which lights its fuse (the game's 255 frames, 4.25 s); kicked, it
  lands at the far end of the panel and lies there kicking its feet while he
  watches, and goes off when the fuse runs out (`boom`, the sheet's star
  patterns, color-cycling, 64 frames). In the game a Bob-omb left walking
  lights its own fuse; here he always deals with it first.
- **Tuned to the game:** speeds and timings follow the SMW disassembly
  (SMWDisX, a sister repo). All horizontal speeds are slowed by one shared
  factor of 7/30 (`slowed()` in `spriteboard/mario/common.py`), so a walker's
  30 px/s in the game is 7 here, and everything keeps the game's proportions:
  - Mario walks at 17.5 px/s (the game's 75) and runs at 31.5 (135); in SMB1
    and SMB3, 21 and 35 (their 90 and 150).
  - SMB1 and SMB3 follow their own disassemblies (smbdis; captainsouthbird-smb3
    and segaloco-smb3) in `games.py`: Mario's speeds, jump gravities, stomp
    bounce and step rates, the star (12 s in SMB1, 7.5 in SMB3), enemy gravity,
    shells, how long a flattened Goomba stays, his skid, ice (SMB3), swimmers,
    Boos and the Rocky Wrench. SMB1's jump pulls more gently than SMW's and its enemies fall
    harder; SMB3 pulls gently only early in a jump, so its single pull here is
    the game's average over a full one.
  - In the air he goes across no faster than his run (in the water, his swim:
    14), as the game keeps his speed from the ground. He clears a head by at
    least 4 px (`HEAD_CLEAR`), to be over it long enough. He takes off from
    the distance at which that speed brings him down on it (`takeoff_gap`), and
    comes down with at least 5 px of his feet on it (`LAND_ON`). Bounces off to
    one side take as long as that speed needs. Timed to the minute, he waits
    for (or goes to meet) an enemy that's late, rather than lunging at it.
  - Blue and yellow Koopas and Bob-ombs go 1.5 times as fast (`speed` in
    `mario.json`), and a squashed Rex twice as fast.
  - Shells go 40 px/s, Zigzag Lava Bubbles 14, bones and baseballs 21,
    magic 28, and Super Koopas 21. Swimming Cheep-Cheeps, Blurps, Boos and
    bubbles go 7 (the game's 1/2 px a frame); red Paratroopas, Boo Buddies,
    Swoopers and the 1-up 14; Cheep-Cheeps flying past 21–26. Torpedo Ted
    picks up speed at the game's rate to its 28.
  - **Up and down**, everything moves at the game's speed × 0.695
    (`UP_SLOWDOWN`, the fourth root of 7/30), and so falls under the game's
    gravity × 0.483 (its square, `AIR_SLOWDOWN`): 326 px/s/s for sprites and
    for Mario holding jump (SMW: 3/16 px a frame each frame). Things stay in
    the air 1.44 times as long as in the game, and arcs come out half as wide
    as the game's rather than 4.3 times narrower. Nothing falls faster than
    the game's 4 px a frame (1 px in water), slowed alike, and he sinks down
    a pipe at the game's 1 px a frame, slowed alike. Where the game has its own gravity,
    so does the panel: Mario's bounces off things fall at his let-go gravity
    (twice as hard), a flying Cheep-Cheep falls at a third of it, a Thwimp rises
    slowly and drops fast, and in water everything falls at a third of it.
  - **Water and ice:** under water, enemies move across at 3/4 of their speed
    (a Dry Bones in Vanilla Fortress), as in the game. On ice, a Koopa out of
    its shell slides twice as far.
  - **Heights** are the game's, where they fit; where not, one rule
    (`fit_height`): only as high as keeps the bottom half of the thing on the
    panel. No single percentage of the game's heights works (they run from
    2.7 px to 162, and the small ones already fit), but this cap does. So a
    16 px tall star, Monty Mole, Thwimp or knocked-out enemy goes 17 px up
    (the game's 33, 67, 96 and 24), and a 28 px Chuck's clapping jump 11 (43).
    A Chuck's little hop (2.7 px), a shell-less Koopa's hop (11) and Mario's
    bounce off a Spiny's back (12) are the game's own. Arcs planned around
    the hero take what they need instead: his own jumps, his straight-up
    bounces (as high as his jump peaked), and things passing over him.
  - **Animation:** each runs at the game's own rate, counted in its frames
    (`frames()`), but never quicker than the panel draws (20 frames a
    second). Walkers step every 8 game frames (0.13 s), a squashed Rex,
    Monty Mole, Mechakoopa, kicked shell, Swooper, Super Koopa, Torpedo Ted's bubbles,
    Bowser's fireballs and a Koopaling's taunt every 4, a Chuck charging
    every 2, Blurps and Boo Buddies every 16 (an enemy's `anim`, if not 8).
    Mario walks at 6 frames a step, runs at 3, races on ice at 2, and plods
    on the seabed at 8 (9 here; see below); he spins in 2 frames a quarter turn and flashes with
    the star each frame (4 at the end); his skid dust puffs every 4 frames.
    (SMW's; SMB1 and SMB3 have their own, in `games.py`.)

  Short timings stay close to the game's own seconds.

  **Each enemy's settings** (its speeds, timings, gaps, hops) are declared by
  its class in the code (`SETTINGS`, `spriteboard/mario/settings.py`), each with
  its default, its unit, what it means and, where the default isn't what the
  game has, the game's value and why. An entry in `mario.json` overrides any of
  them by its key, and says why under `"_why"` if its value isn't the game's
  for that one (an override with no reason is taken to be the game's: SMW's
  blue Koopa is quicker). What a class does differently that isn't a number (a
  kicked Galoomba arcs away) it says in `DIFFERS`. The studio's Sprites tab
  shows all of it for the entry you pick: every setting, its default, the
  game's, any override, and which aren't the game's and why.

  Things that differ from the game for the panel's sake that aren't one enemy's:
  - His swimming strokes are paced to his slowed swim (0.54 s, the game's
    0.27).
  - Anything the game animates quicker than 3 frames (his star flash, spin,
    ice steps, a charging Chuck) goes at the panel's 20 a second.
  - Mario's steps (`steps()`) are each held for a whole number of the panel's
    frames, rounded up: SMB1's walk at 5 game frames and SMB3's at 4 come out
    every 6 (2 of the panel's), SMB3's run at 2 every 3, and SMW's seabed plod
    at 8 every 9. A step that doesn't fit beats against the panel's 20 frames
    a second and shows 2, 2, 1 frames: a hitch in his stride.
  - His jumps start only as fast as gets him the height he needs (the game's
    start at 5 px a frame and are cut short by letting go).
  - Stomped things that fall (Super Koopas, Swoopers, Monty Moles, fish) just
    drop, as in the game.
  - Thrown things fly as the game works them out frame by frame, each game
    frame 0.024 s and each px across 0.336 px (so across is slowed as
    everything is, and up and down rising() and pull()). Across is slowed
    more than up and down, so things on the floor take long to go by: he
    hops as high as 44 px over a Fire Bro's fireball.
  - A Hammer Bro's hammer goes up only just off the top of the panel (the
    game's 36 px would hide it); a boomerang is let go 6 px over its Bro's head
    and Spike's ball flies 2 px higher than the game's, so both pass just over
    small Mario (who can't duck); a Buster Beetle throws from where its block
    comes down short of him; a Ptooie's head is drawn 3 px down over its
    leaves and its ball goes 0.3 as high.
  - Throwers hold a throw he'd have no way out of; Bros stop throwing when
    they wait to be stomped; Spike stops to throw; a Paragoomba doesn't start
    hopping while he's coming for it, nor where it'd come down near him.

  What follows the game:
  - **Arcs:** jumps and bounces are parabolas.
  - **Spin jumps:** a spin-jump kill goes straight through with no bounce,
    and every stompable walker can be spin-jumped into a puff (`"spin": true`).
    A spin jump off a Spiny's back bounces him up and over it.
  - **Shell-less Koopas:** one slides out of its shell lying flat
    (`naked_skid`), slowing to a stop, then sits dazed for a while (a blue
    one only briefly, `daze`). It hops as it comes round, and hops back into
    its shell.
  - **Chucks:** one throws 2 or 4 baseballs a volley.
  - **Wendy and Lemmy:** they sink back down their pipes twice as fast as
    they rise.
  - **Magikoopa:** he fades out in half the time he takes to fade in.
    His magic is the sheet's drawn spell: a circle, a diamond and a triangle
    circling each other (16 steps a turn, a step every 2 frames), all one
    color, red, green, yellow, blue (a color every 4 frames), as in the
    game. Cast close to Mario, it passes over his head and he ducks; the top
    of its turn is off the top of the panel. Cast from the far end of the
    panel, it's aimed at the floor just short of him and bursts in a puff of
    smoke where it hits (in the game the magic vanishes on touching anything
    solid). Either way it never touches him.
  - **Bowser's fireballs:** they zigzag as they fall, one about every third
    of a second.
- **Rip Van Fish** (`smw_rip_van_fish`, behavior `doze`, open water): swims
  in (`walk`), slowing, and settles on the seabed SAFE_GAP from the hero, dozes
  a few seconds (`sleep`) with its Z's (`zs`) rising over its head, then turns
  round and swims back off.
- **Spike Top** (`smw_spike_top`; Donut Secret 2, Vanilla Dome 1 and 2): crawls
  in like a Buzzy Beetle (the game's 30 px/s, so 7 here) but can't be stomped
  (`spiky`, like the Spiny): the hero spin-jumps off its back, lands behind it,
  and it crawls on. In the game it crawls round blocks, walls and ceilings
  too; the panel only has the floor.
- **Swooper** (`smw_swooper`, behavior `swoop`; Vanilla Dome 1 and 2): hangs
  from the top (`hang`) 24–40 px from the hero for a second or so, then dives
  at him, its fall slowing to nothing while it picks up speed across (the
  game's 128 frames, `swoop_time`, and its 60 px/s, slowed to 14). It
  levels out just off the ground and flies on at him like a Bullet Bill, and
  he stomps it (`"stomped": "fall"`: it drops away). It's too slow to jump
  clean over (it would take longer to pass under him than any jump keeps him
  up), and too slow to wait for: he takes off while it's still clear of his
  side and steers in onto it.
- **Monty Mole** (`smw_monty_mole`, behavior `mole`; Cookie Mountain, Yoshi's
  Island 2): the dirt mound (`dirt`) shakes 26–36 px from the hero for the
  game's 32 frames, then it bursts out in a hop (`out`), four bits of dirt
  (`chunk`) flying, and runs at him (the game's chasing kind tops out at
  90 px/s, here 21). He stomps or spin-jumps it. Or (`wall`, 60% of the
  time: the levels have 21 of the game's ledge kind to 14 ground ones) it's a
  clod in a wall 4-6 px up (`wall` frames) that shakes, bursts (`wall_chunk`
  bits) and it leaps out (`wall_pop`) and drops to the ground. The game also
  has a kind that hops along without chasing; that one isn't used.
- **The stomp bounce:** off anything, the game bounces Mario up at 3 px a
  frame. Off a Buzzy Beetle's shell or a flipped Galoomba he comes down just
  beside it (`KICK_GAP`), the side he came from, then kicks it. Off anything
  knocked away he goes straight up and down.
- **The star** (`star` under `games` → `SMW` in `mario.json`, `chance` of an
  ordinary enemy's turn): it bounces in from the side the hero isn't at, and
  he goes to meet it. With it he flashes through the colors (`STAR_FLASH`,
  more slowly near the end) and for `STAR_TIME` s runs straight into anything
  about on foot (shells and enemies walking off included), which flips over
  and falls away. Enemies come thick and fast meanwhile. It only comes when
  there's time for all of it before the next minute's enemy, and not under
  water.
- **Bowser's room** (its mix: his fireballs and Mechakoopas): the fireballs
  come down as in the game. The first lands on a floor tile (a multiple of 16
  across the 256 px room) and each next one 32 px on, wrapping round, one every
  32 frames, 12 in all. Each burns 128 frames, then puffs away in 31. They all
  share one 32 px spacing, so the hero steps into the 16 px gap between two
  first. A Mechakoopa (`smw_mechakoopa`) walks at a walker's pace; stomped,
  it's knocked flat with its key turning (`knocked`) till he kicks it away.
- **Chucks** charge in from the far edge (`run`), then one of:
  - pitch baseballs over the hero's head (he ducks);
  - as a Clappin' Chuck, two little hops and a higher one with a clap at the
    top, a few times (`clap`; the game's high hop is only when Mario's well
    above him, and too tall for the panel);
  - as a Puntin' Chuck, punt a football or two (`punt`, `kick_star`,
    `football`) in one big bounce clean over the hero and on off the far side
    (the hero waits at the far edge first, for room);
  - as a Lookout Chuck, stand looking round (`look`, his head sweeping
    across).

  Then he charges back off.
- **The clock** uses each game's own digits in its scenes, over the `clock`
  size set in `config.json`, drawn just as the game draws them and nothing
  added: all three come out 7 px tall, in the sheet's white. They're cut from
  each game's font sheet when the scenes load (`"digits"` in `mario.json`'s
  `games`: the sheet, its white as `fill`, its black as `outline` if the font
  has one, and a box per digit, outline included), so none of the games'
  pixels are in the code; without the sheet, that game's scenes keep the
  clock's own digits.
  - SMW: its HUD digits (the white row of the Fonts sheet: a 5 px fill with
    2 px strokes) in the sheet's own black outline, with a colon that sits
    within the digits rather than the sheet's taller one.
  - SMB1: its font's digits (the top row of the tilemap box on the "Title
    Screen, HUD and Miscellaneous" sheet: 7 px, 2 px strokes), bare, as the
    game has them. The font has no colon, so it's two 2 px dots. They sit
    where the others' outlines reach, so all three line up in the corner.
  - SMB3: its font's digits (the top row of the "HUD & Font" sheet): a 5 px
    fill in the sheet's own black outline.
  - The colon and the blank between blinks are our own (`font.HUD_EXTRAS`),
    sized to each game's digits, and outlined like SMW's and SMB3's digits.
- **Ducking**, he stays facing as he was till it's past.
- **Running, swimming, ice** (`run` and `swim` in `characters.json`, from the
  top two rows of SMW's Mario sheet):
  - He runs off the panel at the end of a scene (`RUN_SPEED`) and after
    enemies with the star.
  - Under water he stands and walks on the seabed, slowly (`SEABED_SLOW`: the
    game's 30 px/s against 75 on land), and now and then swims a stretch
    (`SWIM_TRIP`), on and off the panel too, a little faster (`SWIM_SLOW`).
    He never skids in water (the game only skids on land). Each stroke lifts
    him a few px off the seabed (`SWIM_KICK`, easing off by `SWIM_DRAG`) and
    he sinks back (`SWIM_SINK`), the same shape as the game's swim at a
    fraction of its height. He strokes again only once he's back down, and
    stays down while anything passes over him. Going up off the seabed for a
    stomp (or off a head) is a stroke too, from the frame he leaves the floor,
    never a jump, and there's no spin jump in water (any button's a stroke).
  - On ice (`"slippery": true` on a level: Donut Secret 2 and Awesome, the
    picker starting new SMW ones from the game's own level table,
    `smw.SLIPPERY`; or a scene's own `"ice"`, see above), he
    picks up speed slowly with his feet going twice as fast as he's moving,
    and slides on when he stops (not with an enemy close).
- **Leaving by a door or pipe** (`"exits": [[kind, x, width], ...]` on a level,
  on the stage sheet; `"door"` or `"pipe"`, its mouth level with the floor):
  when one's all in view, he mostly leaves by it (`EXIT_CHANCE`). He walks to
  its middle. Down a pipe he faces out of the screen (`pipe` in
  `characters.json`) and sinks out of sight (`PIPE_SINK`; the game takes 32
  frames). At a door he looks up (`look_up`, as the player presses up to open it)
  for `DOOR_HOLD` (the game then plays the door sound). Then the screen fades to black and back
  (`FADE_TIME`; the game takes 30 frames each way) with the clock still
  showing, and he walks on in the next scene from either side. Doors: Donut
  Secret House (1/3) and Valley Ghost House (2/3). No scene has a pipe with
  its mouth at the floor yet.
- **The star** carries on into the next scene with whatever time is left.
- **Red Paratroopas** can be the enemy timed to the minute: one flies in to
  hover short of him in time for the first stomp to land on it.
- **Red Paratroopas** (`"behavior": "hover"`; `wingless`: what it is without its wings) fly in low
  and hover SAFE_GAP short of the hero, all in view. Three stomps see one
  off: the first takes its wings and it drops as a red Koopa that walks at him
  (he bounces back clear), the second knocks it out of its shell, and he
  always kicks the shell after it. Or he runs into it with the star. None
  come in just before the quiet spell ahead of the minute.
- **Castles and ghost houses** (where the game has them):
  - **Bony Beetles** (Ludwig's Castle 1, Vanilla Fortress 1) walk like Dry
    Bones, and every 512 frames stop and put their spikes up for 96 (he
    waits: they can't be stomped then, and a timed one never does);
    stomped, they fall into a heap and get up again.
  - **Fishbones** (Vanilla Fortress 1, under water) swim past over his head
    in spurts, wagging their tails as they speed up and now and then
    blinking (the game's 48 frames speeding up, 48 easing off).
  - **The Fishin' Boo** (Choco-Ghost House 1): only its flame on its line
    shows (the Boo is off the top). It chases him as in the game, so it
    swings back and forth over his head (he ducks), and after a while it's
    reeled up out of sight (the panel's).
  - **Net Koopas** (Iggy's Castle 1, Ludwig's Castle 3) climb the fence (a
    red one at 1/2 px a frame, a green one at 1), only where the scene shows
    it (the level's "nets": [x0, x1, y] on the stage, y the mesh's bottom row):
    in front of it, facing away, over his head (he ducks; on so low a panel
    only their legs show), or behind it, facing out, behind him. Where the
    fence stops short of the far side, one climbs in to its end, turns round to
    the fence's other side and climbs back out (the sheet has no turning
    frames, so it just swaps sides). The game turns one round once the middle
    of its body (its side check, 16 px down its 32) would leave the mesh, so it
    can hang half below the fence's edge. Ludwig's fence shows only its edge,
    across the top, so there they come down that far, but stop 2 px over him
    ducked, and he ducks whichever side of the fence they're on: their legs
    and the bottom of the shell show.
- **Para-Goombas and Para-Bombs** (Chocolate Island 5) float down on their
  parachutes a way off from him, swinging as in the game (1 px every 2
  frames down), and once down they're a Galoomba or a Bob-omb.
- **The star** comes at most once a scene, and while he has it only enemies
  on foot come in (SMB3's throwers count: he runs into them). With the minute near, he kicks a shell rather than wait
  for its Koopa to get back in.
- **Effects** (bottom left of SMW's Mario sheet, in `characters.json`): a
  little puff of `dust` at his feet as he skids round, the `kick_fx` burst
  where his foot meets a shell or Galoomba (the one for the way he's
  kicking), and SMW's own air bubble under water (`bubble` under `games` →
  `SMW` in `mario.json`), rising from his mouth at his height.
- **Making room:** a Cheep-Cheep's bubble, a Thwimp and a Rip Van Fish need
  room to one side of him; standing mid-panel, he steps over first.
- **Looking up:** SMW's Mario and Luigi have a look-up pose (`look_up` in
  `characters.json`), for Bowser's fireballs coming down and for anything
  hopping or flying well clear over his head (a Paratroopa's hop).
- **Ducking:** SMW's small Mario and Luigi can crouch with their caps pulled
  down (`duck` in `characters.json`: 14 px tall instead of 20). Whenever
  something passing by is over him and low enough to touch his head standing,
  he ducks till it's past: the swimming Cheep-Cheep (17 px up, planned for
  SMB's 16 px Mario) and the shots thrown over him. A Paratroopa's
  hops are long enough to clear him standing: he doesn't turn or duck, just
  looks up as it bounces over. The puff of smoke
  a spin jump leaves is the Mario sheet's own (Smoke, under Other Sprites and
  Effects). On the enemy sheets each frame sits in a teal
  (0, 192, 192) box on green (0, 158, 0); both are see-through. Darker teals
  are real colors (the Buzzy Beetle's shell). A new SMW level's `enemies`
  come from where the game puts its own (`smw.default_enemies()`, from the
  Lunar Magic table): Yoshi's Island 1 gets Rexes and Bullet Bills. Stages
  whose enemies aren't cut yet (Chucks, Podoboos, Piranha Plants...) get
  Boos in ghost houses, Dry Bones in castles, else Goombas and Koopas.
  `smw.KINDS` says which kind stands in for which SMW sprite.

## Picking scenes: the scene picker

`.venv/bin/python tools/scene_picker.py`, then open http://localhost:8765
(SMB1, SMB3 and SMW: switch with the buttons above the map list).

- Pick a map on the left. Its scenes from `mario.json` show as boxes; the
  preview on the right is the scene as the panel draws it, with Mario
  standing on the red ground line.
- Add scene (or double-click an empty spot on the map) adds another scene;
  drag a box to move it. Boxes sit on the map's 16 px tile grid across. Snap
  to surface drops a box onto the nearest thing Mario can stand on (hold Alt
  to place it freely). Left/right arrows move a tile, up/down nudge 1 px
  (Shift: 8), Delete removes, Tab steps through.
- Walk from / to set where Mario may wander in the window (0–48).
- For a new map, check the map sky (the color made see-through and drawn
  behind the scenes: pick the open sky, not water).
- SMW maps have no map sky to pick: the map's background, sky color and nudge
  are shown here, and changed in the Sheets tab ("This map", and per place on the map:
  an area's background, sky and nudge, with a small preview; "Pick from the
  backgrounds…" shows each background whole). The preview here animates
  animated backgrounds.
- Water (none, under water, wading with the row its surface is at, or in a
  waterfall) and ice (none, all the floor, or stretches like `32-64, 0-16`)
  are set for the selected scene (a new scene starts with the selected
  one's), so a level can mix them. The preview shows the surface and the
  ice as cyan lines.
- On a map with a moving part (SMW; see "Moving parts in scenes"), the map view draws
  the part and the scene's **Moving part** row places it: Show it, a slider, a number.
- Save writes the level's `pieces`, `top`, `sky` (not SMW's), `underwater` and `slippery` into
  `mario.json` (new levels get goombas and koopas); Build scenes runs
  `tools/build_scenes.py`. Then deploy as usual.

### Moving parts in scenes

Some SMW levels have a layer that moves in the game: stone slabs that slide in and out
of a castle room, pillars that rise and fall, the tide in Mondo 1-2. Each is a **moving
part**: an image the same size as its map (`"role": "moving"` in `games.example.json`),
drawn in the map's own coordinates at rest, that the game shifts as a whole along one
axis. A still scene needs only one number for it, its offset along that axis. Nothing
here is animated, except SMW's water (see "The water" below): the board draws the
built scene as it is.

- **Where its motion lives.** The part's own `sheets` entry has a `"motion"`: `of` (the
  map it moves over), `kind` (`slide`: a solid layer-2 stage part; `tide`: water rising
  and falling; `still`: never moves, like a backdrop or a water overlay whose surface is
  fixed), `layer` (`behind`: under the stage's own pixels, over the background; `front`:
  over everything, as water is), `axis`, `range` and `start` (where the game has it when
  the level loads), an optional `path` (Donut Plains 2: the game's offset by camera x), an optional `drift` (a front part's texture sliding across, px a game frame: the water) and
  an `about` sentence. The numbers come from the game's disassembly. Edit it in the
  Sheets tab (select the moving part; Save motion goes to `games.json` or the repo's
  `games.example.json`, like the map settings).
- **How a scene places it.** A scene on that map can say `"moving"` in its own settings
  (the 5th item of its piece in `mario.json`): a number (its offset), `false` (the part
  left out), or nothing (the part's `start`, which is what the game shows). In the Scenes
  tab the map view draws the part (toolbar **Moving part** box) and the scene form has a
  **Moving part** row: **Show it**, a slider over the range with ticks at its ends and at
  the start, **Where the game starts it**, and, for a part with a path, **The game's,
  here**. The map view and the 64x32 preview follow the slider; a scene whose part isn't at
  its start is tagged in the list (`moving +48`).
- **What the build does.** `tools/build_scenes.py` draws the part into the built scene:
  `behind` into the scene's background (so the stage's opaque pixels still cover it),
  `front` into the stage's tiles it covers (cut from the map with the part over them), unless it's
  a water part (below), which the board draws itself. A
  part that is solid changes where the floor is: set the scene's walk range and top
  against what you see. Every scene on a map with a part shows it now (at its start)
  once built again; the board itself reads nothing new except for the water.
- **The water.** The four SMW levels with a water layer (Mondo 1-2's tide; Cookie Mountain's
  sub area, Vanilla Secret 3 and Yoshi's Island 4, whose surface never moves) have a `front`
  part with a `"drift": -1` in its motion: px a game frame its texture slides across relative to
  the stage (left: the game's layer 3 scrolls one pixel a frame, all the time, whatever the
  camera does; its ripples repeat every 16 px). Such a part isn't baked into the scene's
  tiles: the scene in `scenes.json` has a `water` entry (the part's 16 px column of
  rows, in `SMW/scene-water.png`, with the image's checkerboard of see-through water
  turned into smooth half-transparent water; where its surface is at rest; where it starts)
  and `scene.py` draws it in front of the stage, the enemies and the hero, tiled across and
  drifting, slowed like the fish layer (the game's 60 px/s is 14 here). He doesn't swim in it: in
  the game this layer is only a picture in front of him, and he walks and jumps as on dry land.
  A scene's `moving` places it as before (`false` leaves it out; without one, still: at the
  part's `start`, its ripples drifting). For a `tide` part (Mondo) a scene can also say
  `"tide": [upper, lower]` (offsets in the part's range, upper < lower): its water then rises
  and falls between them at the game's pace (`spriteboard/mario/tide.py`: 1/4 px a game frame
  after a 16-frame ramp, five seconds at each end, up first, slowed like everything that moves
  up and down), starting at `moving` (or the part's start, held inside the limits). In the
  Scenes tab the Moving part row of a tide part has **Rises and falls** and its upper and lower
  fields, with the high and low tide drawn as two lines on the map; the list tags the scene
  `tide 0–112`. The Sheets tab's motion form has the part's **Drift**.
- **3-8's water.** The floating level's water (`floating.py`) is drawn in front of the floor's
  blocks and the scenery, behind the hero and the enemies. A 3-8 scene can say
  `"tide": [upper, lower]` too: the map's y of the water's surface at its highest and lowest (it's
  `PosV + 160`, the game's own range 305 to 399). Every rise and fall then turns at those two
  limits at the game's speeds, none at random, and rests at the lower one; without a `tide`
  the scene keeps its random rises. In the Scenes tab a floating level has a **Water** row with
  the same checkbox and fields, and the two limits are lines on the map.

## Checking it: the simulations

Two scripts run the scene without the panel, faster than real time. Both are
for SMW unless given `--game SMB1` or `--game SMB3`, and give the same run
every time:

- `.venv/bin/python tools/check_scenes.py [--game G] [trials]` sends every
  enemy in every scene's mix in, a few times each, and flags anything odd:
  never comes in, touches the hero (any of it drawn over any of him, short of
  a stomp), a thrown shot hits him, he gets stuck, or
  it's still going after 30 s.
- `.venv/bin/python tools/check_sync.py [--game G]` runs the scenes for an
  hour and a half, evening and morning, and counts each minute change as
  landed by a stomp (and how long after the minute) or caught up late, and
  names the latest ones. Every minute should land by a stomp.

Run both after a change to how anything moves, before deploying. For a change
meant to look the same (moving code around), `tools/golden.py record` before and
`compare` after checks that every frame is drawn exactly as before. See
docs/DEVELOPING.md for how the code is laid out and how to add things.

## Demo: checking every scene and enemy

`demo.py` is a separate test program:

- `demo.py scenes` shows every scene in turn with its number in the top-right
  corner, and prints it (`scene 37: 2-3, x=1156`), so a scene can be referred
  to by number. Numbers follow the order in `mario.json`.
- `demo.py characters` runs each enemy, in each of its colorings, through
  being dealt with.
- While it runs, type (each followed by Enter): nothing for next, `b` for
  back, a number to jump, `p` to pause, and `q` to quit. `--seconds N` sets the time per scene, `--start N` where
  to begin, and `--sheet out.png` draws every scene into one numbered image
  instead.

On the Pi, stop the sprite board first, since only one program can drive the
panel:

```bash
sudo systemctl stop spriteboard
cd ~/spriteboard && sudo .venv/bin/python demo.py scenes
sudo systemctl start spriteboard
```

## Layout

| Path | What |
|---|---|
| `main.py` | Entry point: panel or emulator, clock, main loop |
| `demo.py` | Test program: every scene numbered, every enemy's defeat |
| `studio.py`, `studio/` | The studio: a local web app to watch and steer the board (Live), pick scenes (Scenes), place frames (Sprites), say which file is which sheet (Sheets), arrange each game and browse its images (Games), tune each game (Moves), and set up, deploy and restart the board (Settings, the gear) |
| `spriteboard/sprites.py` | `Sprite`: an image, drawn as it is or mirrored |
| `spriteboard/catalog.py` | Every sprite by name (`smb1_mario`, `smw_koopa_red`): one lookup for the characters and the enemies, and their frames cut from the sheets |
| `spriteboard/sheets.py` | Finds a sheet by its ID (through `sheets.example.json` and `sheets.json`) and cuts characters out of it |
| `spriteboard/sprites/` | `mario.json`, `scenes.json` and `characters.json` (where everything is on the sheets) |
| `sheets.example.json` | Which file each sheet ID is, as named here; your own `sheets.json` goes over it |
| `games.example.json` | Each game's name, images folder and page, its levels by world and its groups of look-alike levels, with their enemy pools; your own `games.json` goes over it |
| `spriteboard/mario/levels.py` | Reads the level catalog (`games.example.json`, then `games.json`) and its areas, and says what a scene is like (its group and facts) |
| `tools/level_editor.py` | The studio's Sheets tab, the places on a map: saves a stage's areas into `games.json` or `games.example.json` as text (leaving the rest of the file alone), and an SMW map's own background, sky and nudge into the image's entry in the same files |
| `spriteboard/sprites/SMB1/`, `SMB3/`, `SMW/` | Each game's sheets (not in the repo), laid out alike: a folder per kind (`Playable Characters/`, `Enemies & Bosses/`, `Miscellaneous/`, `Tilesets/`, `Overworld/`, `Backgrounds/`, and SMW's `NPCs/`), and `Stages/` with a folder per world (`World 1/`, `World 1 - Grass Land/`, `Yoshi's Island/`) holding the level maps, named `... - <world> Stages - <level>.png` (only needed where you cut scenes). What's at a game's top is built by `tools/build_scenes.py`: `SMW/scenes.png`, `SMB3/scene-tiles.png` (and `SMW/scene-tiles.png`, if a stage tile is on no sheet) |
| `spriteboard/scene.py` | The base scene: the panel's size and the clock |
| `spriteboard/mario/` | The Mario theme: the scene, the hero, the enemies (a class per behavior), the planners, each game's tuning (see docs/DEVELOPING.md) |
| `spriteboard/font.py` | Clock digits: our own 3×5 (small) and 5×7 (large); the games' own, once cut from their font sheets |
| `tools/build_scenes.py` | Rebuilds `scenes.json` (scenes as tileset tiles) from the level maps |
| `tools/scene_picker.py` | Local web tool for choosing scenes by dragging boxes over a map |
| `tools/sheets.py` | What sheets are here and what each adds; opens the games' pages |
| `tools/sheet_mapper.py` | The studio's Sheets tab: which file is which sheet |
| `tools/game_editor.py` | The studio's Games tab: a game's details, worlds, levels and groups saved into `games.json` or `games.example.json` as text, the image browser's data, and giving an image a place |
| `tools/sprite_picker.py` | The studio's Sprites tab: reads and writes where frames are on the sheets, and replays an enemy |
| `tools/tuning_editor.py` | The studio's Moves tab: each game's tuning, yours and the repo's over the code's |
| `tools/impact.py` | What a change would do (a game's value, an enemy's entry): every run it reaches, before and after, on all cores |
| `tools/smw.py` | SMW's backgrounds, stage list and default pairings, shared by the build and the picker |
| `tools/lunar_magic.py` | Reads a Lunar Magic level export into `tools/smw_levels.json` (each stage's level number, background, sky and enemies) |
| `tools/site_settings.py` | The studio's Settings page: `config.json` and `.env`, deploying to the Pi and restarting the service (also a command line) |
| `config.example.json`, `.env.example` | The board's settings and where it runs, with every key; copy to `config.json` and `.env` |
| `deploy/spriteboard.service` | systemd unit for the Pi |
| `deploy/season.sh` | An example for a panel shared with another program: one setup's switch between this and a sports scoreboard, by season (see Sharing the panel) |

## The studio

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python studio.py                 # --config config.preview.json: all three games
```

Then open <http://localhost:8890> (`--port` for another; it only answers this
machine unless you give `--host 0.0.0.0`). The studio's Live tab is the panel at its real pace,
with controls: pause, step a frame, ×¼ to ×16, any scene (numbered as
`demo.py` numbers them), walk off now, send in an enemy, the everyday loop on
or off, the time, the clock's rate, and which games' scenes are in. The
readout shows the scene's water and ice. Keys: space plays and pauses, →
steps, n and b go to the next and previous scene. The engine only runs while
the page is asking for frames, a short batch at a time, which the page plays
on its own clock; so the picture never runs fast, and leaving the page pauses
the board. It keeps no playlist, so it doesn't touch `.playlist.json`.
The Scenes tab is the scene picker (below), served by the studio under
`/scenes/`; when you go back to Live, it reloads the scenes if the picker saved
or built anything.

The Sprites tab places each character's frames (`characters.json`) and each
enemy's (`mario.json`'s `enemies`) on its sheet. Pick one from the list: its
frames are boxed on the sheet, a color per group (walk, squished, shell...).
Click a box to select it and drag it, or nudge it with the arrows (shift: 8
px; alt+arrows resize it, which gives it a size of its own); drag on the sheet
to draw a new frame into the selected group, or double-click to drop one the
entry's size. The form keeps its name and a preview of the selected group (at
about the game's rate) on top, and the rest in tabs: **Sheet** (the sheet,
frame size, facing), **Frames** (the groups, each saying what it's for, the
ones its class can draw as slots to add, the indoor colors), **Colors** (the
see-through colors, and swapped colors, `recolor`, picked off the sheet or from
its palette) and **Behavior** (an enemy's moves and settings, with a replay of
it against Mario that runs again as you drag a setting's slider, marks in
red anywhere it touches him, and logs what Mario decides and why, with the
numbers and links to the values behind each). Save checks every frame is on the sheet and
writes only that entry. "Save to" says where: **my sprites.json** (the
default) keeps only what differs from the repo's entry in your `sprites.json`,
so the repo's later changes to the rest still reach you; **the repo's entry**
writes `characters.json` or `mario.json` itself (an enemy's lines, the rest of
the file as it was) and takes it out of your `sprites.json`. The browser
remembers which. A sprite of yours is marked ● in the list, and its form says
what your `sprites.json` changes, with "Back to the repo's". "Save and try in
Live" then sends it into the Live scene (an enemy walks on; a character takes
over the scene). "New enemy" and "New character" start one from scratch.

The **Moves** tab is each game's tuning (`spriteboard/mario/games.py`) side by
side: Mario's speeds and moves, gravity, water, ice, enemies, the star. Each
value says what it's for, where each game's number comes from, and which
enemies go by it; SMB1 and SMB3 use SMW's where they don't set their own. A
change waits, pinned at the bottom, while it's checked: every enemy in every
scene it reaches is run as things are and with it (and each level over a
minute change), and the report says what gets worse (it touches Mario now,
it's no longer stomped, the clock misses the minute), what gets better, and
what only moves (stomped 0.2 s sooner on average...); an enemy in it opens in
the Sprites tab, replaying that very run. Save puts it in your `tuning.json`
(not committed) or the repo's `mario.json` (its game's `"tuning"`), and Live
is rebuilt with it. An enemy setting whose default is its game's links there.
Behavior in the Sprites tab has the same check for an enemy's settings as
edited ("What would this change?": its own scenes).

Its Effects are each game's air bubble under water (`mario.json`'s `bubble`,
every game's unless the game has its own under `games`, as SMW and SMB3 do),
its splash at the water's surface and waterfall spray (SMB3's `splash` and
`spray`, SMW's `splash`), and its puff of smoke (SMB3's `puff`). A bubble is one frame, in a group called bubble; a splash or spray is
one group named for it (a frame a step), or groups step1, step2... (each step
one frame, or a choice of frames picked at random). The preview plays them at
the board's rate. "New effect" gives a game one of its own.

A name is its game, then what it is: `smb1_mario`, `smw_luigi`, `smb1_goomba`,
`smb3_cheep_swim`, `smw_koopa_red`, `smw_net_koopa_green` (Save refuses one whose
name doesn't start with its sheet's game). The list has them by game, without
the prefix: its characters, then its enemies by family. An enemy's `"family"` names the character it's a
form of, so SMW's Koopas (each color walking, the Paratroopas, the net Koopas)
are under Koopa, whatever their color or way of moving. Only the picker reads
it; the board still treats each entry as its own enemy. Set it in the form's
Family box.

The older way, the emulator's own view:

```bash
.venv/bin/python main.py --time 11:58
```

Then open <http://localhost:8888>. That's the emulator's browser view, set up
in `emulator_config.json`.

To see it with all three games (SMB1, SMB3 and SMW), add `--config config.preview.json`
(or start the `panel-preview` entry in `.claude/launch.json`, which opens it at
noon).

Useful flags: `--time HH:MM`, `--date YYYY-MM-DD`, `--speed N`,
`--cast smb1_mario,smb1_luigi`. `--snapshot out.png`
writes a single frame, scaled up 10×.

## Adding characters from a sprite sheet

Give the sheet an ID (`<game>/<kind>/<name>`, e.g. `smb1/characters/mario`), say
which file it is in `sheets.json` (or the studio's Sheets tab), and add an entry
to `characters.json` with that ID as its `sheet`: the frame size, the sheet's
background color (made transparent), and the top-left corner of each frame.
`stand` is required; `walk` (a list, played in a loop), `skid` and `jump` are
optional. Frames should face right. Sprites up to 16 px tall fit best: the clock
takes the top 8 rows.

## Sprite sheets: whatever you have

The sheets aren't in this repo. They come from The Spriters Resource:
[Super Mario Bros.](https://www.spriters-resource.com/nes/supermariobros/),
[Super Mario Bros. 3](https://www.spriters-resource.com/nes/supermariobros3/) and
[Super Mario World](https://www.spriters-resource.com/snes/smarioworld/) (or
anywhere else: a sheet laid out the same way works). The site doesn't take
scripts, so the downloading is yours, in a browser:

```bash
python tools/sheets.py open SMW        # the game's page in your browser (SMB1, SMB3; all three if none)
python tools/sheets.py status          # what's here, what's missing, what each would add (--all: every sheet)
```

The board's JSON never names a file. Every sheet has an ID
(`smw/characters/mario`, `smw/enemies/goomba-bob-omb`, `smw/stages/yoshis-island-1`),
and a map says which file each one is, by its path in your sprites folder
(`spriteboard/sprites/`, or `sprites_dir`; see Settings):

- `sheets.example.json` is this repo's associations: the names and layout used here (each
  game's folder, then the sheet's kind as the downloads are grouped, then the
  stage maps by world). It's the layout to follow.
- `sheets.json` (not committed) is yours, read over it: only the sheets you've
  named differently, or keep somewhere else (a `null` says a sheet has no image). A
  sheet ID has an image or it hasn't.

The studio's **Sheets** tab writes `sheets.json` for you. It lists the stage maps by
level (a level with several images opens to list them; one with none says so),
then every other sheet by kind, with whether it's here and what it adds (heroes,
enemies, levels). Pick one and it shows its image (or "No image yet") with **Choose an image…** and **Remove** buttons:
the image browser (the same one as the Games tab's) shows the game's images
folder as a tree of thumbnails. Pick one to see it with the boxes the board cuts
from that sheet drawn over it (on the sprites if it's the right file, off them if
not), then **Use** it. No sheet is required, and nothing guesses file names: what
the board hopes for is what the catalog and the sheets name, and an image is
optionally tied to them. An SMW map is drawn over its background (the toolbar's
**Background** box), with each area's own over it; a moving part of a level is
listed under the level; selected, it shows its **motion** (below) and is drawn over its
map at an offset you set with a slider, to check it lines up. A map that has one gets a
**Moving part** box in the toolbar that draws it at its start.

The studio's **Games** tab keeps each game's details (its name, images folder and
Spriters Resource page), its worlds and levels in order (rename, add, move, take
out: a level that mario.json or an image uses stays), its groups of look-alike
levels and their enemy pools, a read-only list of its enemies and heroes, and the
image browser, where clicking an image says what it's for. An image can be
given to a sheet ID (`sheets.json`), or made the map of a level that has none:
that makes a sheet ID (`smb3/stages/<level id>`) and notes the level in the
catalog's `sheets`.

A sheet of yours that isn't laid out like the one here (Luigi on his own, a
Goomba without the Bob-omb, another site's rip) needs its sprites described
your way: `sprites.json` (not committed) is read over the repo's entries, by
name. Each entry's keys replace the repo's: `sheet`, `frames`, `size`,
`transparent`, `recolor` (`[[from, to], ...]` colors swapped, as SMW's Luigi
is Mario in Luigi's colors); a `null` takes one out. A character or enemy goes
by its name, an extra by what it is (`smoke`, `bubble`, `SMW splash`,
`SMW digits`):

```json
{"sprites": {
  "smb1_luigi": {"sheet": "smb1/characters/luigi", "frames": {"stand": [0, 0], "walk": [[16, 0], [32, 0]]}},
  "smw_luigi": {"recolor": [[[80, 0, 0], [0, 80, 32]]]}
}}
```

(with `smb1/characters/luigi` named in `sheets.json`).

`SMW/scenes.png`, `SMW/scene-tiles.png`, `SMW/scene-water.png` and `SMB3/scene-tiles.png` (the
`.../built/...` IDs) aren't downloads: `tools/build_scenes.py` builds them from
the other sheets, and without them those scenes are cut from the level maps
instead.

Every sheet is optional. The board uses what it finds and leaves the rest out:
an enemy whose sheet isn't there never comes in, a scene whose tiles aren't
there is cut from its level map instead (or left out, without that either), and
the 1-up, the star, bubbles, splashes, puffs and the games' clock digits are
each skipped alone (the clock falls back to its own digits). A level whose
enemies are all missing gets stand-ins: whoever's on foot from the same game,
else from any game. It takes one level, one hero and one enemy (one SMW level
map, the Mario sheet and the Goomba & Bob-omb sheet is enough); with less, the
board shows just the clock, the log says what it found and where it looked, and
the studio's Live tab says so and points to the Sheets tab.

## Settings

The board reads `config.json` (`main.py --config` for another file; it isn't
committed). Copy `config.example.json` to start, or set it in the studio's
Settings page (the gear, top right), which writes the same file and keeps any
key it doesn't know. Every key is optional:

- `timezone`: the clock's, e.g. `"Europe/London"`; without it, the machine's own
  (so set the Pi's, `sudo raspi-config` or `timedatectl`, or set this)
- `sprites_dir`: the folder your sprite sheets are in, instead of `spriteboard/sprites/`
  (e.g. `"~/sprite-sheets"`); the paths in `sheets.json` are inside it. See Sprite sheets above
- `clock`: `{"size": "small" | "large", "corner": "top-left" | "top-right" | "bottom-left" | "bottom-right" | "top-center"}`;
  the default is small, top-left
- `cast`: which characters walk in SMB1's scenes, e.g. `["smb1_mario", "smb1_luigi"]` (the old names, `mario` and `luigi`, still work)
- `games`: only these games' scenes, e.g. `["SMW"]` (all of them if not given)
- `dark`: hours when the panel is blank, e.g. `["23:00", "06:30"]`
- `panel`: the rpi-rgb-led-matrix driver's options: `gpio_mapping` (`"adafruit-hat"`
  by default; `"regular"` for a panel wired straight to the GPIO), `gpio_slowdown`
  (4: lower for older Pis, higher if the picture flickers) and `brightness` (1-100, 60)

Where the board runs is in `.env` (not committed either; `.env.example` has
every key), for the Settings page and `tools/site_settings.py`:

- `SPRITEBOARD_MODE`: `auto`, `dev` or `pi`. Run on your computer (`dev`), the
  Settings page deploys to the Pi and restarts the service there; run on the Pi
  itself (`pi`), it restarts the service and shows its status and log. `auto`
  works it out (a Raspberry Pi says so in `/proc/device-tree/model`).
- `PI_HOST`, `PI_USER`, `PI_PATH` (`spriteboard`, from that user's home),
  `PI_SSH_HOST_KEY_ALIAS` (only if the Pi's host key is known by another name):
  where to deploy to. ssh has to log in without a password (`ssh-copy-id`).
- `SERVICE_NAME`: the board's systemd service (`spriteboard`).
- `DEPLOY_EXCLUDE`: more for deploying to leave out, as rsync patterns
  separated by commas. It always leaves out this machine's own files, the full
  level maps and backgrounds, and the overworld and NPC sheets.
- `DEPLOY_AFTER`: a command the Pi runs in the board's folder after copying and
  before the restart (installing requirements, say). Since the Pi's shell runs
  it, only this machine can change it from the Settings page.
- `STUDIO_TOKEN`: lets other machines on your network change settings (see
  below). It's never shown in the page, only whether it's set.

The Settings page changes things only for a browser on the same machine as the
studio; one elsewhere on your local network needs the studio token (typed into
the page, kept in that tab), and anywhere else, never. The page says which
applies. Its commands are fixed in the code (rsync, ssh, `systemctl`,
`journalctl`), run without a shell, and the host, user, folder and service
going into them are checked first. `--mock-commands` shows what it would run
without running anything (to try the page out), and `--env` reads another `.env`.

The same from a terminal:

```bash
.venv/bin/python tools/site_settings.py deploy --dry-run      # what would change
.venv/bin/python tools/site_settings.py deploy --restart      # copy it over, restart the service
.venv/bin/python tools/site_settings.py status
```

## On the Pi

What you need: a Raspberry Pi (a 3, 4 or Zero 2 W), a 64×32 HUB75 RGB LED
panel, and a way to wire it, such as the Adafruit RGB Matrix HAT or Bonnet
(`gpio_mapping: "adafruit-hat"`, the default) or the plain GPIO wiring
(`"regular"`); and a 5 V supply big enough for the panel.

1. Install the driver, [rpi-rgb-led-matrix](https://github.com/hzeller/rpi-rgb-led-matrix),
   and its Python bindings, as its README says.
2. Copy this folder over, from your computer (or the Settings page's Deploy, once
   `.env` says where the Pi is):

   ```bash
   rsync -av --exclude .venv --exclude __pycache__ --exclude .git --exclude .env --exclude emulator_config.json --exclude '/*.png' --exclude 'Stages/' --exclude 'Backgrounds/' --exclude config.json --exclude '.playlist.json*' ./ pi@raspberrypi.local:spriteboard/
   ```

3. On the Pi, a virtualenv that can see the driver, with Pillow:

   ```bash
   cd ~/spriteboard
   python3 -m venv --system-site-packages .venv && .venv/bin/pip install pillow
   cp config.example.json config.json      # then edit it, or use the studio's Settings
   ```

4. The service. `deploy/spriteboard.service` expects the board in
   `/home/pi/spriteboard`: change `WorkingDirectory` and `ExecStart` if yours is
   elsewhere. It runs as root, which the driver needs for the GPIO.

   ```bash
   sudo cp deploy/spriteboard.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now spriteboard
   ```

Logs: `journalctl -u spriteboard -f`.

### Restarting from the studio

Restarting the service needs root, and the studio never asks for or keeps a
password: it runs `sudo -n`, which fails rather than asks. To let it, allow the
user that runs the studio (on the Pi, or the one you deploy as) that one command
and nothing else, with `sudo visudo -f /etc/sudoers.d/spriteboard`:

```
pi ALL=(root) NOPASSWD: /usr/bin/systemctl restart spriteboard
```

(Change `pi` and `spriteboard` to your user and service; `command -v systemctl`
says where it is if not `/usr/bin`.) Without it, everything else still works and
the page shows sudo's message.

### The studio on the Pi

The studio runs on the Pi as well, to change its settings and restart it from a
browser on your network:

```bash
cd ~/spriteboard && .venv/bin/python studio.py --host 0.0.0.0
```

Then open `http://raspberrypi.local:8890`. Set `STUDIO_TOKEN` in the Pi's `.env`
first (in the Settings page, from a browser on the Pi, or by hand): without it,
other machines can look but not change anything. The studio draws the board in
the browser, not on the panel, so the two run side by side.

### Sharing the panel

Only one program can drive the panel at a time. If another one uses it too, add
`Conflicts=<its service>` to the unit's `[Unit]` section, so starting either one
stops the other. `deploy/season.sh` is one setup's switch between this board and
a sports scoreboard ([mlb-led-scoreboard](https://github.com/MLB-LED-Scoreboard/mlb-led-scoreboard))
by season: it comments the scoreboard's cron lines in or out and swaps which
service is enabled. It's an example to adapt, and nothing else uses it.
