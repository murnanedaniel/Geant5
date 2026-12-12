# The rest of Geant4: the pass without calorimeter EM

Work package 5, 2026-12-12. Question: how much CPU time does the Geant4 pass take when calorimeter e-, e+ and photons are not
tracked, and where does it go? A GPU transport plan for calorimeter EM ([GPU step ceiling](gpu_step_ceiling.md)) leaves this
time on the host, so it sets the floor of any such plan. Approved by the project lead with 1.5 node-hours from the moonshot
budget.

State: measured. The prediction below was committed before the job (cd0e9e5). Job 63064978, two CPU nodes in the regular
queue, 47 minutes. Results in `results/rest-of-geant4-2026-12-12/`.

Result: without calorimeter EM, the Geant4 pass takes 25.5 node-ms per event. The prediction was 39, with a range of 35 to 44. The
prediction was wrong because it held the rest of the event fixed. It is not: calorimeter showers also make the EM particles
that leave the calorimeters, and most of the work outside stepping. The calorimeter hadronic part is 15.0 node-ms, as
predicted.

## Method

The build and settings are those of the official figure ([drop profile](drop_profile.md), job 63025170):

| Setting | Value |
|---|---|
| Build | pgo3 |
| Options | the drop (`deep_*=0.3`), slab walk, lean electron manager, time limit and readout window, constant field, events handed out one at a time |
| Layout | 16 processes x 16 threads |
| Events | every process the same 1,024 golden events, seed 3001 |
 The benchmark plugin is
built from this checkout with the stored profile of that build, so it has the region fix of PR 128.

| Pass | What | Node |
|---|---|---|
| O | the official options, 1,024 events per process | both |
| X | the same with `--em-stop calo`: calorimeter e-, e+ and photons are banked when made or when they enter, and not tracked; no bank files are written | both |
| P | X with 128 events per process under perf (cycles:u, 199 Hz, no call stacks), self time by symbol in the event loop | 0 |
| C | the step profiler (`bench.py costmap`, 64 profiled and 64 plain one-thread workers, 4 events each) with the options of X | 1 |

Node 0 runs O, X, P and node 1 runs X, O, C, so the two timed pools run in both orders. The job is
`bench/jobs/rest.sbatch` and `bench/jobs/rest_node.sh`.

Checks before a number is used, in every pool: every worker ends with code 0; the drop is on with its limits in every worker;
the libraries are those of the build. In X and P, every worker's bank resolves the six calorimeter regions (four calorimeter
regions and the two absorber regions) and any bank summary that is printed has six regions and `found_inside=0`. Threaded workers do not print it, because their
stacking actions are not destroyed at exit. In C, `bench/gate/em_stop_plates.py` checks the one-thread profiled workers: no
calorimeter EM step, the six regions, and a summary with `found_inside=0`.

The split of X:

| Part | Source |
|---|---|
| Calorimeter hadronic: steps of hadrons and their non-EM products in the ECal and HCal | step profiler, share of the event cycle |
| EM and other particles outside the calorimeters | step profiler |
| Event work outside stepping (truth, output, event set-up) | step profiler: event cycle minus stepping |
| Navigation, scoring, truth, output, hadronic and EM physics, the stepping core, random numbers, libm, allocator | perf self time by symbol, grouped by `bench/telemetry/rest_parts.py` |
| Start-up, idle and wait | pool timing |

The symbol groups were written before the run. Their unassigned share is reported, and above 15% the perf split is marked
incomplete. Profiler shares are applied to the work of X (node time minus start-up, idle and wait).

## Prediction

Written before submitting. The shares come from the cost map of the official build (job 63045412), the work from the
[drop profile](drop_profile.md):

| Official build | Value |
|---|---|
| Calorimeter EM, share of the event cycle | 55.6% |
| Calorimeter non-EM | 19.5% |
| EM outside the calorimeters | 12.3% |
| Other particles outside the calorimeters | 2.9% |
| Event cycle outside stepping | 9.7% |
| Work of the event loop | 79.85 node-ms |
| Rest of the node time | 3.8 node-ms |

Removing the calorimeter EM share from the work gives:

| Node-ms per event | Prediction | Range |
|---|---|---|
| O, node time | 83.6 | 82 to 85.3 (2%) |
| X, node time | 39 | 35 to 44 |
| Calorimeter hadronic | 15.5 | 12 to 19 |
| EM outside the calorimeters | 10 | 7 to 12 |
| Other particles outside the calorimeters | 2.3 | 1.5 to 3.5 |
| Event work outside stepping | 8 | 5 to 10 |
| Start-up, idle and wait | 4 | 3 to 5 |
| Navigation, all particles (perf) | 11 | 8 to 14 |

The bank's own cost (about 73,000 banked particles per event) is expected below 1 node-ms. If X is far above 39, the time
that calorimeter EM takes is smaller than the cost map gives, or banking costs more than expected; the profiler pass C
separates the two.

