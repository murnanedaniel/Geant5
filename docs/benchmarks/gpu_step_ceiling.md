# A throughput ceiling for calorimeter showers on the GPU

Work package 5, 2026-12-11: the first two moonshots of the review of that day. Question: could a GPU transport engine bring
Geant4 from today's figure to about 8 node-ms per event on a GPU node, with full truth and exact physics? A GPU node has 4 A100
and 64 cores. Step 1 measures a ceiling
before any physics is ported: the steps per second of the cheapest kernels we can write for the complete step of e-, e+ and
photons in the calorimeters, in two designs. Decision 0002 counts a GPU node-hour like a CPU node-hour.

State: prediction and design, written before any kernel and revised after a design review (Astra 6.3,
`results/gpu-ceiling-2026-12-11/review_design.md`). No job has run.

## What has to be reached

Calorimeter e-, e+ and photons in the official configuration, estimated from the profile of the build before the electron drop
([what is left](what_is_left.md), job 62959784) and the drop pools ([drop profile](drop_profile.md)):

| | Value | Source |
|---|---|---|
| Steps per event, all particles, before the drop | 4.88 M | what is left |
| Share of these steps: e-, e+ and photons in the ECal and HCal | 81.5% | what is left |
| Share of the event loop for them | 58% | what is left; 75% of the samples of that profile lost their call stack |
| Work of the event loop before the drop | 84.3 node-ms | drop profile, new build without the drop |
| Electron steps removed by the drop | 0.52 M per event | drop profile |
| Calorimeter EM steps per event today, estimated | 3.46 M | 0.815 x 4.88 - 0.52 |
| Calorimeter EM cost today, estimated | 44.6 node-ms | 0.58 x 84.3 - 4.3 |

The step record of this study replaces the two estimates with counts on the official build.

Kill rule of the task: if the optimistic ceiling does not reach the calorimeter EM share of 83.6 at 5 times the speed, the track
stops. With the estimates above the limit is 8.9 node-ms per event: the four GPUs together have to make all
calorimeter EM steps of an event in 8.9 ms.

| Needed | Steps per second |
|---|---|
| per node | 3.9 x 10^8 |
| per A100 | 9.7 x 10^7 |

## What we know already

Celeritas 0.7.1 ran the same showers in the two-pass study ([two passes](gpu_two_pass.md), job 62943697), without the drop and without
a slab walk on the device:

| | Value |
|---|---|
| Steps per event on the device | 9.3 M, of which 6.2 M photon steps and 5.2 M boundary crossings of photons |
| Kernel time | 164 ms of one A100 per event at 8 events per batch: 5.7 x 10^7 steps per second |
| Large batches, no hits, from the cost per track | about 21 node-ms per event: 1.1 x 10^8 steps per second per A100 |
| Cost per step on one A100 | photon step 5.5 ns, charged step 12.3 ns, boundary crossing 5.2 ns, pre-step 1.1 ns |

Most of the 9.3 M are photon crossings that the slab walk removes on the CPU. Counted in the steps that the CPU still makes,
Celeritas was near 5 x 10^7 per A100 for e- and e+ heavy work, about half of what the kill rule needs.

The GPU node has half the cores of a CPU node. The rest of Geant4 (about 39 node-ms of CPU node time today) would take about
twice as long on its 64 cores. So a GPU node reaches 8 node-ms only if the hadronic part also leaves the host (moonshot 1). Step 1
does not test that. It only asks whether the EM part can be fast enough.

## Prediction

Written before any kernel. Steps per second per A100, counted in Geant4 steps of the official build (crossings that the slab
walk removes are not counted):

| Design | Low | Central | High | Node-ms per event for the calorimeter EM part, central |
|---|---|---|---|---|
| 1. Sorted track queue, ours | 1.5 x 10^8 | 3 x 10^8 | 6 x 10^8 | 2.9 |
| 2. One warp per history, ours | 4 x 10^7 | 1.2 x 10^8 | 4 x 10^8 | 7.2 |
| 1. Sorted track queue, reviewer | 7 x 10^7 | 1.5 x 10^8 | 3 x 10^8 | 5.8 |
| 2. One warp per history, reviewer | 1.2 x 10^7 | 4.5 x 10^7 | 1.2 x 10^8 | 19.2 |

Our reasons:

- Celeritas is general (any geometry, every process, ORANGE or VecGeom navigation, many kernels per step). Our kernels know the
  slab stack, five materials and one physics list, so we expect 2 to 6 times fewer operations per step, with the same order of
  divergence.
- Design 2 keeps the state in registers and avoids sorting, but lanes idle when a history has fewer live tracks than its lanes.
  Most roots are small: the earlier bank had about 42,000 roots per event, most below 1 MeV.

The reviewer takes Celeritas as the anchor and credits specialisation with 2 to 3 times. Their central value for design 1 needs
6.7 ns per complete step, ours 3.3 ns.

## Design

### A. Record

A stepping action and a tracking action in the benchmark plugin (`G5StepRecord`) write, in double precision, for every e-, e+
and photon track in the ECal and HCal of the official build with the drop:

| Record | Content |
|---|---|
| Track start | event, track, parent, parent particle, creator process, particle, position, time, energy, direction, volume, material-cut couple; flag: entered from outside, or born inside with a parent that is not a calorimeter EM track (a root), or born inside from a calorimeter EM track |
| Step | track, step number, number of the call of the stepping action, pre and post position, time and direction, energies, deposit, step length and true path length where Geant4 gives both, safety, step status, process that limited it, material-cut couple, slab index, random numbers used, secondaries made with particle, energy, direction and whether the drop removed them |
| Walk | for each slab walk of a photon: entry state, planes crossed, materials, random numbers used, exit reason |
| Track end | track, reason, energy, number of steps |

