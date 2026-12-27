# The case, 3D-printed

Two halves that part at the jacks' axis, so that a board with jacks on three edges can be laid in. 203.8 x 77.8 x 16.0 mm.
**Not printed yet.** `base.stl`, `lid.stl` and `buttons.stl` are made, not kept in git:

    ~/.local/micromamba/envs/em/bin/python mech/build.py       writes all three and checks them; needs OpenSCAD and shapely (8 minutes)
    ~/.local/micromamba/envs/em/bin/python mech/build.py --check    the check alone, in a second
    ~/.local/micromamba/envs/em/bin/python mech/view.py        a picture of each

The check takes every part's height, every jack's flange, the USB plug, screws and engraved texts from the board's own placement.
Closest approach: 0.30 mm.

| What | How many | Where |
|---|---|---|
| M3 x 4 heat-set inserts, for 4.0 mm holes | 7 | the posts of the base. Check the hole against the inserts you have (`INSERT_D` in `build.py`) |
| M3 x 6 cap screws | 3 | the board's inner holes. **No washers:** at H5 a via of a DC tap is 3.4 mm from the hole's centre under the mask; a 5.5 mm head clears it by 0.6 mm, a 7 mm washer sits on it |
| M3 x 10 cap screws | 4 | the corners, through lid and board |

- **Print** the base as it stands and the lid with its outside down, which should need no supports. 0.2 mm layers; PETG or PLA. The wall
  is 1.6 mm: four lines of a 0.4 mm nozzle.
- **The three plungers** (`buttons.stl`) stand on the buttons: put each in its hole from inside, flange down, before the lid goes on. They reach
  1 mm above the lid.
- **Room for a wrench:** the jacks are 14 mm apart. A neighbour's nut leaves 9.4 mm from a jack's axis, so the head of the 8 mm wrench may be
  18 mm wide at most (*computed*). Look at yours; else tighten from one end of the row to the other.
- **Two wrenches, with and without the case:** hold the jack's square flange (6.35 mm, 1.65 mm thick) with a thin 1/4 inch wrench while the nut is turned. The nut's axis
  lies in the board's plane, so 0.56 N m with nothing held against it bends the board by about 1000 microstrain beside the jack (*estimate*: half the moment each way, 30 mm of the
  board helping), and ceramic capacitors begin to crack about there. In the case's opening the flange can turn by 5 degrees before it touches.
- **Longest side 204 mm:** it fits a 220 mm bed.
- **Order:** inserts, board, three inner screws, plungers, lid, four corners. The jacks stand through the walls with 0.3 mm round each flange, and the
  wall's face is 0.25 mm beyond the flange, so an SMA nut turns freely.
- **Without the case:** the same seven holes take M3 standoffs. **At least 5 mm** under the board: a flange reaches 1.2 mm below the board and a cable's 8 mm nut 2.6 mm (*computed* from the jack's drawing).
