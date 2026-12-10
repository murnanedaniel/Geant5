# Field integration where the field is zero

The magnetic field of the detector is exactly zero in the calorimeters and the muon system, and Geant4 integrates the motion of charged particles
there all the same. The option `--zero-field on` shortens this integration and is off by default (X34 in the [idea register](../ideas.md)).
In 4,391,040,951 shortened calls from 1,024 golden events no result differed from stock Geant4. In a replay a call took 9% of the stock time.
Whole events need 8.4 ± 0.4% less CPU time in the official configuration (short pools, earlier version of the driver). On top of the lean e-/e+ step
one long run gave 6.6% (final version). The output was bit-identical in every comparison below.

The study used the profile-guided build with the slab walk and the lean e-/e+ loop, at 16 x 16 on one node (job 62948274). The code is
`bench/plugin/src/Geant5ZeroFieldStudy.cpp`.

## What Geant4 computes

We read Geant4 11.3.2 and DD4hep. The run uses `G4ClassicalRK4` in `G4IntegrationDriver<G4MagIntegratorStepper>`, which the job
printed. `G4PropagatorInField` and the intersection locator reach the integration only through two calls of this driver.

`AdvanceChordLimited`, for each part of a step:

1. Trial step h = min(requested length, 0.999 x kept estimate).
2. Direction u = p x (1/sqrt(p.p)), then the stepper with two half steps and one full step. This takes 11 field values and 11 directions. With zero
   field the momentum change is a zero, so all 11 directions have the same bits.
3. For each coordinate, with w = u + u + 2(u + u): middle m = y + ((h/2)/6) w, two half steps a = m + ((h/2)/6) w, one step b = y + (h/6) w, error e = a - b,
   end point a + e/15.
4. Distance d of the middle from the chord. It is only rounding noise, but it enters the kept estimate,
   h sqrt(0.25 mm / d). If d is zero the old estimate stays.
5. The step is accepted if d is below 0.25 mm and |e| below epsilon h.
6. The end state: kinetic energy again from the momentum, direction again from the momentum, both times and the polarization set to zero, length plus h.

`AccurateAdvance`, called by the intersection locator: the same steps 2, 3 and 6 in one go, without the distance and the estimate.

## What can be left out

| Quantity | Shortened code |
|---|---|
| 11 field values, 11 directions | no field value, one direction. It also serves as the direction of the end state, which is the same expression |
| End position | all operations of step 3 in the same order. With the straight line y + h u, 87% of the calls give other bits |
| Distance from the chord, kept estimate | all operations |
| Momentum, charge, mass | unchanged |
| Kinetic energy, length, times, polarization | all operations of step 6 |
| Test of the error | compared without the square root if the result is certain, else the stock code |
| Safety, intersections with the geometry, epsilon, zero-step and looping counters, last step length | not touched: the propagator and the locator stay as they are and get the same input |
| Work arrays of the stepper, counters of calls, trials and bad steps | not reproduced. Geant4 11.3.2 reads the arrays only in the driver, right after they are written, and the counters only to print them |
| Warning about a bad step | not reproduced. It exists only in Geant4 builds with `G4DEBUG_FIELD` |

The stock code answers the call if a momentum component is zero (the sign of the zero could change), if the step is so short that the error
test is not certain, or if the locator passes a first step. It also answers outside the range for which we checked the rounding: positions and
steps of 1 km or more, and momenta that are not between 10^-15 and 10^15 MeV.

Two conditions are not checked during the run. The same bits need a finite product of the charge coefficient and the inverse momentum. Geant4 uses the charge times
299.8 as the coefficient, so with these momenta no real particle comes near the limit. The field is checked once per process, at the start of the first run. A job that changes the
detector or its field between two runs of one process can not use the option. Our jobs have one run per process.

The builds have no fused multiply-add: we found no such instruction in the production `libG4geometry`, `libDDG4` and `libDDCore`. In a build with it
the compiler chooses which operations to fuse, and the identity would have to be shown again.

## How the code knows that the field is zero

The field is one solenoid with 3 T inside r = 1160 mm. A shell with 0.5 T follows up to r = 1200 mm. Both end at |z| = 3000 mm. DD4hep adds nothing outside, so the value is an exact zero.
The study reads these numbers from the field object and refuses any other type of field.

A zero at the start point is not enough, because the trial step can reach into the field before the geometry stops it. All points at which the stock
code asks for the field lie on the line from the start point, no further than h. The shortened code is therefore used only in one of these cases,
each with a margin of 0.001 mm:

