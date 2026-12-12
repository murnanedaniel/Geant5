# The rest of Geant4: the pass without calorimeter EM

Work package 5, 2026-12-12. Question: how much CPU time does the Geant4 pass take when calorimeter e-, e+ and photons are not
tracked, and where does it go? A GPU transport plan for calorimeter EM ([GPU step ceiling](gpu_step_ceiling.md)) leaves this
time on the host. It is the host part of a plan that moves only calorimeter EM, with the host on a CPU node like this one. Approved by the project lead with 1.5 node-hours from the moonshot
budget.

State: measured. The prediction below was committed before the job (cd0e9e5). Job 63064978, two CPU nodes in the regular
queue, 47 minutes. Results in `results/rest-of-geant4-2026-12-12/`.

Result: without calorimeter EM, the Geant4 pass takes 25.5 node-ms per event. The prediction was 39, with a range of 35 to 44. The
prediction was wrong because it held the rest of the event fixed. It is not: removing calorimeter showers also removes two
thirds of the EM steps outside the calorimeters, and most of the hits and contributions. The calorimeter non-EM part, mostly
hadronic, is 15.0 node-ms, as predicted. A review by Astra 6.3 (`review_astra.md`) checked the numbers; its corrections are
in this page.

## Method

The build and settings are those of the official figure ([drop profile](drop_profile.md), job 63025170):

| Setting | Value |
|---|---|
| Build | pgo3 |
| Options | the drop (`deep_*=0.3`), slab walk, lean electron manager, time limit and readout window, constant field, events handed out one at a time |
| Layout | 16 processes x 16 threads |
| Events | every process the same 1,024 golden events; worker w has seed 3001 + w (3001 to 3016) |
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

Checks before a number is used, in the timed and perf pools O, X and P: every worker ends with code 0; the drop is on with its
limits; the Geant4 libraries are those of the build. Some of these checks count matching lines over all the logs of a pool
rather than test each worker on its own. In X and P, every worker's bank resolves the six calorimeter regions (four calorimeter
regions and the two absorber regions) and any bank summary that is printed has six regions and `found_inside=0`. Threaded workers do not print it, because their
stacking actions are not destroyed at exit. In C, which has its own checks, `bench/gate/em_stop_plates.py` checks four of the 64 one-thread profiled workers: no
calorimeter EM step, the six regions, and a summary with `found_inside=0`.

The split of X:

| Part | Source |
|---|---|
| Calorimeter non-EM, mostly hadronic: steps of hadrons and other non-EM particles in the ECal and HCal | step profiler, share of the event cycle |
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
- in C, no calorimeter EM step in the four profiled workers checked, with the six regions and `found_inside=0`; the merged
  cost map of C has no calorimeter EM step in any of its 256 profiled events, and 89 M calorimeter non-EM steps;
- every threaded X and P process reports no photon slab walk.

The checks do not exclude stopping too much. A particle stopped outside the calorimeter regions would pass them, and threaded
runs print no bank summary. The steps per event that should not change did not:

| Steps per event | Official cost map | X |
|---|---|---|
| Calorimeter non-EM | 347,470 | 347,490 |
| Other particles outside the calorimeters | 78,121 | 78,182 |
| EM outside the calorimeters, still tracked in X | 532,923 | 179,029 |

| Node-ms per event | Node 0 | Node 1 | Mean | Prediction |
|---|---|---|---|---|
| O, node time | 85.3 | 85.4 | 85.3 | 83.6 (82 to 85.3) |
| X, node time | 25.4 | 25.6 | 25.5 | 39 (35 to 44) |
| X, steady event loop | 23.0 | 23.3 | 23.1 | |
| O minus X | 59.9 | 59.8 | 59.9 | |

O ran above 83.6 on both nodes and in both orders, by about 2% (table above); node 1 is just outside the range. X is 0.30 of O on both nodes.

The drift of O from 83.6 has three candidate causes. None was tested:

| Candidate | What points to it |
|---|---|
| The plugin | The 83.6 run used the official plugin of commit 0386e72. This job built the plugin from main with the same stored profile. Since 0386e72 the electron manager, the code of the calorimeter e- and e+ step, changed in 549 lines (PR 132, census mode), and the bank and the EM settings changed too. The build gave 482 profile-mismatch warnings, 478 of them for changed source locations. Code that no longer matches its profile can be less well optimised, and it would slow O, which is mostly calorimeter EM, more than X. |
| The nodes | The drop pools saw about 1% between two nodes in the same arm. Here both nodes gave 85.3 and 85.4, so a single slow node does not explain it. |
| The date | Other jobs on the system share the file systems and the network, and the workers read the input from CFS. Nothing in this job measures it. |

