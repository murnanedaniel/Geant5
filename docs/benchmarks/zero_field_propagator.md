# The propagator in zero field: design

WP6, 2026-12-12. Status: design for review, no job. Target 1 of [navigation by region](calo_nonem_and_navigation.md#exact-navigation-targets):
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
exact change keeps the driver arithmetic (1.47) and the navigator (0.95), and can only remove what lies around them: the own code of the
propagator and of the locator and the calls into the field manager, together at most 1.85 node-ms. The limit of 3.34 on the earlier page
included the driver.

## Patch point

`G4PropagatorInField::ComputeStep`, `source/geometry/navigation/src/G4PropagatorInField.cc` lines 122 to 527 of Geant4 11.3.2, called once
per charged step in a field volume from `G4Transportation::AlongStepGetPhysicalInteractionLength` (`G4Transportation.cc` line 335). The
function is not virtual and the state it keeps is private, so the change is a patch in `stack/patches/geant4/`, applied by
`stack/patch_source.sh` like the patch of the hadronic cross sections. The second place is `G4MultiLevelLocator::EstimateIntersectionPoint`
(`G4MultiLevelLocator.cc` from line 120), called when the chord meets a boundary.

Candidate changes. Each keeps every arithmetic operation and every update of the kept state, and removes only copies and repeated calls:

1. `OriginalState` (line 192) is a full copy of the field track, read only for its curve length (lines 371 and 480). A double holds that.
2. The end state is copied into the member `End_PointAndTangent` (lines 370 and 464) and from there into the caller's track (line 475).
   Only the accessors `EndPosition`, `EndMomentumDir` and `GetEndState` read the member, and no code of Geant4 11.3.2, DD4hep or our plugin
   calls them. The member still has to hold the same value after the call, for any caller outside these sources.
3. `RefreshIntersectionLocator` (line 219) makes four calls into the locator at every step. With the same field manager as the step before, only
   the relative accuracy can change.
4. The locator copies the field track four times when it is entered (from line 130), before it knows whether it needs them.

Which of these hold the 1.24 and the 0.50 is not known: the context pass has no line numbers. The first step is a line profile of the two
functions on the official build, as for the [Bertini inner loops](bertini_inner_loops.md), and the patch takes only the changes that
show time there.

## State for short and zero steps

`ComputeStep` keeps state from one step to the next, and the patch leaves each of these statements as it is:

| State | Lines |
|---|---|
| first and last step in a volume, new track | 148 to 150, 471 |
| repeated zero steps: count, shortened proposal, abandon | 221 to 292, 499 to 523 |
| last attempted curve length, last proposed length | 293, 335 |
| looping flag | 179, 398, 450 |
| chord distance raised for hard steps, then put back | 315 to 323, 525 |
| relative accuracy and the field manager of the step | 185 to 214 |

Since the patch changes copies and calls, and no arithmetic or assignment of this state, the state follows by construction. The step traces
below test it.

## Checks taken from WP10

The driver is not touched, so its per-call comparison of 4.4 billion calls and its start-up refusals (job 62949487) still hold and are not
repeated. From the [electron step](electron_step.md) work:

- `--electron-trace` writes, for every e- and e+ step, its length, its safety, the next volume and a hash of the track, the step and the random
  engine. `bench/telemetry/compare_steps.py` compares two runs step by step, bit for bit. `G5_TRACE_FAULT` changes one bit of one step, to
  show that the comparison sees it.
- `bench/gate/bitwise.py` compares whole events, as `bench/jobs/electron_identity_node.sh` does.

The patched function also runs in the field of the tracker, for all charged particles. The traces cover e- and e+ only, and the whole-event
comparison covers the rest.

## Probe for identity, 16 events

One job, after Astra's review and your OK:

1. Build stock Geant4 (A) and the patched one (B) at the paths of the compiler profile, one after the other, as in the inner-loops job. The
   sections of A must equal those of the official build; the units of B that lose their profile are listed.
2. Golden events 0 to 15, one per process, one thread, official options, with `--electron-trace` on both builds: zero differing steps.
   One more run of B with `G5_TRACE_FAULT` must show one difference.
3. 256 events at 16 x 16 on both builds, compared with `bitwise.py`: bit-identical.

Estimated at 0.2 node-hours: two Geant4 builds of about 2 minutes each, and short pools. The line profile before it is about 0.05 node-hours.
Timing comes only after identity, with arms built at the profile paths, since a build at another path ran 2.5% slower (job 63066576).

## Prediction

Committed before any job: the patch saves 0.4 to 1.0 node-ms per event, below the ceiling of 1.85.

## Against target 2

| | Target 1, propagator | Target 2, relocation |
|---|---|---|
| upper limit, node-ms | 1.85 for an exact change | 2.40, of which 0.29 is relocation within a volume |
| patch | one function, and perhaps the locator; copies and calls only | `G4Navigator` state after a locate, plus a table of slices with their sides |
| risk to the bits | low: no arithmetic changes, and the traces test the kept state | higher: the navigator state must match the stock locate exactly, and every exit outside the table goes to the stock code |
| what is known | the parts of the time, without lines | the cause of every miss in 16 events ([relocation misses](relocation_misses.md)) |

Target 1 comes first: it has the lower risk at a similar limit.
