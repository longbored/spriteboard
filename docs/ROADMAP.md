# What's next

What the board doesn't do yet, roughly in order within each part, and what it can't.

## Enemies not drawn yet

- **SMW castles** (most common first): Ball 'n' Chains,
  the wooden spike pillars, falling spikes, the free Grinder, Bouncin' Chucks,
  Hotheads.
- **SMW ghost houses:** floating spike balls, Big Boos, Boo Blocks.
- **SMB3:** the Blooper that shoots its babies out (7-4's water, 6-9's
  underground) and the Heavy Bro (4-3, the Hand Trap).

## Things the board can do that no scene uses

- **Pipes and red doors to leave by:** the exit works (tested on a Koopaling
  pipe), but no scene has a pipe with its mouth at the floor, or a red door.
  Mark one on its map in the studio's Sheets tab.
- **Enemies with no scene to be in:** Para-Goombas in SMW's Donut Plains 4, both
  parachuters in Chocolate Island 5's main part, and SMB3's Cheep-Cheeps in 2-4,
  3-4 and 5-2.

## Bigger displays, later

A bigger display shows more blocks of the level to the right and above, up to 8×8, and
the hops, bounces and fliers use the height ([BEHAVIOR.md](BEHAVIOR.md#bigger-displays)). Next, roughly in order:

- **Walls and pipes on a wide scene:** he and the enemies walk through what stands
  on the floor right of the scene's own 64 px. They should stop at it, or come from
  elsewhere.
- **Timing on a wide scene:** enemies have further to come, so the stomps on the
  minute need their lead worked out again and checked.
- **Solid things:** ?-blocks and the like with a hard underside, sides and top, so
  he can bump one, stand on one, or be stopped by one. The ceilings that show in
  some scenes (SMB3's Bowser's Castle) aren't part of this: those scenes were
  picked for a 32 px panel, and he jumps in front of them.
- **Uneven floors:** a block or a step to hop up on and, less often, a slope.
- **Below the floor:** some of a tall display's rows could show what's under him
  (water, a pit, the ground's own tiles). Most of what's interesting is above it.
- **Power-ups:** mushrooms, flowers and feathers, with him growing and shrinking.
  That would let him stomp the flashing-caped Super Koopa and take its feather.

## Ideas

- **Mario on the fence:** a scene that's fence from top to bottom, with Mario
  climbing it himself and dealing with the net Koopas there (in the game he
  punches them through the fence from the other side).

## Limits we live with

Known, and not planned to change:

- **SMB3's fortress enemies** have black outlines, not the game's dark red and
  brown, which would hardly show on the panel.
- **Tall enemies:** Mario goes briefly off the top of the panel landing on a
  Koopa, Rex or Dry Bones, and a green Paratroopa is mostly out of view as it
  bounces over him: the panel's 25 rows above the ground can't fit more. A
  Ptooie's ball is mostly above the panel too.
- **Cheep-Cheeps** bob 1 px each way, not the game's 4 (more would take them off
  the top). SMB3's green one turns back 48 px either side of where it started;
  here it swims straight across, as the panel's too narrow for that.
- **Berries** play 1-2-3-2-1: the game has four pictures, the sheet three.
- **A Koopa waking up in its shell** never shows: he always kicks it first.