Our hypothesis is the plugin, because it is the one change between the two runs that we know of; the other two are not ruled
out. The test is one node running O with the official plugin and with the plugin rebuilt from main,
side by side, in both orders.

### Where the time of X goes

Shares of the one-thread event cycle from the step profiler (pass C), applied to the steady event loop of X (23.1 node-ms). The
official cost map (job 63045412) is given for comparison, per event in one-thread CPU seconds. The two cost maps used different
seeds and DD4hep builds.

| Part | Share of X's cycle | Node-ms per event in X | Prediction | One-thread s per event, official | One-thread s per event, X |
|---|---|---|---|---|---|
| Calorimeter non-EM: hadrons and other non-EM particles (muons, neutrinos, ions) in the ECal and HCal | 65.0% | 15.0 | 15.5 (12 to 19) | 2.36 | 2.29 |
| EM particles outside the calorimeters | 20.4% | 4.7 | 10 (7 to 12) | 1.49 | 0.72 |
| Other particles outside the calorimeters | 10.0% | 2.3 | 2.3 (1.5 to 3.5) | 0.35 | 0.35 |
| Event cycle outside stepping | 4.6% | 1.1 | 8 (5 to 10) | 1.18 | 0.16 |
| Start-up, idle and wait (node time minus steady loop) | | 2.3 | 4 (3 to 5) | | |
| Calorimeter EM | 0% | 0 | 0 | 6.74 | 0 |

The steady loop includes some idle time of threads, which the prediction counted with start-up and wait, so the two use
slightly different denominators.

The steps of the calorimeter non-EM part and of the other particles outside the calorimeters did not change when calorimeter EM
was removed; the one-thread time of the calorimeter non-EM part fell by 2.8%.
Two parts fell:

- EM outside the calorimeters: its steps fell by 66% and its time by 52% (table above). Most likely these
  are EM particles that calorimeter showers send out into the tracker, the muon system and the world volume: EM steps in the
  muon endcaps fell from 44 M to 2 M over the profiled events. The step profiler does not record where a particle was made,
  so the origin is not shown directly.
- The event cycle outside stepping fell by 86%. Part of this is the profiler itself: it keeps its own bookkeeping out of the
  step times, so the bookkeeping lands outside stepping, and it falls with the steps. The difference between profiled and
  plain workers fell by 0.91 s per event, close to the whole fall of 1.02 s. So the profiler can't say how much of the fall is
  real work. The threaded pools show that real output work fell (readout counts of worker 0 of node 0):

  | Per event | O | X |
  |---|---|---|
  | Calorimeter contributions | 241,000 | 16,700 |
  | Calorimeter cells | 37,300 | 12,900 |
  | Tracker hits | 6,700 | 4,300 |
  | Output | 5.0 MB | 1.1 MB |

So removing calorimeter EM showers saves 59.9 node-ms per event, 70% of the node time. That is the net saving of this change;
it also includes any effect of the smaller memory use, and the work outside stepping above, and not all of it is work that a GPU
could take. The 46.5 node-ms of the step ceiling is the calorimeter EM share of the profiled event cycle (55.6%) applied to the
whole node time. Applied to the event work of the prediction instead, the same share gives 44.4.

Profiler shares come from one-thread workers and are applied to a 16 x 16 pool, where memory and threads are shared. The steps
per event fell from 4.80 M to 0.60 M. The peak memory used on the node fell from 170 to 72 GB. The summed memory of the workers fell
by half.

### By code, from perf

Self time by symbol in the event loop of pass P (2.20 M samples, 128 events per process). Two groupings, both by
`bench/telemetry/rest_parts.py`:

- written before the run: patterns matched against the whole symbol with its argument list;
- corrected after the review: patterns matched against the function name only, with explicit entries first for symbols that
  the first grouping put in the wrong group, and a group for shared C++ runtime. Examples:
  - the field propagation of the constant field (`Rk4::rhs`, `constantChord`, `shortChord`, `ZeroDriver`) was in the stepping core;
  - `G4UrbanFluctuation` was there too;
  - `Geant4Output2EDM4hep` was in scoring and truth;
  - `__dynamic_cast` and `__do_dyncast` were in the allocator;
  - and argument types such as `G4Navigator*` put other functions into navigation.

Shares applied to the steady loop of X:

| Part | Before the run: share | Corrected: share | Corrected: node-ms per event |
|---|---|---|---|
| Hadronic physics | 32.4% | 34.2% | 7.9 |
| Navigation (geometry, transportation, field propagation, slab walk) | 26.2% | 28.2% | 6.5 |
| Stepping and tracking core | 16.6% | 8.9% | 2.1 |
| Electromagnetic physics (outside the calorimeters, and ionisation of hadrons) | 8.5% | 9.2% | 2.1 |
| Shared C++ runtime (Lorentz vectors, dynamic casts, thread-local access) | | 6.6% | 1.5 |
| Math library | 4.2% | 4.2% | 1.0 |
| Allocator and libc | 3.4% | 2.1% | 0.5 |
| Random numbers | 2.9% | 2.9% | 0.7 |
| Scoring | 0.7% | 0.8% | 0.2 |
| Truth | 0.6% | 0.6% | 0.1 |
| Output | 0.3% | 0.4% | 0.1 |
| Bank | | 0.2% | 0.04 |
| Unassigned | 4.2% | 1.8% | 0.4 |

