# A lean step loop for electrons and positrons

e- and e+ make 62% of the Geant4 steps of the production stack ([next targets](next_targets.md)). The option `--electron-manager lean`
gives them a tracking manager of their own (`G5ElectronManagerPhysics` in `bench/plugin`). It calls the same Geant4 processes in the
same order, with the same random numbers, and leaves out the calls whose result is known beforehand. The output was bit-identical to
the same run without it in every comparison below.

In the official configuration of that day, with the slab walk but no time limit and no null field, it saves about 2% of the Geant4 CPU time. The saving of
node time is unresolved at full length: one pair of long pools gave 0.4%, and short pools gave 2.8 ± 0.6% ([Time](#time)).
This is stage one of X25 in the [idea register](../ideas.md). Result files are in `results/electron-step-2026-12-09/`.

## What is left out

Geant4 asks every process of a particle for a step length at every step. The lean loop leaves out 62% of these calls for e- and e+.
We read the code of Geant4 11.3.2 for each of them:

| Left out | Condition | Why the result is the same |
|---|---|---|
| Discrete step length of multiple scattering | always | it only returns the largest number |
| Discrete step length of Transportation | always | the same. Its request to act after every step is kept: the loop always calls it |
| `StepLimiter`, `UserSpecialCut` | the volume has no user limits | both read only these limits and return the largest number without them |
| `CoulombScat` (single scattering) | below the energy at which its models start, 100 MeV | it returns the largest number without a random number. It also selects a model and clears its counter, and the next track starts with a cleared counter |
| `electronNuclear`, `positronNuclear` | the track started below 100 MeV, or the process itself has returned the largest number below 100 MeV | see below |
| Second update of the track at the end of the step | always | between the two updates only the status of the track changes, and the loop sets it |
| Verbose output, regional stepping actions | always | not used here. The run stops if a region has a stepping action |

A process that is left out because of the energy stays out until the end of the track, because the energy of an e- or e+ does not
rise along it. The run stops with an error if such a process is out and the energy is back at its limit. The counters of all processes are cleared at the start of the next track. Steps of particles
at rest use the code of Geant4.

The loop checks its assumptions when the first track arrives: the order of the processes, that Transportation is the last to limit the
step and the first to act, and that the nuclear cross section of every material is zero at six energies from 0.1 to 100 MeV. It stops
the run if any other discrete process asks to act at every step.

The loop does not update the copies of the current process and volume that the stepping manager of Geant4 keeps. The step and
the track are complete. A user action that reads these copies would need a change.

### The nuclear process

The first version left `electronNuclear` and `positronNuclear` out at every step below 100 MeV, because their cross section is zero there.
That was wrong. For charged particles `G4HadronicProcess` computes the cross section again only after the energy has dropped
by a factor 0.8 or the material has changed. A track that comes from above 100 MeV can therefore keep a positive cross section
down to about 80 MeV, and Geant4 lets it interact.

Every step of 16 events agreed with that version. In whole events it changed 4 of 256 (job 62945159). In both groups of events
that failed with one thread, `positronNuclear` proposed the length of the first step that differed (job 62945739). Now the
process is asked until it has returned the largest number itself.

## Identity

A step is compared in its track, length, safety, number, next volume and a hash of the state after it (position, energies, times,
secondaries and the random engine). Whole events are compared in all collections, bit for bit (`bench/gate/bitwise.py`).

| Test of the corrected version | Options on both sides | Sample | Differences | Job |
|---|---|---|---|---|
| Every e- and e+ step, one thread | limit, walk and null field | 16 events, 40,525,050 steps | 0 | 62945739 |
| Every e- and e+ step, one thread | none | 16 events, 45,234,239 steps | 0 | 62945739 |
| Every e- and e+ step of the two groups that had failed | limit, walk and null field | 8 events, 32,841,210 steps | 0 | 62945739 |
| Whole events, one thread | limit, walk and null field | 256 events | 0 | 62945739 |
| Whole events, 16 x 16 | limit, walk and null field | 256 events | 0 | 62945739 |
| Whole events, 16 x 16 | limit, walk and null field | 4,096 events | 0 | 62946113, 62947052 |
| Whole events, 16 x 16 | walk (official) | 4,096 events | 0 | 62947131 |
| Every e- and e+ step, one thread, job script as committed | walk (official) | 2 events, 7,989,515 steps | 0 | 62949122 |
| Whole events, one thread and 16 x 16, job script as committed | walk (official) | 16 events each | 0 | 62949122 |
| Every step and the whole event, every 20th secondary suspended once | none | 1 event, 26,401 suspended tracks | 0 | login node |

The 4,096 events are not among the golden events. Each of the two rows excludes a rate of differing events above 0.073% at 95%.
This takes the events as independent and alike the production. Both rows use the same generated events. The official row matters most: without the null field, e- and e+ in the calorimeters go through the
field propagator.

The first comparison on 4,096 events was not valid: we had set the lean run with the null field against a run without it, and
the null field is not bit-identical. Since then `bench/gate/same_options.py` reads the options of both runs from the lines that their
workers print, and the job scripts stop if anything but the tested option differs. In the job 62947132 this check only printed its
result: the four lean pools passed it, and the four pools without the loop have the same options in their logs.

In the step comparison both sides use our tracking manager, one with the step of Geant4 and one with the lean step. Only the
comparisons of whole events are against Geant4's own tracking.

## Time

Four pools with and four without the lean loop, one after the other on one node, 1,024 events per pool at 16 x 16, start-up
left out:

| Options on both sides | Node-ms per event, without | With | Change of node time | Change of CPU time | Job |
|---|---|---|---|---|---|
| walk (official) | 148.74 | 144.62 | -2.8 ± 0.6% | -2.1 ± 0.4% | 62947132 |
| limit, walk and null field | 97.73 | 95.03 | -2.8 ± 0.1% | -2.7 ± 0.2% | 62946111 |

The errors are one standard error of the change, from the spread of the four pools. They do not include a difference between nodes.

The long run has 1,024 events per worker. One pool without the option and one with it ran on the same node (job 62948023):

| Walk (official) on both sides, per event | Without | With | Change |
|---|---|---|---|
| Node time, with start-up (ledger) | 142.7 node-ms | 142.1 node-ms | -0.4% |
| Node time, without start-up | 138.3 node-ms | 137.2 node-ms | -0.8% |
| CPU time of the event loop | 34.06 s | 33.41 s | -1.9% |

The CPU saving agrees with the short pools. The saving of node time is unresolved: with one pool each, the long run gives no error for the change.

The threads were busy for 96.2% of the event loop without the option and for 95.1% with it. We estimated the split of the rest from the stored times of each worker
(`bench/thread_time.py`), in seconds of thread time per event. A wait can be inside an event or between two events:

| Long run | CPU | Wait in the loop | Start and end of the loop | Largest wait of one worker |
|---|---|---|---|---|
| Without the option (62948023) | 34.06 | 0.25 | 1.11 | 0.37 |
| With the option (62948023) | 33.41 | 0.65 | 1.06 | 1.73 |
| No walk (62943469) | 38.56 | 0.68 | 1.33 | 1.76 |
| Walk (62943469) | 33.68 | 0.50 | 1.06 | 1.04 |
| Walk, limit and null field (62943469) | 22.24 | 0.25 | 0.74 | 0.46 |

Start and end of the loop take the same share in both pools, so the extra wait is in between, and most of it in a part of the workers. Five workers with the option waited for
more than 1 s per event. Six waited for about 0.2 s, as most workers did without the option. The slowest configuration of the table also has workers above 1 s, and
the fastest has none. Over these five pools the wait did not grow as the CPU time per event fell. The pair with and without the option alone went the other way. In a later pair with the
[zero-field driver](zero_field_steps.md#time-of-whole-events) the long waits were in the slower pool. The stored times can
not tell a lock from a thread that did not get a core. The times of each event would show more, but they were not kept.

In the short pools with 64 events per worker, the threads are busy for only 80% of the loop. Each thread has only four events, so the first and the last events weigh more in their node time.

Three long runs of the official configuration without the option, start-up included:

| Job | Node-ms per event |
|---|---|
| 62943469 | 143.9 |
| 62946725 | 140.0 |
| 62948023 | 142.7 |

They differ by up to 2.8%, so small changes have to be measured within one job.

## Where e- and e+ spend the time now

The profile of the next-targets page was made with the null field. We repeated it in the official configuration with the lean
loop (job 62947216). In 129 threads the samples lost their outer frames, and we do not know why. The shares come from the 144 threads without this
fault. The innermost function is known in both groups, and its shares agree within 0.25 points for every function.

| Group | % of the event loop |
|---|---|
| Field propagator in the calorimeters and the muon system, all charged particles | 12.0 |
| of which field value | 3.2 |
| of which Runge-Kutta stepper | 3.3 |
| of which chord finder and driver | 2.1 |
| of which the propagator itself, intersection locator and navigation | 3.4 |
| Navigation of e- and e+ in the ECals, all parts | 3.2 |

The magnetic field is exactly zero in these volumes, and the propagator integrates all the same. This is the target of the
next stage, in the idea register as X34.

## Navigation in the ECals after X34

A slab navigator (X23) could remove part of the navigation inside the ECals. We profiled again with the slab walk, the lean
loop, the zero-field shortcut and the truth arrays (job 62953993, 463,669 samples, of which 120,307 without outer frames are
left out). `bench/telemetry/navigation_share.py` gives, in % of the event loop:

| Particle | All its steps in the ECals | Navigation | Parts |
|---|---|---|---|
| e- and e+ | 30.4 | 3.25 ± 0.03 | locate 1.33, safety 1.04, step 0.89 |
| photon | 8.2 | 1.57 | 0.79 of it inside the slab walk |
| neutron | 12.2 | 0.92 | 0.47 of it inside the slab walk |
| others | 4.2 | 0.40 | |

The uncertainty is that of the sample count alone. The 26% of the samples without outer frames are not in these shares, and a sample counts as navigation by the
names of the functions in its stack, so the shares are estimates and not strict bounds. The same script gives 2.99 for e- and e+ on the profile before X34 (job 62947216), where the table above has 3.2 from an
earlier count. We have not found the reason for that difference of 0.2.

3.25% is the size of the target and not the expected saving. A slab navigator still has to compute the distance to the next plane and the safety, and
Geant4 still needs the touchable of the new volume.

### Shadow test for a slab navigator: criteria

These criteria were written before the run. `--electron-manager shadow` is the lean loop plus a comparison that changes
nothing. For every step of a moving e- or e+ that starts in an ECal slab it computes three things without the navigator: the safety and the
distance to the boundary from the solid of the slab, and the next volume from the slab table. It compares them with what
`G4Transportation` got from the navigator, bit for bit. The sample is the 256 golden events at 16 x 16 with the slab walk, the
zero-field shortcut and the truth arrays.

| Quantity | Passes if |
|---|---|
| output of the run with the comparison against the lean run | bit-identical in all 256 events. If it is not, the comparison disturbs the run and the counts below are only indicative |
| steps in the ECals that start in a slab of the table | at least 95%. Below that the target shrinks by the same factor |
| safety returned by the step | equal bits, or all unequal cases are in classes known before the step starts (first step of a track, step after a boundary, start on a surface) |
| distance, for steps limited by the geometry | the same rule |
| end point of such a step against start + distance x direction | the same rule |
| next volume after an exit through a plane, away from the sides | the neighbour of the table in every case |

A slab navigator can only be bit-identical if every unequal case can be recognised beforehand and given to the stock navigator.
So one unequal case outside the three classes stops X23 in this form until it is understood. If more than 20% of the steps
are in classes that need the stock navigator, the target shrinks accordingly and we compare again with the propagator
bookkeeping. The test does not cover the safety calls that multiple scattering makes on its own, and it measures no time.

### Shadow test: result

Four of the six criteria fail (job 62957674), so X23 in this form stops here. The criteria and the classes are as written before the run (commit `13dbd1d` of
[PR 92](https://github.com/murnanedaniel/Geant5/pull/92)). The comparison is with the values that `G4Transportation` returned. Those of the navigator itself were not recorded.

| Criterion | Result | Verdict |
|---|---|---|
| output with the comparison against the lean run | 256 of 256 events bit-identical | passes |
| steps in the ECals that start in a slab of the table | 686.8 of 687.3 million, 99.94% | passes |
| safety returned by the step | 131 million unequal cases outside the three classes | fails |
| distance, for steps limited by the geometry | 41 million | fails |
| end point of such a step | 26 million | fails |
| next volume after an exit through a plane | 10,712 of 102.1 million are not the neighbour of the table | fails |

Unequal cases by class, in million. The distance and the end point are compared only for steps limited by the geometry:

| Class of the step | Steps | Safety unequal | Limited by geometry | Distance unequal | End point unequal |
|---|---|---|---|---|---|
| none of the three classes | 428.79 | 131.47 | 41.07 | 41.07 | 25.82 |
| first step of a track | 155.66 | 1.27 | 2.72 | 2.72 | 1.53 |
| after a boundary, start on a surface | 102.39 | 16.21 | 58.61 | 56.24 | 16.77 |
| all | 686.84 | 148.95 | 102.40 | 100.03 | 44.13 |

46 more steps start on a surface without a boundary before them. For the next volume, 10,309 of the unequal cases are in none of the three
classes. Another 98,188 exits through the first or last plane of the stack have no neighbour in the table and are not in the 102.1 million.

The exits are those that the solid of the slab predicts. "Limited by geometry" counts the steps that Transportation made shorter than the other processes proposed.
A second run on the same events (job 62959983) gave the same counts and recorded more: in every one of these steps, and in no other, Transportation ended on a volume boundary.
So the tracks of these 10,712 exits did cross a boundary, but the volume behind it has another logical volume than the neighbour of the table. Two placements of the same logical volume
count as equal here.

The log keeps the first 12 unequal cases of each kind per worker, so these are examples and not a fair sample:

- Distance and end point: all logged differences are below 2e-12 mm. Over all classes the largest difference of the distance is about 0.0046 mm. The largest
  separation of the two end points is also about 0.0046 mm. We do not know the cause.
- Safety: in no unequal case of the run is the value of Transportation the larger one. Many logged examples differ by more than 0.01 mm. The largest
  difference over all classes is 0.95 mm.
- Next volume: no case was logged. We do not know the cause.

Two differences stay open: the 0.0046 mm in the distance, and the next volume at the 10,309 exits outside the classes.

The Geant4 source offers a possible reason for the rest. It is a hypothesis, and no step was recorded that tests it. Between the navigator and `G4Transportation` sits the
propagator. It asks the navigator along the chord between two computed points, and the direction and length of that chord
are rounded again. If the chord is shorter than what is left of the last safety, `G4VIntersectionLocator::IntersectChord`
does not ask the navigator at all and returns that remainder, which is smaller than the true safety. So the point of comparison
was downstream of the propagator, and a fair test of a navigator has to compare inside `G4Navigator`. That would be a new test
with its own criteria. It can not turn this result into a pass.

### What a slab navigator could save

The 3.25% by function, for e- and e+ in the ECals (profile 62953993):

| Part | % of the event loop | With a slab navigator |
|---|---|---|
| `G4Navigator` locate with set-up, its step and safety functions, `G4NormalNavigation`, `G4SafetyCalculator` | 1.9 | replaced by shorter code |
| reading the volume from the touchable, making touchables | 0.5 | stays |
| `G4SafetyHelper`, relocation within a volume | 0.6 | stays |
| distance functions of the solids | 0.2 | stays, for the same bits |

The replaced part still has to transform the point, find the distances and keep the state that Geant4 reads later. If half
of the 1.9% goes, the saving is about 1%. This is an estimate, and the half in it is a guess. The three classes hold 37.6% of the
steps in slabs, above the 20% of the criteria, so a navigator that leaves them to Geant4 would save less. We have no time per class and
give no number for that. X23 is parked.

In the same profile the propagator's own function and the intersection locator in the zero-field volumes take 2.4%
together, as before X34 (`bench/telemetry/propagator_rest.py`).
