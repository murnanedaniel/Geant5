# A throughput ceiling for calorimeter showers on the GPU

Work package 5, 2026-12-11: the first two moonshots of the review of that day. Question: could a GPU transport engine bring
Geant4 from today's figure to about 8 node-ms per event on a GPU node, with full truth and exact physics? A GPU node has 4 A100
and 64 cores. Step 1 measures a ceiling
before any physics is ported: the steps per second of the cheapest kernels we can write for the complete step of e-, e+ and
photons in the calorimeters, in two designs. Decision 0002 counts a GPU node-hour like a CPU node-hour.

State: measured. The prediction and the design were written before any kernel and revised after a design review (Astra 6.3,
`results/gpu-ceiling-2026-12-11/review_design.md`). Jobs: step record 63045412 (CPU regular; the first record, 63037400, left
out the absorber plates and is replaced), replay 63059751 (GPU regular, four A100-SXM4-80GB). About 0.5 node-hours used.

Result in one table, steps per second per A100 and the node-ms per event they imply for the calorimeter EM part (3.84 M steps per
event, four A100, nothing else on the host):

| | Steps per second per A100 | Node-ms per event, EM part |
|---|---|---|
| Kill line (5 times today's 46.5 node-ms) | 1.03 x 10^8 | 9.3 |
| Celeritas 0.7.1, full physics, large batches ([two passes](gpu_two_pass.md)) | about 1.1 x 10^8 | about 8.7 |
| Design 1, sorted queue, approximate physics, 32 events per batch | 2.42 x 10^8 | 4.0 |
| Design 1, sorted queue, approximate physics, 8 events per batch | 1.66 x 10^8 | 5.8 |
| Design 2, one warp per history, 8 events | 1.9 x 10^7 | 51 |
| One complete step on each recorded pre-step state, no scheduling | 5.3 x 10^8 | 1.8 |

The kill rule does not stop the track: the optimistic ceiling of design 1 is 2.3 times the kill line at 32 events. The ceiling
rests on approximate physics that draws fewer random numbers, has no navigator, and makes 63% of the recorded steps per shower
(section "Workload check"). Design 2 is far below the line.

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

The step record of this study replaces the two estimates with counts on the official build (job 63045412, 32 golden events for
the record and 256 for the cost map, `results/gpu-ceiling-2026-12-11/record_63045412`):

| | Measured |
|---|---|
| Steps per event, all particles, step profiler (256 events) | 4.80 M |
| Calorimeter e-, e+ and photon steps per event, step profiler | 3.84 M |
| Their share of the stepping time | 61.6% |
| Their share of the event CPU time | 55.6% |
| Node-ms per event of the run with the profiler | 87.0 (83.6 without it) |
| Calorimeter EM cost today | 46.5 node-ms (0.556 x 83.6) |
| Calorimeter EM steps per event in the record (32 events) | 3.52 M (1.34 M to 7.37 M) |

The record and the profiler count calls of the stepping action. The two numbers of steps come from different events.

Kill rule of the task: if the optimistic ceiling does not reach the calorimeter EM share of 83.6 at 5 times the speed, the track
stops. With the estimates above the limit was 8.9 node-ms per event. With the measured values it is 9.3 node-ms: the four GPUs
together have to make all calorimeter EM steps of an event in 9.3 ms.

| Needed | Steps per second, estimate | Steps per second, measured |
|---|---|---|
| per node | 3.9 x 10^8 | 4.1 x 10^8 |
| per A100 | 9.7 x 10^7 | 1.03 x 10^8 |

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
the output is statistically equal to Geant4. It is shown by the physics gate of decisions 0003 and 0005 (a limit on each of the gate quantities, with the power stated) and by checks of step-level distributions against recorded Geant4 steps. Output bit-identical to Geant4 on
the CPU is not required for the GPU route. Source: the PI's words for this track, "indistinguishable from full simulation",
interpreted this way by the project lead on 2026-12-11.

## Results

### Record

The record and the run without it give bit-identical output on all 32 events (`bench/gate/bitwise.py`). The engine, slab-walk
and step-loop counts of every worker are identical too. Per event, mean of 32:

| | Value |
|---|---|
| Steps: ECal e-, e+, photons | 1.62 M, 0.48 M, 0.52 M |
| Steps: HCal e-, e+, photons | 0.26 M, 0.06 M, 0.59 M |
| Roots: born inside from a non-EM parent, entered from outside | 38,700 and 2,300 |
| Steps per root | mean 86, median 6, largest 1.16 M |
| Tracks born from calorimeter EM tracks; secondaries made | 716,000; 1.16 M (the rest dropped when made, decision 0012) |
| Secondaries per step | 0.33 |
| Planes walked per photon step | mean 4.0, largest 383 |
| Random numbers per step: e-, e+, photons | 15.4, 18.1, 6.8 |
| Steps by process | msc 37%, Transportation 18%, eIoni 13%, compt 13%, phot 9%, eBrem 8% |

The first record (63037400) listed only the four ECal and HCal regions. `--em-settings` moves the plates into regions of their
own, so it had no absorber step. The same gap was in `--em-stop calo`; PR 128 fixes it, and no earlier run used both options.

### Replay

All 13 runs ended with status 0. No track was lost or capped, and 68 of 1.31 M roots were outside the modelled slab stacks.
Steps per second per A100, warm, median of three repetitions (five for the single steps):

| Run | Events per batch | Steps per second | GPU ms per event |
|---|---|---|---|
| One step per recorded state | 8; 16 | 5.34 x 10^8; 5.31 x 10^8 | |
| Sorted queue, 4 steps per launch | 1 | 5.3 x 10^7 | 57.9 |
| | 4 | 1.15 x 10^8 | 18.4 |
| | 8 | 1.66 x 10^8 | 11.9 |
| | 32 | 2.42 x 10^8 | 9.2 |
| Sorted queue, 1 and 16 steps per launch | 8 | 1.35 x 10^8; 1.36 x 10^8 | |
| Sorted queue, sorted by material and energy every 10 launches | 8 | 1.67 x 10^8 | |
| Sorted queue, 16 steps per launch | 32 | 1.67 x 10^8 | |
| One warp per history | 8 | 1.9 x 10^7 | |
| One warp per history, an idle lane takes a new root | 8; 32 | 2.8 x 10^6; 5.1 x 10^6 | |

GPU ms per event is of the replayed showers (2.2 M steps per event), not of the recorded ones. Throughput rises with the batch
because the queue of one event runs out of tracks: most roots make a few steps, and a few make most of them. Sorting does not help.
In design 2 most lanes idle, because the median root has 6 steps. Where idle lanes take new roots, the largest showers
overflow the stacks of their warps (17,388 spills at 32 events), and the spills go through global memory one at a time.

### Workload check

| | Record | Replay (32 events) |
|---|---|---|
| Steps per event | 3.52 M | 2.23 M |
| Charged to photon steps | 2.2 | 2.0 |
| Secondaries per step | 0.33 | 0.38 |
| Random numbers per step, all | 13.1 | 9.5 |
| Deposit in silicon and scintillator per event | 16.1 GeV | 9.8 GeV |

The design asked for a recalibration where replay and record differ by more than 20%. The steps per event (37% fewer), the random
numbers per step (27% fewer) and the sensitive deposit (39% less) all differ by more than that, and the replay was not
recalibrated. So the rate is quoted per step and applied to the recorded 3.84 M steps. A replay step is cheaper than a Geant4 step
in at least two ways: fewer random numbers, and a plane distance where Geant4 asks a navigator.

### What differs from the design

- The tables are approximate (Bethe-Bloch-like loss, Klein-Nishina, simple brems and photoelectric forms, 0.7 mm cuts) for the
  eight calorimeter materials. The material-cut couples of the record were not used. There is no WentzelVI branch.
- The geometry is four slab stacks (16-sided barrels as planes along each stave normal, endcaps as discs), with no gaps, no
  module transforms and no support.
- Scoring is the atomic-add variant only. The ordered variant, the lane-use simulation, lane groups smaller than a warp, and the
  live-track counts were not run.
- The four A100 ran different runs side by side; no run used all four on one batch.

## What a real-physics run has to show

The ceiling counts only if the physics that makes it statistically equal to Geant4 keeps the step near the same cost. A run
with real physics has to show, on the same recorded roots:

1. The random numbers per step of Geant4: 15.4 for e-, 18.1 for e+ and 6.8 for photons, from the same sampling algorithms
   (Urban MSC and fluctuations, Seltzer-Berger, the photon models of the official list).
2. A navigator: steps limited by distances and safeties computed from the ODD geometry (modules, staves, gaps, supports), not
   from a plane table. Celeritas spends about 5 ns per boundary crossing on this.
3. Showers with the recorded 3.5 M steps per event, and the recorded process shares, steps per root and deposits within 20%.
4. Step-level distributions equal to the recorded Geant4 steps (step length, energy loss, deflection, secondaries) per
   particle, material and energy band, and then the physics gate of decisions 0003 and 0005.
5. A rate above 1.03 x 10^8 steps per second per A100 at a batch size whose memory and latency fit the production jobs.

Celeritas meets items 1 to 4 by construction and runs just above the kill line. Our ceiling is 2.2 times the Celeritas rate.
That factor is the room left for specialisation, and items 1 and 2 will take part of it.

## Go or stop

| Rate per A100, shower measurement | Node-ms, EM part | Outcome |
|---|---|---|
| below 9.7 x 10^7 | above 8.9 | stop, after the checks of section C |
| 9.7 x 10^7 to 2 x 10^8 | 4.3 to 8.9 | one bounded experiment with an exact electron step; the full engine stays unlikely, because 8 node-ms for all of Geant4 leaves almost nothing for the rest |
| above 2 x 10^8 | below 4.3 | exact charged transport, and a separate test of hadronic transport on the GPU |

With the measured values the bands become:

| Rate per A100 | Node-ms, EM part | Band |
|---|---|---|
| below 1.03 x 10^8 | above 9.3 | first |
| 1.03 x 10^8 to 2 x 10^8 | 4.8 to 9.3 | second |
| above 2 x 10^8 | below 4.8 | third |

If the EM share of the CPU time is 5 points higher or lower, the first limit moves by about 9% down or up.

Outcome: design 1 is in the third band at 32 events per batch and in the second at 8 events. Celeritas with full physics is
in the second. Both bands start with the same work, an exact e- and e+ step on the recorded roots. Our
reading is that this run decides between them, because the margin of the ceiling over the kill line is about the cost that the
items of the previous section add. Design 2 is dropped.

## Budget

Up to 10 node-hours. The record and the retimed cost map are Geant4 on CPU cores only, so they run on one CPU node in the
regular queue (about 1 hour), following the rule that CPU-only work does not go on GPU nodes (2026-12-09). The replay runs on
one GPU node in the GPU regular queue (about 1 hour). About 2 node-hours with a margin for one rerun of each.
