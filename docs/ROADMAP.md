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

- **Pipes and red doors to leave by:** the exit works, but no scene has a pipe with its mouth at the floor, or a red door.
  Mark one on its map in the studio's Sheets tab.
- **Enemies with no scene to be in:** Para-Goombas in SMW's Donut Plains 4, both
  parachuters in Chocolate Island 5's main part, and SMB3's Cheep-Cheeps in 2-4,
  3-4 and 5-2.

## Bigger displays, later

A taller display shows more blocks of the level above, up to 4×4, and
the hops, bounces and fliers use the height ([BEHAVIOR.md](BEHAVIOR.md#bigger-displays)). Next, roughly in order:

- **Solid things:** ?-blocks and the like with a hard underside, sides and top, so
  he can bump one, stand on one, or be stopped by one.
- **Uneven floors:** a block or a step to hop up on and, less often, a slope.
- **Below the floor:** some of a tall display's rows could show what's under him
  (water, a pit, the ground's own tiles). Most of what's interesting is above it.
- **Power-ups:** mushrooms, flowers and feathers, with him growing and shrinking.
  That would let him stomp the flashing-caped Super Koopa and take its feather.

## Short panels

- **One rule for height:** hops and pops share one (`fit_height` in `spriteboard/mario/common.py`). Some flight paths set
  limits of their own (`planners.py`), and boomerangs have none. Bring them under it one at a time, looking at each on a
  32-row panel: it should still feel like the game's.

## Limits we live with

Known, and not planned to change:

- **SMB3's fortress enemies** have black outlines, not the game's dark red and
  brown, which would hardly show on the panel.
- **Tall enemies:** Mario goes briefly off the top of the panel landing on a
  Koopa, Rex or Dry Bones, and a green Paratroopa is mostly out of view as it
  bounces over him: the panel's 25 rows above the ground can't fit more. A
  Ptooie's ball is above the panel too.
- **A Hammer Bro's lob** goes off the top of a 32-row panel and comes down behind Mario. Flattened to stay in view, it lost
  what makes it a lob: that he can walk in under it.
- **Cheep-Cheeps** bob 1 px each way, not the game's 4 (more would take them off
  the top). SMB3's green one turns back 48 px either side of where it started;
  here it swims straight across, as the panel's too narrow for that.
- **Berries** play 1-2-3-2-1: the game has four pictures, the sheet three.
- **A Koopa waking up in its shell** never shows: he always kicks it first.