The random numbers come from a wrapper around the engine that passes every number through unchanged and counts them. The slab
walk draws random numbers and raises the step number of the track for planes that the stepping action never sees, so steps are
counted by calls of the action, and the walk is counted on its own.

Identity: a run with the record is compared with a run without it on the same events, bit for bit in all collections
(`bench/gate/bitwise.py`), and in the final state of the random engine of each thread and the number of tracks and steps.

Events: 16 golden events in one-thread processes, at about 250 bytes per step about 15 GB on pscratch. The record replaces the
estimated step counts.

The same job measures the CPU cost per particle and region on the official build again, with the step timer of
`--profile-steps` and the step log, so that the 58% of the earlier profile does not rest on a profile that lost 75% of its
samples. The timer slows Geant4 down, so only its shares are used.

### B. Replay on one A100

One CUDA program, double precision, Philox random numbers, no Geant4 code. The two designs call the same device functions for
the physics; only the scheduling differs.

| Part | What the kernels do |
|---|---|
| Random numbers | Philox, conversion to double, Gaussian and Poisson sampling, rejection loops; the number of draws per step checked against the record |
| Tables | one table set per material-cut couple of the record; range, dE/dx, inverse range, lambda per process, 7 bins per decade; log-energy index and interpolation |
| e-, e+ | competing step limits (range factor and final range, residual interaction lengths, MSC limit with safety), true to geometrical length, Urban MSC angle and lateral displacement, Urban fluctuations, Moller/Bhabha and Seltzer-Berger-like sampling, annihilation in flight and at rest; above 100 MeV the WentzelVI and single scattering branch at its recorded frequency |
| Photons | a walk over the planes of the slab stack with a cross-section update per material, interaction selection, Klein-Nishina, Bethe-Heitler-like pairs, photoelectric emission, Rayleigh |
| Geometry | modules with their transforms, planes along the normal from the layer table of ODD v4.0.4, lateral exits, gaps, boundary tolerance; a track that leaves the modelled stack is counted and ended at a fixed cost |
| Secondaries | cuts, the drop of decision 0012, allocation with warp-aggregated reservations, the 25.5 ns limit |
| Scoring | cell from module, layer and position; two variants: atomic add, and contributions written in order with their time for a later ordered sum |
| Truth | a record per secondary with ancestry, and track ends |

Two measurements per design:

1. Step replay. Every recorded pre-step state is stepped once, with fresh random numbers: the cost of a step with the real mixture
   of particles, materials and energies, without scheduling.
2. Showers. All recorded roots of an event are transported to the end with the replay physics. This gives the result.

Workload check: replay and record are compared in charged and photon steps per root, process frequencies, planes crossed,
secondaries, the distribution of random numbers per step, deposits in sensitive layers and the number of live tracks over time.
If they disagree by more than 20% in any of them, the replay physics is recalibrated. The result is not rescaled.

Design 1, sorted track queue: persistent charged and photon queues in structure-of-arrays form, hot and cold state apart. The
queues are refilled from the roots of many events. Variants: no sort, sort by particle, coarse energy bands, and rare
interactions split from the fused step kernel. Live tracks from 64 k to 1 M.

Design 2, one warp per history: first a simulation of lane use from the recorded shower trees. Then persistent warps with the
active tracks in registers, a small stack in shared memory and an overflow in global memory. Groups of lanes from 4 to 32.

Rates are reported with and without the output, warm, repeated, and on one and on four A100.

### C. What the numbers mean

Node-ms per event for the calorimeter EM part = recorded steps per event / (4 x steps per second per A100), as if the host did
nothing else, with no transfer of hits to the host and no start-up. A fast prototype shows what is possible. A slow one does not
show that more is impossible, so a stop is called only after the occupancy, the spills and the queue traffic have been looked at.

"Exact physics" for this track means the same conditional physics laws as Geant4, with independent random streams, so that
the output is statistically equal to Geant4. It is shown by the physics gate of decisions 0003 and 0005 (0.1% on the 66 quantities, with
the power stated) and by checks of step-level distributions against recorded Geant4 steps. Output bit-identical to Geant4 on
the CPU is not required for the GPU route. Source: the PI's words for this track, "indistinguishable from full simulation",
interpreted this way by the project lead on 2026-12-11.

## Go or stop

| Rate per A100, shower measurement | Node-ms, EM part | Outcome |
|---|---|---|
| below 9.7 x 10^7 | above 8.9 | stop, after the checks of section C |
| 9.7 x 10^7 to 2 x 10^8 | 4.3 to 8.9 | one bounded experiment with an exact electron step; the full engine stays unlikely, because 8 node-ms for all of Geant4 leaves almost nothing for the rest |
| above 2 x 10^8 | below 4.3 | exact charged transport, and a separate test of hadronic transport on the GPU |

If the EM share of the CPU time is 5 points higher or lower, the first limit moves by about 9% down or up.

## Budget

Up to 10 node-hours. The record and the retimed cost map are Geant4 on CPU cores only, so they run on one CPU node in the
regular queue (about 1 hour), following the rule that CPU-only work does not go on GPU nodes (2026-12-09). The replay runs on
one GPU node in the GPU regular queue (about 1 hour). About 2 node-hours with a margin for one rerun of each.
