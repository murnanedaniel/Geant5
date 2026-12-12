# The rest of Geant4: the pass without calorimeter EM

Work package 5, 2026-12-12. Question: how much CPU time does the Geant4 pass take when calorimeter e-, e+ and photons are not
tracked, and where does it go? A GPU transport plan for calorimeter EM ([GPU step ceiling](gpu_step_ceiling.md)) leaves this
time on the host, so it sets the floor of any such plan. Approved by the project lead with 1.5 node-hours from the moonshot
budget.

State: prediction written before submitting. Job: not yet submitted.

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

## Budget

Two CPU nodes in the regular queue for at most 1 hour, about 1.5 node-hours:

| Pass | Minutes per node |
|---|---|
| O | 23 |
| X | 11 |
| P or C | 3 to 5 |
| plugin build and checks | about 5 |

