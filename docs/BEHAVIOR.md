# How it follows the games

For adjustable differences shared across a game, open [Moves → Panel differences](STUDIO.md#moves).
For one enemy, use [Sprites → Behavior](STUDIO.md#sprites). The notes below cover the board's general rules
and compromises, including ones that aren't settings.

## The clock

- **The minute normally turns over on a stomp.** The board reserves the last 15 seconds for a timed arrival.
  He stops wandering in time to wait for it.
  It aims for 0.1 seconds after the minute so the digits don't change early. If the stomp doesn't come, the
  digits change after 6 seconds by default. Set [the maximum delay](SETTINGS.md#the-board-configjson) to 0 for
  an exact rollover. A backwards clock correction or a jump past a minute updates the digits immediately.
- **Where nothing can be stomped**, something else does it: a Cheep-Cheep leaps into his feet, a fish passing over his
  head drops the new time, or a Boo does as he turns round.
- **On the hour** it's a 1-up mushroom instead, where the scene has one and it can appear.

## Rules it keeps

- The board aims to avoid harmful contact. It plans paths for things flying by and checks for a way out before a throw.
  [Chaos mode](SETTINGS.md#the-board-configjson) can still produce accidental touches.
- A Hammer, Boomerang or Fire Bro that leaves him no room to back off throws nothing: he goes for it as it comes in.
- He comes in close to a Hammer Bro, where its hammers go over his head, and backs off as it paces at him.
- A Spiny he can't stomp, with a gap ahead of it: he hops over the gap first if he has to, and lets it walk in.
- A Grinder or Fuzzy on a track that climbs, drops or turns is tried against him before it comes: he stands under it, ducks,
  hops it or (a Grinder) spins off it, stepping over first to where that works. With no way past, it doesn't come.
- Only what swims comes under water, and only there.
- Under water he never jumps: to get up to something he swims, a stroke at a time, and sinks back.
- The star comes at most once a scene, and only with time for all of it before the minute.
- With the star, he goes after whatever it kills: runs into what's on the floor, and hops into what flies, swims or drops
  by, whichever meets it soonest. What it can't hurt he lets be: in SMW, Dry Bones, Bony Beetles, Mega Moles, Magikoopas,
  Wendy and Lemmy, Grinders and Fuzzies (each enemy's "star proof" setting); Dry Bones still fall apart under a stomp.
- Each scene plays once before any repeats.

## Speeds and heights

The numbers come from each game's disassembly: SMWDisX for SMW, smbdis for SMB1, and captainsouthbird's and segaloco's for
SMB3. The panel is a quarter as wide as the game's screen, so everything is slowed by the same amount:

- **Across:** 7/30 of the game's speed. Mario walks at 17.5 px/s in SMW, where the game has 75.
- **Up and down:** 0.695 of it, with gravity to match. Slowed as much as across, jumps would hang in the air.
- **Heights:** the game's if they fit. If not, as high as keeps half of the thing on the panel.
- **Thwomps:** the game's full speed, both ways, and its 24 frames of the screen shaking.
- **Animation:** the game's rate, but no quicker than the panel's 20 frames a second.

[DEVELOPING.md](DEVELOPING.md#tuning-a-game) has how to convert a number.

## Carrying a shell

In SMB3 and SMW he picks up about half the shells he could (a Koopa's, a Buzzy Beetle's, and in SMW a Galoomba or
Mechakoopa on its back) instead of kicking them. He walks on a way with it, or turns round and goes the other way, and
letting go kicks it. He leaves a shell where it is on ice, in water, on a conveyor belt or by donut lifts, with the minute
close, or while its Koopa is still about. How often, and how far, are on the studio's Moves tab.

## On a net

Where a scene is net from edge to edge there's no floor: he climbs, and only net Koopas come.

- He's on our side of it or behind it, and only what's on his own side can touch him.
- He stomps a Koopa on his own side by having his feet at its head: 3 to 15 px below its top and up to 12 px off to either
  side, as long as he isn't climbing up. He needn't jump, he doesn't bounce, and it drops straight off.
- His punch goes through the net and knocks off a Koopa on the other side. It reaches up to 24 px one way and 8 px the other,
  going by his side of the net, and the Koopa can be 15 px lower than him or 22 px higher.
- Any punch within 12 px of the middle of a swivel door swings it, whether or not it hits a Koopa, and he goes round with it
  to the other side (half a second, as in the game). He may do it to get behind a Koopa on his own side, or for no reason.
- He comes and goes by any side the net goes on past.

Where a net goes right across behind a floor, low enough to reach from it (Iggy's Castle x=1424), he gets on it now and then,
or as a net Koopa comes. He punches those behind it and, where the display is tall enough to be at its head, stomps one in
front. Only net Koopas come while he's up there: he gets down for anything else, and for the minute.

## On a conveyor belt

SMB3's belt adds 1 px a frame to Mario's own walk. Here it carries enemies too, which it mostly doesn't in the game:

| On it | In the game | Here |
|---|---|---|
| Walking with the belt | Dry Bones go 25% faster, nothing else does | All go faster by the belt's speed |
| Walking against it | As fast as ever. Dry Bones' feet step twice as fast | The same, and all their feet do |
| Lying on it (a shell, a heap of bones) | Stays put | Carried along, till it's up against him |
| A kicked shell | The belt makes no difference | The same |

## Bigger displays

On a taller display, hops go as high as the game's, and fliers use the whole height. A panel uses the scene set picked for its size. If that size has no set, it shows the lower rows of a taller set, or the 64×32 ones with more of the map above. He walks as far as that floor is clear, on the 16 px tiles of the scene. A gap in the floor is a drop: he walks on the stretch he's on, and jumps to another stretch he can reach, including to go for something standing there. He hops the gaps on his way out too, by a side he can get to. What's on foot falls in a gap, or turns back if it turns at a drop. He can hang 4 px of his frame over a no-walk tile, about a third of the drawn body. He is only sent to stand just past that walk, or short of a drop, on every size. Something that comes up a way off him waits until he stands where it has that room. With a drop in view, what's on foot comes from the side with floor, a hopping Paratroopa's bounces stay on that floor, and a Lil Sparky stays off unless the floor goes right across; it comes from the side he has room to hop towards. He waits while a flier is still coming on to hang. The minute's enemy is sent from the panel's far side, early enough that its path still lasts past the minute.

## Where it differs on purpose

- His swimming strokes are twice as long, to match his slowed swim.
- A yellow Koopa back in its shell makes it a flashing shell that chases him (SMW). A stomp only bounces him off it, as
  in the game, so after a couple of bounces he runs from it to the next scene; the star kills it.
- His jumps start only as fast as gets him the height he needs. The game starts them all alike, and cuts them short when you
  let go.
- He hops higher over things on the floor than the game would need, as they take longer to pass under him.
- SMB1's Blooper makes half pushes on its way in, 16 px up and not the game's 32, so it sinks as far as it rose by the time
  it pushes again. On a 32-row panel they're about 8 px, so its eyes stay in view. It comes down beside him rather than
  stopping over his head, and leaves on a full push, over him and off the top.
- SMB3's two grades of ice are one here, and its jump's two gravities are their average.
- SMB3's flying Paratroopas fly on from a side. In the game they stay on their path, and the camera brings them into view.
