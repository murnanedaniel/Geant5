# Two short tests before the next exact changes

Candidates 2 and 5 of the [ranking](what_is_left.md) each depend on one fact that a short test can settle. The criteria here are written before the runs.

## Is the HCal a stack of slabs? (X28)

The [walk](integrate_out.md) crosses the ECal slabs in one go. In the HCal it could save at most about 2% of the event loop. The ODD code builds the HCal with the same constructors as the ECals. The
run action `--slab-check HCal` applies the checks of the walk to the HCal, then places 20 million random points with random directions in a box around the detector. It uses
a navigator of its own.

| Quantity | Passes if |
|---|---|
| staves in the barrel and in the endcaps | at least one each |
| checks of the walk: no rotation, only boxes and trapezoids, no gap or overlap above 1e-9 mm, every slab volume placed once | no problem |
| points of the HCal regions that are in a slab of the table | at least 90% |
| lines that leave a slab through a plane, away from the sides: next volume | the neighbour of the table in every case |
| the same lines: distance from the navigator against the solid of the slab | equal within 1e-9 mm in every case |

The same test on the ECal, where the walk is in use, is the control and has to pass first.

The first run (job 62961341) did not pass, and neither did its control. In the ECal 0.04% of the lines came to another volume, in the HCal 0.24%. The test had left out a condition of the
walk. The layers have different widths, so a line can leave through a plane at a point beyond the side of the next layer, and the walk stops there. These lines are now counted by themselves. The criteria did not
change, and both regions are tested again.

If one line fails, the walk is not extended to the HCal in this form. The test measures no time.

Result of the second run (job 62961730):

| Quantity | ECal, control | HCal |
|---|---|---|
| staves, slabs | 2, 768 | 2, 288 |
| problems found by the checks of the walk | 0 | 0 |
| points in a slab | 99.6% | 99.1% |
| lines that leave through a plane | 115,742 | 2,276,511 |
| of these, another volume than the table | 0 | 0 |
| of these, another distance | 0 | 0 |
| left out: lines beyond the side of the next layer | 43 | 5,447 |

The last row has the same number of lines as failed in the first run, with the same random points. So the HCal is a stack of slabs in the sense of the walk, and the walk can be extended to it. Whether it saves time is open. Our estimate
is 1% to 1.5% of the event loop. The run printed one stack each for barrel and endcap in both regions. The job does not judge the numbers by itself, they are read against the table of criteria. The test used the stock libraries of the image and the same geometry as production.

## Two values per instruction (X37)

`G4UrbanMscModel::SampleCosineTheta` evaluates up to ten exponentials and logarithms, and the fluctuation model has a loop with one division per random number. Pairs of independent
values can share an instruction without a changed bit. `bench/telemetry/pair_replay.cpp` measures what this gives before we touch Geant4. It has the exponentials and logarithms of one sampled angle, with
the dependencies between them, and the division loop. The inputs are made up and cover the range of the model. It runs on 256 threads, with the compiler flags of the production build.

The time saved per call is multiplied by all 3.04 million steps of e- and e+ per event. This is the most it can give, because not every step samples an angle or an ionisation loss.

| Quantity | Passes if |
|---|---|
| results in pairs against one by one | no bit differs |
| the larger saving of the two angle cases plus the saving of the loop at 8 numbers | at least 1.0% of 122.2 node-ms per event |

If it passes, the next step is the same comparison with recorded calls. Below 1.0% we stop, because the true saving is smaller than this limit.

Result of job 62960863, 256 threads on one node, three repeats:

| Case | One by one | In pairs | At most this share of an event |
|---|---|---|---|
| angle, path below 0.01 mean free paths | 208 ns | 158 ns | 0.49% |
| angle, path above 0.01 mean free paths | 228 ns | 168 ns | 0.59% |
| loop, 8 numbers | 14.6 ns | 16.4 ns | no saving |

No bit differs, in 3 x 1.02 billion function values and in all results. The pairs save a quarter of the time of the functions, but some of the functions need the result of another one, and the processor already works on independent calls
at the same time. The loop does not gain, because the sum has to be made in order. With every step of e- and e+ counted as a call, the saving is 0.6%, below the 1.0% we asked for, so we stop here. The inputs are made up, so
the time per call is that of the replay. We did not measure it inside Geant4.