The largest symbols of each corrected group are in `node0/perf_parts_corrected.txt`. Navigation is 6.5 node-ms, below the
predicted 8 to 14, because the whole of X is smaller than predicted. Its share of 28% is inside the range of shares that the
prediction implied, 21% to 36%.

### What this means for a GPU transport plan

These are conditional scenarios. None of their gains was measured. X removes shower transport and writes no bank; a real handover has to
return particles, make hits, keep truth associations, write output and synchronise, and none of that was measured.

The CPU node of this job has 128 cores. A GPU node has 64 cores and 4 A100. If the host part runs on the GPU node, it takes
about twice as long per node: about 51 GPU-node-ms per event for the 25.5 measured here, if it scales with cores. Even on a
CPU node, the host part (25.5 node-ms) is above the 8 node-ms target of the moonshot with GPU time free. The calorimeter non-EM
part alone, 15.0 node-ms, is above it too. A plan for 8 node-ms would also have to move or cut calorimeter hadronic transport,
with its navigation and hadronic physics.

### The GPU kill line again, with what showers cause

The kill line of the [step ceiling](gpu_step_ceiling.md) used 46.5 node-ms, the share of the calorimeter EM steps alone. Removing
the showers saves 59.9 node-ms (O minus X). Assumptions of this scenario:

- the GPU makes the calorimeter EM steps and their hits and contributions; their cost per step on a GPU is not known;
- EM particles that showers send out of the calorimeters (about 0.35 M steps per event, from the two cost maps) are either
  tracked on the GPU or handed back to the host;
- handing particles over and hits back costs H node-ms, taken from the GPU budget; H was not measured;
- the host keeps 25.5 node-ms per event, on a CPU node of 128 cores;
- the whole 59.9 node-ms counts as shower work, although part of it may be an effect of the smaller memory use.

A 5 times gain on the shower part leaves a fifth of its 59.9 node-ms, 12.0 node-ms, for it. If albedo is handed back, its
steps cost the host about 5.3 node-ms (0.77 one-thread s per event, scaled by the official node-ms per one-thread second), and
that comes out of the same 12.0. The rate it needs, in official Geant4 steps per second
per A100, with hits included in the cost of a step:

| GPU work per event | H = 0 | H = 2 node-ms | H = 4 node-ms |
|---|---|---|---|
| GPU work per event | GPU budget at H = 0 | H = 0 | H = 2 node-ms | H = 4 node-ms |
|---|---|---|---|---|
| Calorimeter EM steps and the albedo, 4.19 M, all on the GPU | 12.0 node-ms | 8.8 x 10^7 | 1.05 x 10^8 | 1.32 x 10^8 |
| Calorimeter EM steps, 3.84 M, albedo handed back to the host | 6.7 node-ms | 1.44 x 10^8 | 2.05 x 10^8 | 3.59 x 10^8 |
| Times the Celeritas figure of 4.6 x 10^7, first row | | 1.9 | 2.3 | 2.9 |
| Times the Celeritas figure, second row | | 3.1 | 4.5 | 7.8 |

If albedo is handed back and its host cost is left out of the budget, the rate of the step ceiling (8.0 x 10^7 per A100)
gives a gain of only 3.5 on the shower part.

The Celeritas figure is an extrapolation to very large batches without hits and failed the physics gate ([GPU step
ceiling](gpu_step_ceiling.md)). So even at H = 0 with everything on the GPU, the work Celeritas did would have to run 1.9 times
faster with hits added and the gate passed.

What the whole node would gain depends on whether the GPU part runs at the same time as the host part. With the host on a CPU
node of 128 cores and H = 0:

| Case | Node-ms per event | Gain on 85.3 |
|---|---|---|
| GPU after the host | 25.5 + 12.0 = 37.5 | 2.3 |
| GPU at the same time as the host, perfectly overlapped | 25.5 | 3.4 |

These rows have the albedo on the GPU. If it is handed back, the host part rises by about 5.3 node-ms. On a GPU node of 64
cores the host part about doubles.

## Budget

Two CPU nodes in the regular queue for at most 1 hour, about 1.5 node-hours:

| Pass | Minutes per node |
|---|---|
| O | 23 |
| X | 11 |
| P or C | 3 to 5 |
| plugin build and checks | about 5 |

