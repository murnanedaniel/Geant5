# A throughput ceiling for calorimeter showers on the GPU

Work package 5, 2026-12-11: the first two moonshots of the review of that day. Question: could a GPU transport engine bring
Geant4 from today's figure to about 8 node-ms per event on a GPU node, with full truth and exact physics? A GPU node has 4 A100
and 64 cores. Step 1 was planned as a ceiling before any physics is ported: the steps per second of the cheapest kernels we
can write for the complete step of e-, e+ and photons in the calorimeters, in two designs. What it gives is an exploratory
throughput measurement of two approximate implementations: neither a physical ceiling nor a bound on other implementations. Decision 0002 counts a GPU node-hour like a CPU node-hour.

State: measured; the kill decision is open. The prediction and the design were written before any kernel and revised after a
design review (Astra 6.3, `results/gpu-ceiling-2026-12-11/review_design.md`); the results were reviewed too (`review_result.md`)
and the replay was fixed and rerun. Step record: job 63045412 on CPU regular. It replaces 63037400, which left out the absorber
plates. Replay: job 63063778 on GPU regular, four A100-SXM4-80GB. It replaces 63059751 and 63060859. About 0.6 node-hours used.

Result in one table. Each rate counts its own steps, so the steps per event are given beside it. All replay rates are of one
A100; "ideal for four" divides the time of one A100 by four, since no run used four A100 on one batch:

