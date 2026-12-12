# Plane exits in the ECal where the next volume is not the neighbour

WP6, 2026-12-12. Status: stopped after the design, with no job for the rule: at most 1.07 node-ms per event, and about 0.5 by an
estimate, is removable at ECal planes inside a layer ([size](#size)). Target 2 of [navigation by region](calo_nonem_and_navigation.md#exact-navigation-targets): the relocation after a step in the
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

Two causes are unlikely. The thinnest ECal slice is 0.10 mm, against at most 0.00462 mm between the end point of Transportation and that of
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

## Result

Job 63068210 used 0.047 node-hours of one node (`results/relocation-misses-2026-12-12/63068210/`). The 16 events made 5,184,573 plane
exits with a neighbour, and 528 of them have another next volume. `bench/telemetry/relocation_misses.py` puts each miss in the first group
that applies:

| Group | Misses | Next volume of the track |
|---|---|---|
| end point outside the sides of the neighbour: from slice 1 of a layer down to slice 8 of the layer below | 425 | `stave_inner` |
| kinetic energy zero at the end of the step | 103 | the slice the step started in |

The 425 are one geometric case. In the stacks where they occur, the last slice of a layer is about 1 mm narrower in half width than the
first slice of the layer above, and every one of these end points lies in that strip. Other stacks have equal sides for both slices (22
sampled exits between layers). The track then enters the stave volume around the layers. The shadow test compared
the end point only with the sides of the slice it left. The walk of photons and neutrons already tests the sides of the next slice.

The 103 are not a choice of the navigator. Transportation relocates every step that ends on a boundary (`G4Transportation.cc`, from line
722). `G4ParticleChangeForTransport` hands the new touchable to the track only if kinetic energy remains (from line 98). The
logged volume is therefore the slice the step started in, and what the navigator chose for these steps was not recorded.

The log takes the end point right after Transportation, before the other along-step processes, and the volume from the track after the
particle change. It has no independent record of the navigator's answer.

Against the prediction, with each hypothesis as it was written:

| | Predicted | Measured |
|---|---|---|
| misses in 16 events | 500 to 850 | 528 |
| H1, final direction turned back while the start pointed out | 60% to 90% of class 0 | present in 55 of 504 class-0 misses (10.9%), all of which are also outside the neighbour or stopped |
| H2, end point within 0.005 mm of a side of either slice | 5% to 30% | 4 of 528 |
| neither | at most 15% | nearly all: the cause found, outside a narrower neighbour, was not in the prediction, nor were the stopped tracks |
| sampled exits to the neighbour with a turned-back direction | less than 1% | 1.9% (5 of 267) |
| volume chosen at a miss | the slice or its layer | the stave volume, or the slice for stopped tracks |

The prediction failed on both hypotheses.

## What this means for a stack rule

Every miss of a moving track in this sample has its end point outside the neighbour, so a rule that takes the neighbour only when the end
point lies inside the neighbour's sides by a margin, and leaves the other exits to the stock locate, agrees with Geant4 on the next volume
of every moving track here. The stopped tracks pass that side test, and the stock navigator's answer for them is unknown, so the rule
leaves steps that end with zero kinetic energy to the stock locate as well. The rule does not need the direction.

The navigator state after the locate (the last located point, the blocked volume, the entering and exiting flags) is private in
`G4Navigator`, and the next step reads it. A version needs a patch in our Geant4 build that sets this state as the stock locate would, and
a step-by-step comparison with the stock run. This sample has 16 events.

## Design of the rule and the navigator patch

Written on 2026-12-12, no job. Geant4 11.3.2.

### What the stock locate does at a plane between two slices of one layer

`G4Transportation::PostStepDoIt` calls `LocateGlobalPointAndUpdateTouchableHandle`, which calls `LocateGlobalPointAndSetup`
(`G4Navigator.cc` from line 131) with a relative search. The step in the slice ended on its surface, so `fExiting` is set. In order:

1. `fWasLimitedByGeometry` is cleared, `fEnteredDaughter` and `fExitedMother` take `fEntering` and `fExiting`, the slice becomes the blocked
   volume, and the history goes back one level, to the layer.
2. `Inside()` of the layer solid at the point gives inside, unless the point lies on a surface of the layer.
3. If the layer has voxels (not yet checked), `G4VoxelNavigation::LevelLocate` (`G4VoxelNavigation.icc` from line 96) locates the voxel of the point, then
   tries the daughters of that voxel from the last to the first, skipping the blocked slice. For each it adds a history level, computes the
   point in its frame from the new top transform, and calls `Inside()`. The first that does not answer outside is entered. With the point on
   the shared plane, that is the neighbour.
4. The blocked volume is cleared, `fEntering` is false and `fEnteredDaughter` true. The slice has no daughters, so the search ends.
   `fLastLocatedPointLocal` is the point in the frame of the neighbour.

A plane between two layers adds one more level: the layer is left too, the stave is searched, and the next layer and its first slice are
entered.

### The rule

In the same function, before step 1, a fast path takes the exit when all of these hold, and otherwise the stock code runs unchanged:

- a relative search with `considerDirection` false (the call from `G4Transportation::PostStepDoIt` passes a direction with
  `ignoreDirection` true, so this means `fLocatedOnEdge` false), and a flag set by Transportation for that call only, so calls from
  `G4PathFinder` and others go to the stock code;
- the step was limited by geometry and `fExiting` is set;
- the top volume is a slice of an ECal stave in the table of the slab walk, and the point lies on one of its two planes;
- the neighbour across that plane is in the same layer, and in the table the two planes coincide to within 5e-10 mm, half the surface
  tolerance of `G4Box::Inside` and `G4Trd::Inside` (the slab walk accepts gaps up to 1e-9 mm, and pairs with a larger gap go to the stock code);
- the point lies inside the sides of both slices and of the layer by a margin, and the layer has a voxel header;
- the kinetic energy is above zero. `LocateGlobalPointAndSetup` has no energy argument, so the patch to `G4Transportation::PostStepDoIt`
  sets the flag above only when energy remains after the along-step processes.

The fast path then does steps 1 and 3 to 4 without the `Inside()` calls: back one level, the voxel location of the point in the layer
(`VoxelLocate`, a public member), one new history level for the neighbour, the point in its frame from the new top transform, and every flag
as listed. The history operations and the transforms are the same calls in the same order, so their bits follow. The planes between layers stay
with the stock code at first. Their share of the exits was not logged.

### Checks

1. A shadow build. `G4Navigator` cannot be copied, so the patch adds a snapshot of every member a later call reads: the history (depth,
   volumes, copy numbers, transforms), the local point, the blocked volume and replica number, `fEntering`, `fExiting`, `fEnteredDaughter`,
   `fExitedMother`, `fExitNormal`, `fValidExitNormal`, `fGrandMotherExitNormal`, `fChangedGrandMotherRefFrame`, `fNumberZeroSteps`, and
   the voxel navigator's depth and its five voxel stacks. At every call the snapshot is saved, the fast path runs and its result is
   snapshotted, the saved state is put back, the stock code runs, and the two results are compared bit for bit. Every difference is
   logged.
2. With the fast path on: step traces of 16 events against the stock build, with `--electron-trace`, `compare_steps.py` and a
   `G5_TRACE_FAULT` run. Then whole events at the official threads with `bitwise.py`.

### Size

The saved stacks of job 63038485 (official build, all regions, resolved with inline frames by job 63059903) put 2.43 node-ms per event
under `LocateGlobalPointAndSetup`. The voxel location, the transforms and the history take 1.17 of that, but the fast path keeps only part
of them: the daughter loop also adds a history level and a transform for each daughter it rejects, and the fast path skips those. So the
stacks give no bound tighter than the whole locate.

The fast path covers only planes inside an ECal layer, so its upper bound is the 1.07 node-ms of the locate that the context pass puts in
the ECal. The removable fraction of it was not measured; if it matched the roughly half of the whole that lies outside the voxel location,
transforms and history, about 0.5 node-ms would be removable. The stop rests on that estimate.

| | Target 1, propagator | Target 2, this rule |
|---|---|---|
| removable part, node-ms | a subset of the locator's own code, 0.57 to 0.68; stopped ([design](zero_field_propagator.md)) | at most 1.07 at ECal planes; about 0.5 estimated, fraction not measured |
| patch | copies in the locator, at most | `G4Navigator::LocateGlobalPointAndSetup`, a snapshot for the shadow, and a flag set in `G4Transportation::PostStepDoIt` |
| risk to the bits | not shown | every member in the snapshot has to match |
