# How it follows the games

What isn't obvious from watching, the numbers from the games, and where the board differs on purpose. Notes on one enemy
are with that enemy, in the studio's Sprites tab.

## The clock

- **The minute turns over on a stomp.** Nothing new comes for the last 15 seconds. Then one enemy is sent in, timed so he
  lands on it just after the minute. If that fails, the clock catches up 6 seconds late.
- **Where nothing can be stomped**, something else does it: a Cheep-Cheep leaps into his feet, a fish passing over his
  head drops the new time, or a Boo does as he turns round.
- **On the hour** it's a 1-up mushroom instead.

## Rules it keeps

- Nothing ever touches him. What flies by is on a path worked out to miss him, and nothing is thrown that he has no way out of.
- Only what swims comes under water, and only there.
- The star comes at most once a scene, and only with time for all of it before the minute.
- Each scene plays once before any repeats.

## Speeds and heights

The numbers come from each game's disassembly: SMWDisX for SMW, smbdis for SMB1, and captainsouthbird's and segaloco's for
SMB3. The panel is a quarter as wide as the game's screen, so everything is slowed by the same amount:

- **Across:** 7/30 of the game's speed. Mario walks at 17.5 px/s in SMW, where the game has 75.
- **Up and down:** 0.695 of it, with gravity to match. Slowed as much as across, jumps would hang in the air.
- **Heights:** the game's if they fit. If not, as high as keeps half of the thing on the panel.
- **Animation:** the game's rate, but no quicker than the panel's 20 frames a second.

[DEVELOPING.md](DEVELOPING.md#tuning-a-game) has how to convert a number.

## Bigger displays

On a taller display, hops go as high as the game's, and fliers use the whole height. On a wider one he walks as far as
the floor goes on clear. With a drop in view, what's on foot comes from the side with floor.

## Where it differs on purpose

- His swimming strokes are twice as long, to match his slowed swim.
- His jumps start only as fast as gets him the height he needs. The game starts them all alike, and cuts them short when you
  let go.
- He hops higher over things on the floor than the game would need, as they take longer to pass under him.
- SMB3's two grades of ice are one here, and its jump's two gravities are their average.
