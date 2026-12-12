# Plane exits in the ECal where the next volume is not the neighbour

WP6, 2026-12-12. Target 2 of [navigation by region](calo_nonem_and_navigation.md#exact-navigation-targets): the relocation after a step in the
calorimeters, at most 2.40 node-ms per event. A rule that takes the next volume from the stack of slices needs the cause of the misses of
the [shadow test](electron_step.md#shadow-test-result) first.

## What the existing outputs show

The shadow test (jobs 62957674 and 62959983, code at 142535f) logged counts per class for the next volume, and no example. Over 256 events:

| Class of the step | Plane exits | Next volume not the neighbour | Rate |
|---|---|---|---|
| 0, starts inside a slab | 40,943,157 | 10,309 | 2.5e-4 |
| 1, first step of a track | 2,711,664 | 287 | 1.1e-4 |
| 6, starts on a surface after a boundary | 58,552,063 | 116 | 2.0e-6 |

In all 10,712, Transportation ended the step on a boundary.

Two causes are unlikely. The thinnest ECal slice is 0.10 mm, against at most 0.0046 mm between the end point of Transportation and that of
the slab solid, so the step cannot pass over a slice. The run stops at its start if the table finds a gap or overlap above 1e-9 mm between slices. A geometric cause
would give a similar rate in classes 0 and 6, which cross the same planes; the rates differ by a factor of 127.

Two causes remain:

- H1, direction: multiple scattering acts after Transportation and changes the direction. Transportation relocates with the new direction.
  When the normal part of the direction turns back or to zero, the navigator stays in the slab, or goes back to its layer, since it blocks
  the volume it has just left. Grazing exits are more frequent in class 0 than in class 6.
- H2, sides: the end point lies near a side of the slab or of its neighbour. The shadow test tested only the sides of the slab it left,
  with a margin of 1e-6 mm, from the end point that the solid predicts.

## Test

The shadow mode of 142535f, with a log line for every plane exit whose next volume is not the neighbour, and for one in 20,000 of the
others (branch `wp6/nav-miss-log`, 3ded925). Each line holds the volume Geant4 chose, the normal part of the direction at the start
and after all along-step processes, the distance of the real end point to the plane, the distances to the sides of both slabs, the step
length and the energy. 16 events of the golden ttbar sample, 16 processes with one thread and one event each, the build of the shadow test
(`pgo-tls-name-tracks-5dfb0389dbec`), on one node of the regular queue. The output of the run is not compared, so the time and the build path
do not matter.

## Committed before the run

Written on 2026-12-12, before the job.

- Misses: about 670, the rate of the 256 events. Between 500 and 850 with the spread of the events.
- H1, the normal part of the final direction is zero or turned back, while that at the start points out: 60% to 90% of the misses in
  class 0.
- H2, the real end point within 0.005 mm of a side of either slab: 5% to 30% of the misses.
- Neither: at most 15%.
- Of the sampled exits to the neighbour, less than 1% have a final direction turned back.
- Volume chosen at a miss: mostly the slab itself or its layer.

If H1 explains most misses, a stack rule can take the neighbour only when the final direction enters it by a margin and the point lies inside
the sides of both slabs by a margin, and leave every other exit to the stock locate. The volume would then match. The navigator state after
the locate (the last located point, the blocked volume, the entering and exiting flags) is private in `G4Navigator`, so any version needs a
patch in our Geant4 build.