## Results

All pools ended with every worker at code 0, and every check of the method passed:

- the drop on with its limits in every worker;
- the libraries of the build;
- single events per batch;
- in X and P, the six regions resolved in every worker;
- in C, no calorimeter EM step in the four profiled workers checked, with the six regions and `found_inside=0`.

| Node-ms per event | Node 0 | Node 1 | Mean | Prediction |
|---|---|---|---|---|
| O, node time | 85.3 | 85.4 | 85.3 | 83.6 (82 to 85.3) |
| X, node time | 25.4 | 25.6 | 25.5 | 39 (35 to 44) |
| X, steady event loop | 23.0 | 23.3 | 23.1 | |

O ran 2.0% above 83.6, at the edge of its range, on both nodes and in both orders. It uses the plugin rebuilt from this
checkout. X is 0.30 of O on both nodes.

### Where the time of X goes

Shares of the one-thread event cycle from the step profiler (pass C), applied to the steady event loop of X (23.1 node-ms). The
official cost map (job 63045412) is given for comparison, per event in one-thread CPU seconds, so that the parts can be
compared directly:

| Part | Share of X's cycle | Node-ms per event in X | Prediction | One-thread s per event, official | One-thread s per event, X |
|---|---|---|---|---|---|
| Calorimeter hadronic: hadrons and their non-EM products in the ECal and HCal | 65.0% | 15.0 | 15.5 (12 to 19) | 2.36 | 2.29 |
| EM particles outside the calorimeters | 20.4% | 4.7 | 10 (7 to 12) | 1.49 | 0.72 |
| Other particles outside the calorimeters | 10.0% | 2.3 | 2.3 (1.5 to 3.5) | 0.35 | 0.35 |
| Event work outside stepping | 4.6% | 1.1 | 8 (5 to 10) | 1.18 | 0.16 |
| Start-up, idle and wait (node time minus steady loop) | | 2.4 | 4 (3 to 5) | | |
| Calorimeter EM | 0% | 0 | 0 | 6.74 | 0 |

The calorimeter hadronic part and the other particles outside the calorimeters did not change when calorimeter EM was removed.
Two parts fell:

- EM particles outside the calorimeters fell by half. The missing half are most likely EM particles that calorimeter showers
  send back into the tracker and the world volume. The step profiler does not record where a particle was made, so this is
  not shown directly.
- Event work outside stepping fell by 86%. The bank removes the calorimeter EM hits, their contributions and their truth
  records. That work stays with calorimeter EM in any transport plan.

So the cost of calorimeter EM showers, everything they cause included, is O minus X: 59.8 node-ms per event, 70% of the node
time. The 46.5 node-ms of the step profiler counts only their own steps.

Profiler shares come from one-thread workers and are applied to a 16 x 16 pool, where memory and threads are shared. The steps
per event fell from 4.80 M to 0.60 M. The peak memory of the node halved, from 75 to 38 GB.

### By code, from perf

Self time by symbol in the event loop of pass P (2.20 M samples, 128 events per process), grouped by `bench/telemetry/rest_parts.py`.
4.2% of the samples are in no group, below the 15% limit. Shares applied to the steady loop of X:

| Part | Share of samples | Node-ms per event |
|---|---|---|
| Hadronic physics | 32.4% | 7.5 |
| Navigation (geometry, transportation, field propagation, slab walk) | 26.2% | 6.1 |
| Stepping and tracking core | 16.6% | 3.8 |
| Electromagnetic physics (outside the calorimeters, and ionisation of hadrons) | 8.5% | 2.0 |
| Math library | 4.2% | 1.0 |
| Allocator and libc | 3.4% | 0.8 |
| Random numbers | 2.9% | 0.7 |
| Scoring | 0.7% | 0.2 |
| Truth | 0.6% | 0.1 |
| Output | 0.3% | 0.1 |
| Unassigned | 4.2% | 1.0 |

Navigation is 6.1 node-ms, below the predicted 8 to 14, because the whole of X is smaller than predicted. Its share of 26% is
inside the range of shares that the prediction implied, 21% to 36%. The largest unassigned symbol is `G4Proton::Definition()`
(1.1%), a particle-table lookup called from hadronic code.

### What this means for a GPU transport plan

If calorimeter EM went to GPUs, its steps, hits and truth go with it. The host would keep about 25.5 node-ms per event, plus
the cost of handing particles over and taking hits back. That is above the 8 node-ms target of the moonshot even with GPU time
free. The calorimeter hadronic part alone, 15.0 node-ms, is above it too. A plan for 8 node-ms would also have to move or cut
calorimeter hadronic transport, and its navigation and hadronic physics.

## Budget

Two CPU nodes in the regular queue for at most 1 hour, about 1.5 node-hours:

| Pass | Minutes per node |
|---|---|
| O | 23 |
| X | 11 |
| P or C | 3 to 5 |
| plugin build and checks | about 5 |