- The start point is further than h from the cylinder, in r or in |z|.
- The start point is outside in r and the direction does not reduce r, or the same in |z|.

The volume does not matter. Of the calls that start outside, the stock code answers 0.3%: 0.1% near the edge of the field and 0.2% with very short steps. In all shortened calls
the field was also read at the start, the middle and the end, and it was zero every time.

## Comparison

Each call in the events was answered by the stock driver, and the shortened code got the same input and kept state. We compared 18 values bit for bit: position,
momentum, direction, kinetic energy, length, both times, polarization, kept estimate and return value.

| Calls | `AdvanceChordLimited` | `AccurateAdvance` |
|---|---|---|
| All | 4,177,160,256 | 616,273,401 |
| Start outside the field | 3,885,556,328 | 519,453,150 |
| Shortened | 3,872,031,516 | 519,009,435 |
| Differing | 0 | 0 |

They belong to 4,030,009,342 calls of the propagator, inside and outside the field. A sample of 17,920,000 calls was kept in memory and replayed after the last event. Again none
differed.

## Time

| Replayed call, without the copy of the input | Stock | Shortened | Ratio |
|---|---|---|---|
| `AdvanceChordLimited` | 484 ns | 45 ns | 0.094 |
| `AccurateAdvance` | 463 ns | 29 ns | 0.062 |
| Weighted with the calls in the events | | | 0.090 |

Two estimates of the saving in whole events, both with the ratio from the replay:

- From the [profile](electron_step.md): stepper, field value, chord finder and driver take 8.6% of the event loop in these volumes. The ratio gives 7.8%.
- From the replay: 1.9 s of the 30.0 s CPU time per event, or 6.3%. The replay runs with warm caches, so a call in the event can cost more.

The whole propagator in these volumes takes 12.0%. The rest of it, 3.4%, is not shortened here.

## The option

`--zero-field on` uses the shortened code (`Geant5ZeroFieldDriver.cpp` in `bench/plugin`). A driver stands in front of the stock driver of each thread and passes on
every call that it does not cover. The kept estimate stays in the stock driver, so the two can follow each other in any order. With `--zero-field check`
the stock driver answers, and the shortened code is compared with it.

The run stops at its start in these cases:

- The field is anything but one solenoid with constant values.
- The field object that Geant4 asks is not zero at one of 30,300 points right outside this solenoid, or is zero in its middle.
- The driver, the stepper or the equation of motion is another one.
- The libraries with the stock code contain fused multiply-add instructions (FMA3). The start-up code scans them as loaded. It does not check
  that they are Geant4 11.3.2.
- One of 20,000 made-up calls gives other bits than the stock driver.

We did not test another equation of motion, a field object that disagrees with the solenoid, or a run on a Geant4 library with fused multiply-add. With one event per case, a second solenoid, a constant field on top, another stepper and another driver all stopped the run, and the normal
configuration finished (`bench/gate/zero_field_refusals.py`, job 62949487). The scan finds such instructions in the mathematics library of the system and none in the production Geant4. A plugin built with the
plain straight line stops, because 17,314 of the calls differ (job 62948561).

## Whole events

With the option against the same run without it, all collections compared bit for bit (`bench/gate/bitwise.py`):

