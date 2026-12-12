# The propagator in zero field: design

WP6, 2026-12-12. Status: stopped before any job, since the removable part is below 0.8 node-ms (see the result below). Target 1 of [navigation by region](calo_nonem_and_navigation.md#exact-navigation-targets):
the propagator of e- and e+ in the calorimeters, at most 3.34 node-ms per event. This page builds on the [zero-field driver](zero_field_steps.md)
of WP10 and reuses its checks.

## What the time is

The context pass of job 63035880 (`bench/telemetry/nav_regions.py`) gives e- and e+ in the calorimeters 4.33 node-ms in field frames. By
innermost function:

| Part | node-ms per event |
|---|---|
| zero-field driver, the shortened arithmetic of WP10 | 1.47 |
| `G4PropagatorInField`, own code | 1.24 |
| navigator and solids, called to intersect the chord | 0.95 |
| intersection locator, own code | 0.50 |
| field manager, equation of motion, stepper | 0.11 |
| other | 0.06 |

## Why a straight step cannot keep the bits

In zero field the end point of a step still comes from the arithmetic of the Runge-Kutta stepper, which the zero-field driver reproduces
operation by operation. The straight line y + h u gives other bits in 87% of the driver calls, and a plugin built with it stops at start-up,
since 17,314 calls differ (job 62948561, [zero-field driver](zero_field_steps.md#the-option)). The null field, which gives these volumes a
straight step, changed the output ([field and navigation](field_navigation.md)). The locator computes its points with the same driver. So an
exact change keeps the driver arithmetic and the navigator, and can only remove what lies around them: the own code of the propagator
and of the locator, together at most 1.74 node-ms. The calls into the field manager stay, since they hold the
equation and the stepper. The limit of 3.34 on the earlier page included the driver.

## Patch point

`G4PropagatorInField::ComputeStep`, `source/geometry/navigation/src/G4PropagatorInField.cc` lines 122 to 527 of Geant4 11.3.2, called
once per charged step in a field volume from `G4Transportation::AlongStepGetPhysicalInteractionLength` (`G4Transportation.cc` line 335).
The function is not virtual and the state it keeps is private, so the change is a Geant4 patch. The second place is
`G4MultiLevelLocator::EstimateIntersectionPoint` (`G4MultiLevelLocator.cc` from line 115), called when the chord meets a boundary.

While it is a prototype the patch lives in `stack/patches-proto/geant4/`, outside the directory the production builds take their patches
from, so build A of the probe stays stock.

## What the first review removed

The first version listed four changes. Three do not hold:

1. `OriginalState` (line 192) is a full copy of the field track. Its curve length is all the arithmetic reads, but the check of the curve
   length (lines 477 to 496, built since `G4VERBOSE` is on by default) prints the whole state before a fatal exception. The copy stays.
2. The end state is written to the member `End_PointAndTangent` and to the caller's track. No code outside the function reads the member,
   but the function reads it after the copy (lines 475 to 494). Both copies stay until a line profile shows one costs time and a change
   keeps both values on every path.
3. `RefreshIntersectionLocator` (line 219) sets four values in the locator at every step. A field manager can change its chord finder or
   its intersection tolerance between steps through its configuration, so the call stays.

What is left is in the locator. Its copies of the first approximation (from line 130) and of the sub-step start (line 245) are overwritten before
they are read. The two end points A and B are read and changed, and the eleven intermediate tracks of the locator keep values between calls,
so those stay.

## The line profile decides

The context pass has no line numbers, so which parts of the 1.74 are copies, calls or arithmetic is not known. The next step is a line
profile of the two functions on the official build, at the profile paths, as for the [Bertini inner loops](bertini_inner_loops.md), at about
0.05 node-hours. It gives the time of each source line of both functions and of the copies inlined in them. The removable part is the time
of the lines a change can remove while every value read later is the same.

Prediction for the line profile, written before it runs: the two locator copies and the other copies of the field track in the two
functions take less than 0.3 node-ms together, and most of the 1.74 sits in arithmetic of the step, the chord checks and the calls the
patch keeps. If the removable part is below 0.8 node-ms, target 1 stops there.

## Result from saved stacks: target 1 stops

Before any job, the saved stacks of job 63038485 answer most of what the line profile was for. That job recorded the official build at the
profile paths over full events at 16 x 16, and job 63059903 resolved its stacks with and without inline frames against the matching debug
build. `bench/telemetry/prop_inline.py` splits the samples whose leaf is a member of `G4PropagatorInField` or `G4MultiLevelLocator` by the
inlined function that ran (`results/zero-field-propagator-2026-12-12/prop_inline.txt`). The recording covers every region and particle.

| Own code, all regions | Samples | node-ms per event |
|---|---|---|
| propagator: copies of the field track | 911 | 0.49 |
| propagator: other inlined code | 728 | 0.39 |
| propagator: its own lines | 1,169 | 0.63 |
| locator: copies of the field track | 654 | 0.35 |
| locator: other inlined code | 214 | 0.11 |
| locator: its own lines | 192 | 0.10 |
| locator, all own code | 1,060 | 0.57 |

A sample counts as a copy when the copy constructor or `operator=` of `G4FieldTrack`, or `operator=` of `G4ChargeState`, appears anywhere
in its inline chain. Everything else is arithmetic, accessors and branches, which an exact patch keeps. All copies together come to
0.84 node-ms per event over all 149,510 samples. The context pass, on a frame-pointer rebuild, puts 2.44 node-ms in the two classes against
2.07 here, and at its scale the copies would come to 0.99. That alone does not put the target below 0.8.

After the first review no candidate is left in the propagator: `OriginalState` and both destinations of the end state stay, and the
other copies there (the working state, the sub-step start, the intersection point) are read later in the call. No change to them is
proposed. What is left is in the locator, whose whole own code takes 0.57 node-ms here and 0.68 in the context pass. The removable part is a
subset of that, below the 0.8 node-ms at which target 1 stops, and no job was run for it. A line profile at about 0.05 node-hours would split the copies by source line, if an exact figure is wanted.

## State for short and zero steps

`ComputeStep` keeps state from one step to the next. The patch leaves each of these statements as it is:

| State | Lines |
|---|---|
| a proposed step of zero skips the propagator; Transportation keeps its own state | `G4Transportation.cc` 268 to 281 |
| a proposed step below the tolerance: `OnComputeStep` of the chord finder, then a return of infinity with the flags of the step before | 129 to 139 |
| first and last step in a volume, new track | 148 to 150, 471 |
| repeated zero steps: count, shortened proposal, abandon, which sets the looping flag | 221 to 292, 499 to 523 |
| last attempted curve length, last proposed length | 293, 335 |
| looping flag | 179, 285, 398, 450, 519 |
| chord distance raised for hard steps, then put back | 315 to 323, 525 |
| relative accuracy and the field manager of the step | 185 to 214 |
| safety and its origin kept by Transportation, safety of the first sub-step | `G4Transportation.cc` 335 to 358; 327 to 366 |

## Checks

The driver is not touched, so WP10's per-call comparison of 4.4 billion calls holds for its arithmetic given the same inputs and history.
Its start-up refusals stay in the build. The new code needs its own checks:

1. A shadow build compares calls. At every call of the two patched functions it records the inputs, the outputs and the persistent members
   (the table above, the end state, the locator's intermediate tracks) and writes a hash per call. The stock build writes the same. The two
   lists must agree call by call. Forced cases run as well: a proposal below the tolerance, a run of zero steps up to the abandon, an
   intersection the locator does not find, and steps in the tracker.
2. Step traces of 16 golden events with `--electron-trace` and `compare_steps.py`. A run of B with `G5_TRACE_FAULT` must show its first
   difference at the step where the fault was put.
3. Whole events at the official threads with `bitwise.py`.

## Probe for identity

One job, only after the line profile, Astra's review of the patch and an OK:

1. Build stock Geant4 (A) and the patched one (B) at the paths of the compiler profile, one after the other. The sections of A must equal
   those of the official build; the units of B that lose their profile are listed.
2. The three checks above.

Estimated at 0.2 node-hours. Timing comes only after identity, with arms built at the profile paths, since a build at another path ran 2.5%
slower (job 63066576).

## Against target 2

| | Target 1, propagator | Target 2, relocation |
|---|---|---|
| upper limit, node-ms | 1.74 for an exact change | 1.07 in the ECal for `LocateGlobalPointAndSetup`; the 2.40 of the earlier page includes photons and neutrons in the HCal, relocation within a volume (0.29) and track starts (0.12) |
| what is removable | unknown before the line profile; three of four candidates dropped | part of the 1.07, at planes inside a layer |
| patch | copies in the locator, at most | `G4Navigator` state after a locate, plus a table of slices with their sides |
| risk to the bits | not shown to be lower; the shadow build tests it | every member of the navigator state has to match the stock locate |
| what is known | the parts of the time, without lines | the next volume at every exit in 16 events ([relocation misses](relocation_misses.md)) |

The line profile comes first because it is cheap and decides whether target 1 has anything left to remove.
