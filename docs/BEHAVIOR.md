# How it follows the games

What Mario and the scenes do, the numbers from the games behind it, and where the board differs on purpose.
("He" is the hero: Mario, or sometimes Luigi.)

**One enemy's behavior isn't here.** It's with the enemy: its notes in `spriteboard/sprites/mario.json` (`_comment`, and `_why` for a
number that isn't its game's), and what's true of its kind in its class (`spriteboard/mario/enemies/`). The studio's
Sprites tab shows all of it for the enemy you pick.

- [The loop](#the-loop)
- [The clock](#the-clock)
- [What he does](#what-he-does)
- [Water, ice and other floors](#water-ice-and-other-floors)
- [How scenes look](#how-scenes-look)
- [Bigger displays](#bigger-displays)
- [Speeds, heights and timings](#speeds-heights-and-timings)
- [Where it differs on purpose](#where-it-differs-on-purpose)

## The loop

He walks in from one side and wanders. Every so often an enemy comes, picked from the scene's mix
([DATA.md](DATA.md#groups-and-who-turns-up)), one at a time:

- **On foot:** he watches it come part of the way, then heads for it, jumps and lands on it. A shell it leaves, he kicks away.
- **Passing by:** it swims, flies or hops over him on a path planned so it never touches him. It waits for him to stand
  still first, and if it needs room he steps aside.
- **What he can't stomp** he hops over, spin-jumps off, rides or keeps clear of.

After about a minute (`piece_minutes`) he leaves, and the next scene starts. Usually he runs off an edge, and walks on
from the other side of the next one. If a door or pipe is all in view he mostly leaves by that, and the screen fades to
black and back. He never leaves close to a minute change.

Scenes from all the levels are shuffled together, and each plays once before any repeats. Mario walks about three to
Luigi's one.

## The clock

**The time comes out of what he stomps.** It floats up from the enemy and stays at the top until the next one. Before the
first, it sits in its corner.

**The minute turns over on a stomp.** For the last 15 seconds of each minute nothing new comes. Then one enemy is sent in, timed so he
lands on it 0.1 seconds after the minute. If it's running late he walks to meet it. Where nothing can be stomped, something
else does it:

- A leaping Cheep-Cheep comes up into his feet.
- On the seabed, a fish passing over his head drops the new time.
- In a ghost house, a Boo creeps up behind him and drops it as he turns round.

If all of that fails, the clock catches up 6 seconds late.

**On the hour** it's a 1-up mushroom instead, and he catches it just as the hour changes. One also turns up now and then for
him to go and get.

**The digits** are each game's own, cut from its font sheet, with a colon of ours. Without the sheet, the clock uses plain ones.

## What he does

- **Keeps clear.** He stays 14 pixels (`SAFE_GAP`) from anything that would hurt him. While something he's dealt with is still
  walking off, nothing new comes in.
- **Stomps.** He takes off from as far away as his run carries him (`takeoff_gap`), clears its head by at least 4 pixels, and
  comes down on its middle. In SMW he sometimes spin-jumps instead, straight through it, and it goes up in a puff of smoke.
  From an enemy that takes two stomps, the time comes out on the first.
- **Bounces.** Off something he'll kick, he comes down just beside it, on the side he came from. Off something knocked away, he goes
  straight up and down.
- **Dodges.** He looks ahead at everything in the air and ducks, steps aside or hops, whichever keeps him clear of all of it,
  as late as still works. Nothing is thrown that he has no way out of: the thrower holds it.
- **Ducks** when something passes low enough to touch his head. **Looks up** at what goes well over him. Both are SMW's
  only, as the other games have no such pose for him.
- **The star** bounces in from the far side, at most once a scene, and only when there's time for all of it before the minute. He flashes, and runs
  straight into anything on foot, throwers too. Enemies come thick and fast while it lasts: 17 seconds in SMW, 12 in
  SMB1, 7.5 in SMB3. What's left of it carries on into the next scene.
- **Donut lifts** (SMB3) drop if he stays on one too long. He steps off in time, mostly. Now and then he lets one go and hops off as
  it falls.
- **Doors and pipes.** He walks to the middle of it. At a door he looks up; into a pipe he faces out and sinks.

## Water, ice and other floors

- **On the seabed** he walks slowly, and now and then swims a stretch. Each stroke lifts him a little and he sinks
  back. He never skids, spin-jumps or jumps there: going up for a stomp is a stroke too. A bubble rises from him every couple
  of seconds. Only enemies that swim come.
- **Wading** (SMB3), he's in the water as high as 12 pixels up, as the game has it. He walks at his swimming speed, and his
  jump out is slow and low. Coming back down the water stops him dead, and he sinks. It splashes.
- **In a waterfall** (SMB3 4-1) each stroke climbs about 13 pixels before the falls push him back down. Enemies there
  aren't in water, as in the game.
- **On ice** he gets going as quickly as anywhere but takes far longer to stop. In SMW his feet go twice as fast as he does.
- **On a conveyor belt** (SMB3's World 6 fortress) he's carried along on top of his own walk.
- **3-8's water** (SMB3) rises and falls at the game's speeds, each time to one of three heights: under his feet, over his
  head, or over everything. He swims while he's under it.
- **SMW's moving water** drifts left all the time, and Mondo 1-2's rises and falls. He swims once it's over his head, and its current pushes him along.

## How scenes look

- **The sky** is the level's own, as the game draws it, at any hour of the day.
- **SMB3's dark areas** draw enemies with teal outlines where they usually have black, so they don't vanish. The game
  does this too.
- **Indoors** (underground, castles), enemies come in those colors.
- **SMW's fish** that drift in front of everything are in the three levels the game has them in.
- **Animated tiles and backgrounds** go at the game's 7.5 frames a second.
- **SMW's Luigi** is Mario in Luigi's colors, as in the game.

The panel has 7 rows of ground and 25 above it, so to land on an enemy he goes off the top for a moment.

## Bigger displays

**Taller** (64 pixels or more): hops go as high as the game's, and two in three of what flies or swims over him pass anywhere up to
the top, not just over his head. Where he's wading his jump is lower, so there they keep to the small panel's heights.

**Wider** (over 64): he walks as far as the floor goes on as it is in the scene, and stops short of a drop or of something
on it. With a drop in view, what's on foot comes from the side with floor.

## Speeds, heights and timings

The numbers come from each game's disassembly: SMWDisX for SMW, smbdis for SMB1, and captainsouthbird's and segaloco's for SMB3. A panel 64 pixels wide is a quarter
of the game's screen, so everything is slowed, by the same amount, to keep the game's proportions. How a number is
converted is in [DEVELOPING.md](DEVELOPING.md#tuning-a-game).

**Across**, everything goes at 7/30 of the game's speed:

| | On the panel | In the game |
|---|---|---|
| Mario walks, runs (SMW) | 17.5, 31.5 px/s | 75, 135 |
| Mario walks, runs (SMB1, SMB3) | 21, 35 | 90, 150 |
| A Goomba or Koopa (SMW) | 7 | 30 |
| A kicked shell (SMW) | 40 | 172 |

In the air he goes no faster than he ran. Under water, enemies go at three quarters of their speed.

**Up and down** it's slowed less, to 0.695 of the game's speed, with gravity to match. Things are in the air 1.44 times
as long as in the game, and arcs come out half as wide. Where a game gives something its own gravity, so does the board.

**Heights** are the game's, if they fit. If not, a thing goes only as high as keeps its bottom half on the panel (`fit_height`). So a
star, which bounces 33 pixels in the game, goes 17 here. Jumps he needs to make, and things passing over him, take the height
they need.

**Animation** goes at the game's rate, counted in its frames, but no quicker than the panel's 20 a second. Walkers step every 8
game frames.

**Short timings** (a fireball, a pipe, a fade) are close to the game's own seconds.

## Where it differs on purpose

One enemy's differences are with the enemy. These are everyone's:

- His swimming strokes are twice as long, to match his slowed swim.
- Anything the game animates quicker than the panel can (his star flash, his spin) goes at the panel's 20 a second. Each
  of his steps is held for a whole number of the panel's frames, or he'd walk with a hitch.
- His jumps start only as fast as gets him the height he needs. The game starts them all alike and cuts them short when you
  let go.
- Things on the floor take long to go by, since across is slowed more than up and down. So he hops higher over a fireball than
  the game would need.
- SMB3's two grades of ice are one here, the less slippery.
- SMB3's jump has two gravities. Here it's their average.