| Options on both sides | Sample | Differing events | Job |
|---|---|---|---|
| walk (official) | 256 golden events, one thread | 0 | 62948900 |
| walk (official) | 256 golden events, 16 x 16 | 0 | 62948900 |
| walk (official) | 4,096 new events, 16 x 16 | 0 | 62948901 |
| walk and lean e-/e+ step | 4,096 new events, 16 x 16 | 0 | 62948902 |
| every 20th secondary suspended once | 16 events, one thread | 0 | 62948900 |
| every 20th secondary suspended once, lean e-/e+ step | 16 events, one thread | 0 | 62948900 |
| walk and lean e-/e+ step, final version | 256 golden events, 16 x 16 | 0 | 62949487 |
| every 20th secondary suspended once, lean e-/e+ step, final version | 16 events, one thread | 0 | 62949487 |
| walk (official), final version, against the stored run without the option of job 62948901 | 4,096 new events, 16 x 16 | 0 | 62949488 |
| walk (official), plugin built after the merge with the readout window (#79) | 256 golden events, 16 x 16 | 0 | 62952106 |
| walk, lean e-/e+ step, truth arrays, 25.5 ns limit and the 25 ns window in the job | 256 golden events, 16 x 16 | 0 | 62953980 |
| the same | 1,024 new events, 16 x 16 | 0 | 62953980 |
| the same, plugin built after the merge of main at 2934ac8 | 256 golden events, 16 x 16 | 0 | 62957182 |

The walk can not be combined with the suspension test. Each row with 4,096 events excludes a rate of differing events above 0.073% at 95%, if the events are independent and
alike the production. All three use the same generated events. The counters in the logs show the shortened code in use in every worker with the option and in none without it.

After the first runs we added the bounds on positions, steps and momenta and two checks at the start. The rows with "final version" are with the code as it is now.

## Time of whole events

We ran eight pools one after the other on one node, 16 x 16 with the walk, in the order off, on, on, off and again (job 62949014). Each pool simulates
the same 1,024 events.

| Mean of four pools, per event | Off | On | Change |
|---|---|---|---|
| Node time without start-up | 146.9 node-ms | 135.0 node-ms | -8.1 ± 0.4% |
| CPU time of the event loop | 30.39 s | 27.83 s | -8.4 ± 0.4% |

The errors are from the scatter of the pools on this node. Another node or other events are not included.

This is slightly more than the estimates from the replay and the profile. Both use the ratio measured with warm caches and come from runs with the lean e-/e+ step. This
run is without it. We did not test which of the two explains the difference.

The plugin of this job was the version before the bounds on positions, steps and momenta. The official configuration was not timed with the final version.

The final version, built before the merge with the readout window, was timed in a long run with 1,024 events per worker, one pool without and one with the option on the same node (job 62948939). Both
pools have the lean e-/e+ step as well, so this is not the official configuration.

| Per event | Off | On | Change |
|---|---|---|---|
| Node time with start-up (ledger) | 144.3 node-ms | 128.9 node-ms | -10.7% |
| Node time without start-up | 134.3 node-ms | 123.9 node-ms | -7.8% |
| CPU time of the event loop | 32.51 s | 30.36 s | -6.6% |

For the effect of the driver we use the CPU time. The change of node time is what this pair measured, but the two pools did not wait alike: three workers of the pool
without the option waited about 3 s per event in the loop, and the same three ended last. The saving of node time is therefore not resolved. Estimated split of the thread time (`bench/thread_time.py`), in seconds per event:

| Pool | CPU | Wait in the loop | Start and end of the loop | Largest wait of one worker |
|---|---|---|---|---|
| Off | 32.51 | 0.82 | 1.09 | 3.18 |
| On | 30.36 | 0.34 | 1.01 | 0.63 |

In the long run of the [lean step](electron_step.md#time) the long waits were in the pool with the option. Here they are in the pool without it. We do not know their cause.
With one pool each we have no estimate of the difference between runs.

## Against the null field

The null field removes the field from the calorimeters and the muon system. It saves more time, but it changes the hits. We timed both in one job, with the walk
and the lean e-/e+ step in all arms, three pools per arm on one node (job 62949489, final version of the driver). Start-up is left out. The errors are from the scatter of the three pools.

| Per event | Node time | CPU time |
|---|---|---|
| Neither | 144.2 node-ms | 29.64 s |
| Zero-field driver | 130.6 node-ms | 27.37 s |
| Null field | 124.9 node-ms | 25.45 s |
| Both | 123.3 node-ms | 25.71 s |

| Change | Node time | CPU time |
|---|---|---|
| Zero-field driver | -9.4 ± 0.7% | -7.6 ± 0.9% |
| Null field | -13.4 ± 0.5% | -14.1 ± 1.2% |
| Null field on top of the zero-field driver | -5.6 ± 0.7% | -6.1 ± 0.3% |

In this job the driver alone gave about half of the CPU saving of the null field alone, with the same bits. These are pools with 64 events per worker. The difference at
full length is not measured.

## What is left of the propagator

In the profile, the part that is not shortened is 3.4% of the event loop:

| Part | % of the event loop | Can it go with the same bits? |
|---|---|---|
| Navigation along the step | 1.1 | no, it finds the next volume |
| The propagator's own function | 1.9 | in part: it copies the state of the track several times per call |
| Intersection locator | 0.5 | most of it: each call fills ten work copies of the track, which are only needed when the path bends |

At most 2.4% can go. We did not test how much of it can go with the same bits. The locator can be exchanged through an interface of Geant4. The propagator's function can not, so it would need a change in Geant4.