| | Steps per second per A100 | Steps per event that the rate counts | Node-ms per event, EM part |
|---|---|---|---|
| Kill line (5 times today's 46.5 node-ms) | 1.03 x 10^8 | Geant4, 3.84 M | 9.3 |
| Celeritas 0.7.1, its physics list, earlier transport configuration, no hits, very-large-batch extrapolation ([two passes](gpu_two_pass.md)); gate failed | about 1.1 x 10^8 | its own, 9.3 M, about half of them photon crossings | about 21 (28.4 measured at 32 events) |
| Design 1, particle queue, approximate physics, 32 events per batch | 2.40 x 10^8 | replay, 2.24 M | 2.3 ideal for four; 4.0 at 3.84 M |
| Design 1, the same, 8 events per batch | 1.71 x 10^8 (1.61 to 1.73 over four sets of 8) | replay, 1.98 M | 2.9 ideal for four; 5.6 at 3.84 M |
| Design 2, one warp per history, 8 events | 1.9 x 10^7 | replay, 1.98 M | 26 ideal for four; 50 at 3.84 M |
| One partial step per accepted recorded state, no scheduling | 5.3 x 10^8 | record | 1.8 at 3.84 M |

Counted in Geant4 steps, the Celeritas figure is 4.6 x 10^7 per A100: the Geant4 steps of an event over four A100 for its
21 ms. "At 3.84 M" applies a replay rate to the recorded Geant4 steps. That is the extrapolation the design allowed only after
a workload check passes, and the check failed: the replay makes 36% fewer steps per event than the record, draws 60% fewer
random numbers per event, and deposits 40% less energy in the sensitive layers (section "Workload check"). So the kill
decision is open. The replay shows that the queue schedules this shower population fast, and that design 2 as tested is 9
times slower.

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
| Their share of the event-cycle CPU time (1,725.6 of 3,102.0 s) | 55.6% |
| Their share of the event CPU time (1,725.6 of 3,037.2 s) | 56.8% |
| Calorimeter EM cost today, attribution estimate | 46.5 node-ms (0.556 x 83.6) |
| Calorimeter EM steps per event in the record (32 events) | 3.52 M (1.34 M to 7.37 M) |

The record and the profiler count calls of the stepping action. The two numbers of steps come from samples of different size that
start at the same input event, with different worker partitions and seeds; they overlap in input events. The cost
map ran 64 profiled and 64 plain workers side by side, so its node-ms per event is not a production figure; 83.6 node-ms comes
from the production-length jobs. The 46.5 node-ms applies the cycle share to the whole node time. Applied instead to the event-loop
work alone (79.85 node-ms, [drop profile](drop_profile.md)), it gives 44.4 node-ms and a limit of 8.9 node-ms. That limit needs
1.08 x 10^8 steps per second per A100. The kill line below stays at 1.03 x 10^8; the higher value is its sensitivity.

Kill rule of the task: if the optimistic ceiling does not reach the calorimeter EM share of 83.6 at 5 times the speed, the track
stops. With the estimates above the limit was 8.9 node-ms per event. With the measured values it is 9.3 node-ms: the four GPUs
together have to make all calorimeter EM steps of an event in 9.3 ms.

| Needed | Steps per second, estimate | Steps per second, measured |
|---|---|---|
| per node | 3.9 x 10^8 | 4.1 x 10^8 |
| per A100 | 9.7 x 10^7 | 1.03 x 10^8 |

## What we know already

Celeritas 0.7.1 ran the same showers in the two-pass study ([two passes](gpu_two_pass.md), job 62943697), in an earlier
transport configuration: without the drop, without a slab walk on the device, and with another bank:

| | Value |
|---|---|
| Steps per event on the device | 9.3 M, of which 6.2 M photon steps and 5.2 M boundary crossings of photons |
| Kernel time | 164 ms of one A100 per event at 8 events per batch: 5.7 x 10^7 steps per second |
| 32 events per batch, step iterations, no hits | 28.4 node-ms per event: 8.2 x 10^7 steps per second per A100 |
| Very large batches, no hits, extrapolated from the cost per track | about 21 node-ms per event: 1.1 x 10^8 steps per second per A100 |
| Physics gate, GPU against Geant4 on the same second-pass records | 24 fail, 26 unresolved, 16 pass |
| Physics gate, the whole two-pass route against plain Geant4 | 16 fail, 49 unresolved, 1 pass |
| Cost per step on one A100 | photon step 5.5 ns, charged step 12.3 ns, boundary crossing 5.2 ns, pre-step 1.1 ns |

The walk estimate of that study covers 4.49 M of the 5.23 M photon crossings, about half of the 9.3 M device steps. Counted in
the Geant4 steps of the official build, the extrapolated Celeritas figure is 4.6 x 10^7 per A100: the Geant4 steps of an event
over four A100 for its 21 ms. That is less than half of what the kill rule needs, and it is not a measurement of exact physics: the gate above
failed.

The GPU node has half the cores of a CPU node. The rest of Geant4 (about 37 node-ms of CPU node time today) would take about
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

## Design (the plan, written before the kernels)

This section is the plan as written and reviewed before any kernel. What was built differs from it; see "What differs from the
design" under Results.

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
| Tracks born from calorimeter EM tracks; secondaries made | 716,000; 1.16 M (most of the rest dropped when made, decision 0012; the difference is 1,649 more than the logged drop count) |
| Secondaries per step | 0.33 |
| Planes walked per photon step | mean 4.0, largest 383 |
| Random numbers per step: e-, e+, photons | 15.4, 18.1, 6.8 |
| Steps by process | msc 37%, Transportation 18%, eIoni 13%, compt 13%, phot 9%, eBrem 8% |

The first record (63037400) listed only the four ECal and HCal regions. `--em-settings` moves the plates into regions of their
own, so it had no absorber step. The same gap was in `--em-stop calo`; PR 128 fixes it, and no earlier run used both options.

### Replay

Job 63063778, the third replay. The review of the results found faults in the first replay (63059751): both photons of an
annihilation had the same random stream; the energy-loss fluctuation cancelled itself; a slab crossing used the direction after
scattering; pairs were made just below 2 m_e; and a rate divided the counters of one repetition by the time of another. The
second review, of the second replay (63060859), found two more: a set of events got other random streams than the same events
inside a larger batch, and a track scattered back on the outer ECal plane could move backwards in time at the handoff to the
HCal. The third replay has all of these changed, and also the positron ionisation threshold and a guard against a negative
energy loss. The fluctuation is still an approximate model that has not been checked against Geant4. Rates of comparable runs
moved by up to 29% between replays, most of them by less than 10%. The random numbers per step fell from 9.5 to 8.2. That fits
the fluctuation drawing fewer numbers, but the changes were made together.

All 32 runs ended with status 0. In every run, the step, process, secondary and draw counters were the same in all repetitions
(the energy counters were not compared), and no repetition lost or capped a track. 68 of 1.31 M roots were left out, because
they had no energy or were outside the modelled stacks. Steps per second per A100, warm, median of the rates of
three repetitions (five for the single steps):

| Run | Events per batch | Steps per second | GPU ms per event of the replayed showers |
|---|---|---|---|
| One partial step per accepted recorded state | 8; 16 | 5.32 x 10^8; 5.29 x 10^8 | |
| Particle queue, 4 steps per launch, events 1 to 8 one at a time | 1 | 2.2 x 10^7 to 6.1 x 10^7, median 5.0 x 10^7 | 35 to 50 |
| the same, eight sets of 4 | 4 | 1.09 x 10^8 to 1.49 x 10^8, median 1.21 x 10^8 | 15 to 23 |
| the same, four sets of 8 | 8 | 1.61 x 10^8 to 1.73 x 10^8 | 11.5 to 16.3 |
| the same, two sets of 16 | 16 | 2.09 x 10^8; 2.09 x 10^8 | 9.2; 12.3 |
| the same, all 32 | 32 | 2.40 x 10^8 | 9.3 |
| Particle queue, 1 and 16 steps per launch | 8 | 1.36 x 10^8; 1.46 x 10^8 | |
| Particle queue, sorted by material and energy every 10 iterations | 8 | 1.70 x 10^8 | |
| Particle queue, 16 steps per launch | 32 | 1.72 x 10^8 | |
| One warp per history | 8 | 1.9 x 10^7 | 104 |
| One warp per history, an idle lane takes a new root | 8 | 3.0 x 10^6 | 666 |

Each partition size from 4 events up covers the same 32 events, and its summed steps, random numbers and secondaries equal
those of the 32-event batch exactly; the eight single events sum to the 8-event batch in the same way. Equal sums do not prove
that each shower is the same, but every track now takes its random stream from its record file and track. The rate rises with the batch in every set, and the
ranges of neighbouring sizes do not overlap from 4 events up. Single events differ by up to 2.7 times (0.8 M to 3.0 M replay
steps). A likely reason for the low rate of one event is that its queue runs short of tracks, since most roots make a few
steps; the live-track counts that would show it were not recorded.

What the runs are:

- The queue keeps a double-buffered array of track structures per particle type. The host launches each queue iteration, in
  which a track makes up to K steps (K = 4 unless stated). It is not sorted (`sort_every=0`). The sorted variant sorts every 10
  iterations, including the first, when a queue holds more than 1,024 tracks; it changes the rate by less than 1%.
- The single-step runs start each accepted recorded pre-step state with zero interaction lengths and no MSC history, and drop
  the final state and the secondaries. States with zero energy or outside the stacks are left out,
  under 1% of the states. That is 204,838 states in the 8-event run and 401,948 in the other.
- Design 2 keeps its stack of 1,024 tracks per warp in global memory. When idle lanes take new roots, the largest showers spill
  (2,060 spills at 8 events); the spills are kept in a global list and run in a second launch. Why this is 6.4 times slower than
  design 2 without refill was not measured. Groups smaller than a warp and stacks in shared memory were not tried.
- The 32-event run ends 349,870 tracks that leave the modelled stacks and skips the 374,396 re-entries of the record (kind 4).
  The energy of tracks that leave, pass the time limit or are capped is summed in one counter: 11.8% of the root energy. The
  counters can't split it by cause.
- At 8 events the queue and warp designs give the same 218 late tracks. Their charged steps differ by 9 and their photon steps
  by 2, in 15.8 M; the cause is not known.

### Workload check

| | Record | Replay, 32 events | Difference |
|---|---|---|---|
| Steps per event | 3.52 M | 2.24 M | -36% |
| Charged steps per event | 2.42 M | 1.49 M | -38% |
| Photon steps per event | 1.10 M | 0.75 M | -32% |
| Charged to photon steps | 2.19 | 1.99 | -9% |
| Steps per root | 86 | 55 | -36% |
| Secondaries per step | 0.33 | 0.38 | +16% |
| Secondaries per event | 1.16 M | 0.86 M | -26% |
| Random numbers per step | 13.1 | 8.2 | -38% |
| Random numbers per event | 46.1 M | 18.3 M | -60% |
| Planes walked per photon step | 4.0 | 3.0 | -25% |
| Deposit in silicon and scintillator per event | 16.1 GeV | 9.7 GeV | -40% |

The design asked for a recalibration where replay and record differ by more than 20%. Nine of the eleven rows differ by more,
and the replay was not recalibrated, so no rate in this study can be applied to the Geant4 steps as a measurement. The replay
step is cheaper than a Geant4 step in at least two ways: fewer random numbers, and a plane distance where Geant4 asks a
navigator. Process shares differ too. Rayleigh is 1.24% of the recorded steps and 0.21% of the replayed ones. Conversion is 0.92% and
1.65%. Conversion products at or below 1 keV are deposited where they are made, and a positron made there annihilates at once,
so these are not counted as secondaries or stopped tracks. The pair sampler gives the lower energy to the electron.

### What differs from the design

- The tables are approximate (Bethe-Bloch-like loss, Klein-Nishina, simple brems and photoelectric forms, 0.7 mm cuts) for the
  eight calorimeter materials. The material-cut couples of the record were not used. There is no WentzelVI branch, and Compton
  electrons are made above 100 eV without the production cut.
- The geometry is four slab stacks (16-sided barrels as planes along each stave normal, endcaps as discs), with no gaps, no
  module transforms and no support.
- The record has no separate walk record, no flag for secondaries removed by the drop, and no true path length. Random numbers
  per step are differences of the engine count between calls of the stepping action. The identity check compares output and
  engine counts; the final engine state is not compared.
- Scoring is the atomic-add variant only, into a 24-bit cell hash shared by the events of a batch. The truth record holds the
  secondaries but no track ends. The ordered variant, the lane-use simulation and the live-track counts were not run.
- The four A100 ran different runs side by side; no run used all four on one batch.

## What a real-physics run has to show

The replay rate counts only if the physics that makes the output statistically equal to Geant4 keeps the step near the same
cost. Two separate steps. The first needs the recorded charged pre-step states of the whole shower: the roots and all
their descendants.

### A. Exact charged step, bounded

1. The reference state of each recorded step: material-cut couple, placement, safety, previous step, residual interaction
   lengths, MSC state, boundary status, true and geometrical path. The present record has no true path, no MSC state and no
   walk record; these are added first. Stopping and at-rest positrons included.
2. The charged models of the official list: Urban MSC and fluctuations, Moller and Bhabha, Seltzer-Berger and the high-energy
   brems branch, the WentzelVI and single-scattering branch above 100 MeV, annihilation, the production cuts, the set-up of
   secondaries, the drop of decision 0012, the time limit, and relocation after a step.
3. Step-level distributions against the record per particle, material, energy band and distance to a boundary: process, path
   length, energy loss, deflection and lateral displacement, secondaries and their spectra, stopping. Tolerances, minimum
   counts and the treatment of unresolved bins are written down before the run.
4. Random numbers per step: mean and the 99th and 99.9th percentiles against the record (mean 15.4 for e-, 18.1 for e+),
   with independent streams. Equal draw counts alone do not show equal physics.
5. Cost: time of the exact charged step and its increase over the approximate step on the same inputs.

An early limit for this run: the cost map has 2.60 M charged steps per event. Take photons and everything else as free.
Then the kill line allows 14.3 ns of one A100 per charged step: four A100 for 9.3 ms over 2.60 M steps. The third band allows 7.4 ns.
Step A can show that one component is too expensive. It cannot place the full showers in a band.

### B. Complete showers

| Requirement | What has to be shown |
|---|---|
| Workload | every quantity of the workload check within 20%: charged and photon steps apart, process shares, planes walked, secondaries, the tails of random numbers per step, sensitive deposits, live tracks over time |
| Geometry | a navigator on the ODD geometry (modules, staves, gaps, supports), not a plane table; the field where the official build has one; exits, re-entries and fallbacks handled and counted; energy accounted including rest masses, with no unexplained loss and no capped track |
| Output | cell ids per event, contributions with their time in the readout window and summed in a fixed order, ancestry, track ends and the owner of each truth record |
| Physics | the physics gate of decisions 0003 and 0005 on paired full events, with the power and the unresolved quantities stated; calibration and validation on separate events |
| Rate | warm, repeated over fixed event sets, with and without the output, on all four A100 of a node with the scaling measured, with peak memory, latency, queue drain, GPU use and spills, at a batch size and memory and latency limits fixed before the timing |

The bands of the next section apply only to such a run. The 20% tolerance screens the workload; the physics gate is much
tighter.

## Go or stop

The original plan, written before the kernels:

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

Also: 8 node-ms for the whole event needs at least 1.2 x 10^8 steps per second per A100 for the EM part alone, with everything
else free. At 2 x 10^8 the EM part takes 4.8 node-ms. That leaves 3.2 node-ms for the rest.

The revised sequence, after the workload check failed. The bands above now apply only to a validated complete-shower run (step
B), and step A is needed to reach one:

1. Run the bounded exact charged step (step A) on the recorded charged pre-step states.
2. If the charged step alone needs more than 14.3 ns of one A100, after the diagnostics of section C, revise or stop.
3. Place a rate in a band only after a complete-shower run passes the workload check and the gate (step B).
4. Decide on the remaining transport and a full engine from that run.

Outcome: open. The approximate replay reaches 2.40 x 10^8 replay steps per second per A100 at 32 events. At 8 events it reaches 1.71 x 10^8.
It fails the workload check and was not recalibrated, so it places nothing in a band. It is reason enough for one bounded
experiment: the exact charged step on the recorded charged pre-step states (step A above). The full engine and the separate hadronic test wait
until a shower run passes the workload check (step B). Design 2 is dropped as tested: 9 times slower than the queue at 8 events.

## Budget

Up to 10 node-hours. The record and the retimed cost map are Geant4 on CPU cores only, so they run on one CPU node in the
regular queue (about 1 hour), following the rule that CPU-only work does not go on GPU nodes (2026-12-09). The replay runs on
one GPU node in the GPU regular queue (about 1 hour). About 2 node-hours with a margin for one rerun of each. Used: about 0.5 node-hours for the
two records and about 0.1 for the three replays.
