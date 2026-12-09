# Telemetry of the golden unit

Groundwork for deliverable D1.1. Measured on 2026-12-08 in the pinned image on Perlmutter CPU nodes (AMD EPYC
7763, Zen 3). The baseline cost map ([baseline](baseline.md)) charges time to steps and splits it by subdetector,
particle and process, and its `perf` profile is flat. This page adds what was missing: the call tree, the time
inside a step by phase, hardware counters, the scaling of the cost, and allocations. Every number here is in
[`results/telemetry-2026-12-08/telemetry.json`](https://github.com/murnanedaniel/Geant5/tree/main/results/telemetry-2026-12-08)
(schema `geant5-telemetry/1`, described in [`bench/telemetry/schema.json`](https://github.com/murnanedaniel/Geant5/blob/main/bench/telemetry/schema.json)),
which is meant as the input of a visualisation.

No throughput here is measured by the ledger convention, so this page adds no ledger rows.

## The numbers

| Quantity | Value | Where from |
|---|---|---|
| Event loop under `G4SteppingManager::Stepping` | 85.6% of all samples (87.0% of anchored ones) | call graph, 676,238 samples |
| Step phases: step length (GPIL), PostStepDoIt, AlongStepDoIt | 38.0%, 29.6%, 10.5% | call graph |
| Navigation (ComputeStep, locate, safety), as components of the phases | 18.2% (21.2% by leaf function) | call graph |
| Field propagation (`G4PropagatorInField::ComputeStep`) | 12.1%, of which field evaluation 4.6% | call graph |
| Hadronic cross sections at every step (`UpdateCrossSectionAndMFP`) | 6.2% of anchored samples | call graph |
| DD4hep full-truth particle handler (per step, per track, end of event) | 8.1% | call graph |
| Instructions per cycle, one thread | 1.70 at 3.49 GHz | `perf stat`, 16 events |
| Instructions per cycle, 16 x 8 on a full node | 1.65 at 2.95 GHz | `perf stat`, 256 events |
| Fills from DRAM per 1,000 instructions | 0.08 | `perf stat` |
| CPU per event against steps, tracks, deposited energy | exponents 1.00, 0.87, 0.88 | 128 ttbar events |
| CPU per event against energy, single e-, gamma, neutron, pi- | exponents 0.96, 0.97, 0.96, 0.85 | 1 to 100 GeV |
| Allocations per event | 13.9 million, 55 bytes on average | allocation counter |
| Allocations from the sensitive detectors and the truth handler; from EDM4hep output | 88.1%; 10.0% | allocation counter |
| Peak RSS per worker, after 64 and after 1,024 events | 4.14 to 4.60 GiB, 5.60 to 5.97 GiB | long run, job 62876519 |
| Frame-pointer build (Geant4 and DD4hep) against the image | bit-identical, 0.9% slower | 16 events, one thread |
| Largest cell of subdetector x particle x process: photons crossing boundaries in the ECal endcap | 8.3% of stepping time, 19.6% of steps | step profile, 1,024 events |
| Cells needed for 90% of stepping time | 60 of 936 | step profile, 1,024 events |
| EDM4hep output inside ddsim | 0.9% of event-loop samples, at most 1.3% | call graph |
| Compton final-state sampling; Fermi break-up; Bertini cascade | 0.31%; under 0.01%; 7.15% of anchored samples | call graph |

The rest of the page says how each number was made and what it does not show.

## How it was measured

Job 62882401 ran three roles on three nodes, each on the first 16 golden events with seed 1001, one thread unless
stated (`bench/jobs/telemetry_job.sh`). The single-particle points come from job 62882069. The runs of a role started
together, one per CCX (core complex with its own L3), so that they do not share an L3.

- `callgraph`: Geant4 11.3.2 and DD4hep `a3fdbc43` rebuilt from source with the image's configuration plus
  `-fno-omit-frame-pointer -mno-omit-leaf-frame-pointer` (`stack/build_geant4.sh`, `stack/build_dd4hep.sh`). Runs:
  the image build twice, Geant4 with frame pointers under the image's DD4hep, both rebuilt, both rebuilt under
  `perf record -e cycles:u --call-graph fp -F 1999`, the same with the step context log, and the same with four
  threads.
- `counters`: the image build under `perf stat` with five counter sets (five counters each, so nothing is
  multiplexed), under `perf record` with two sampled sets for the split by category, and under the allocation
  counter with one and four threads.
- `scaling`: the production layout, 16 processes x 8 threads with 16 events each, on a full node under `perf stat`,
  in two passes.

`bench/telemetry/calltree.py` reads `perf script`, cuts the samples to the event loop with the time stamps of the
benchmark plugin, and roots every stack at the Geant4 event loop (`G4RunManager::DoEventLoop`). A stack that does not reach it is
"unanchored": 1.6% of the samples. Those are leaf functions in libraries without frame pointers (ROOT output, CLHEP,
libc) whose caller chain is lost. A leaf function in such a library also hides its direct caller, even on an anchored
stack; the samples land one level up.

Two bases are used. Phase and component shares are of all 676,238 event-loop samples, with the unanchored ones as
their own row. Function shares (inclusive and exclusive, the flame graph, `call_tree.functions_*`) are of the 665,645
anchored samples. A function share is therefore 1.6% larger, relative, than the same time as a share of all samples.

### Bit identity and the cost of the instruments

All builds and instrumented runs that were checked give the same 16 events as the reference fingerprint of the image
build (`results/baseline-2026-12-08/62875347/fingerprint_stock_T1_first16.json`), event by event and collection by
collection.

| Run | Bit-identical to the image build | Event CPU over its reference |
|---|---|---|
| Image build, repeat | yes | 0.999 (one repeat on the call-graph node) |
| Geant4 with frame pointers, image DD4hep | yes | 1.004 |
| Geant4 and DD4hep with frame pointers | yes | 1.009 |
| ... under `perf record --call-graph fp`, 2 kHz | not checked | 1.029 over the frame-pointer build |
| ... plus the step context log | yes | 1.036 over the previous line |
| Image build under the allocation counter | yes | 1.009 |
| Image build under `perf stat` | not checked | 1.011 |
| Image build under `perf record`, four sampled counters | not checked | 1.031 |

The ratios pair the 16 events one by one. On the call-graph node a repeat of the image build differs by 0.1%, and the
frame-pointer cost is 0.9% with a standard error of 0.14% over the events. One repeat does not establish a noise
floor between runs, so the frame-pointer cost is resolved against that one repeat only. On the counters node a
repeat of the image build differed by 2.9%, as much as the largest overhead measured there (3.1%). The last three
overheads are therefore not resolved. The counter passes were not fingerprinted. The phase split below comes from the run without the step context log; the split by particle
and subdetector needs the log and carries its 3.6%.

## 1. Inside a step

![Phases of the event loop](img/telemetry_phases.png)

The phase of a sample is decided by the deepest marker frame on its stack (rules in `bench/telemetry/calltree.py`):
`DefinePhysicalStepLength` is GPIL, `InvokeAlongStepDoItProcs` is AlongStepDoIt, `InvokePostStepDoItProcs` and
`InvokePSDIP` are PostStepDoIt, `ProcessHits` of a sensitive detector is the sensitive detector, user actions are
user actions. `G4VSensitiveDetector::Hit` is inline, so the sensitive detector shows up through `ProcessHits`.

| Phase | Share of event-loop samples |
|---|---|
| step: GPIL (step length) | 38.0% |
| step: PostStepDoIt | 29.6% |
| step: AlongStepDoIt | 10.5% |
| step: other (`Stepping` itself, `G4Step` updates) | 4.0% |
| track: user tracking actions (DD4hep truth handler) | 4.5% |
| event: user event actions (DD4hep truth handler, output) | 3.8% |
| step: sensitive detector and hits | 2.5% |
| track: set-up (`SetInitialStep`, start of tracking) | 2.2% |
| unanchored | 1.6% |
| track: other | 0.9% |
| step: user stepping action (DD4hep stepping sequence, truth handler per step) | 0.9% |
| everything else (stacking, at-rest, end of event, input) | 1.5% |

Within the phases, the component is again decided by the frames below the phase marker:

![Components inside the phases](img/telemetry_components.png)

| Phase, component | Share |
|---|---|
| PostStepDoIt, navigation: locate (`G4Navigator::LocateGlobalPointAndSetup`) | 9.9% |
| PostStepDoIt, hadronic final-state models (mostly the Bertini cascade) | 8.5% |
| GPIL, navigation: ComputeStep | 6.4% |
| GPIL, field propagation: integration (Runge-Kutta, chord finder) | 6.3% |
| GPIL, hadronic cross sections | 6.2% |
| PostStepDoIt, transportation outside the navigator (2.4% new touchable histories) | 5.4% |
| AlongStepDoIt, EM multiple scattering | 4.7% |
| GPIL, field propagation: field evaluation (DD4hep field) | 4.6% |
| Track end, DD4hep truth handler | 4.3% |
| End of event, DD4hep truth handler and output | 3.8% |
| AlongStepDoIt, EM energy loss | 2.8% |

What stands out:

1. Navigation is a fifth of the loop. Half of it is relocating the point after a step on a boundary:
   `LocateGlobalPointAndSetup` has 10.1% inclusive. `G4VoxelNavigation::LevelLocate` is the largest single function
   by self time, with 5.1%.
2. Hadronic cross sections are recomputed in the step-length phase of neutron steps: `UpdateCrossSectionAndMFP` is
   6.2% of the loop and a fifth of the neutron time. Our hypothesis is that the material changes at nearly every
   step, with ECal layers about 1 mm thick; how often the cached value is reused is not measured.
3. The DD4hep full-truth particle handler costs 8.1% of the loop, more than the sensitive detectors (2.5%). Most
   of it is at the end of every track: `Geant4ParticleHandler::end` alone has 3.7% self time. At the end of the
   event `rebaseSimulatedTracks` adds 2.6%.
4. Field propagation is 12.1% with the field evaluation inside it. DD4hep's field lookup
   (`Geant4Field::GetFieldValue` down to `SolenoidField::fieldComponents`) is 4.6%, for a solenoid field.

### By particle and subdetector

The plugin's step context log (`bench/plugin/src/Geant5Telemetry.cpp`) writes, per thread, the time at which the
particle or the subdetector of the current step changes. Each `perf` sample is joined to it by thread id and time
stamp (the container shares the host's process ids for this). 98.5% of the event-loop samples join a context;
"no track" is the time between tracks.

![Phase split by particle](img/telemetry_phase_by_particle.png)

| Particle | Share | Largest components inside |
|---|---|---|
| e- | 28.7% | field propagation 31.7% (integration 16.5%, field evaluation 12.5%, navigation inside it 2.7%), msc 18%, energy loss 14% |
| neutron | 26.4% | hadronic final state 25%, hadronic cross sections 20%, navigation locate 13%, ComputeStep 10% |
| gamma | 21.1% | navigation locate 26%, ComputeStep 17%, transportation 13%, EM discrete 15% |
| no track | 10.6% | truth handler per track 43%, end of event 35%, track set-up 9% |
| e+ | 6.6% | like e- |

These shares can be compared with the stepping cost map of the baseline, a different instrument on different bases:
the cost map gives shares of stepping time over 128 events; this split gives shares of the joined samples over 16
events, including "no track" and excluding the unanchored samples.

| | Cost map (baseline) | Call graph with step context |
|---|---|---|
| neutron | 26.3% | 26.4% |
| e- | 34.5% | 28.7% |
| gamma | 24.8% | 21.1% |
| outside stepping or no track | 10.7% | 10.6% |

The cost map charges the set-up of a track to its first step, which this split files under "no track" and "track
set-up". We posit that this is the difference for electrons and photons, which make most of the tracks.

![Phase split by subdetector](img/telemetry_phase_by_subdetector.png)

The calorimeters are 78% of the joined samples, the ECal alone 63%. In the trackers the GPIL phase is three quarters
of the time: charged particles in the field, few interactions.

### The call tree

![Flame graph](img/telemetry_flame.svg)

Root at the top, callees below, width is the inclusive share; hovering a box gives the function, its library, its
inclusive and exclusive share. The tree, pruned below 0.02% of the samples, is `call_tree.tree` in `telemetry.json`
(nodes with `name`, `value`, `self`, `children`, the format of d3-flame-graph). The folded stacks for other flame
graph tools are in `results/telemetry-2026-12-08/62882401/fullfp_cg/stacks.folded.gz`.

Shares of single models, inclusive, of the 665,645 anchored samples:

| Function | Samples | Share |
|---|---|---|
| Bertini cascade (`G4CascadeInterface`) | 47,618 | 7.15% |
| Nuclear de-excitation (`G4ExcitationHandler`) | 2,087 | 0.31% |
| Compton final state (`G4KleinNishinaCompton::SampleSecondaries`) | 2,079 | 0.31% |
| Fermi break-up (`G4FermiBreakUp*`) | 3 | under 0.01% |

The Compton row is the sampling of the final state only. Steps limited by Compton scattering are 2.3% of stepping
time in the step profile below; that time is the whole step, with its step lengths, navigation and field. A faster
Compton or Fermi break-up kernel, as in Jha et al. (`docs/literature/README.md`, entry 2), acts on the 0.3% only.

With four threads the phase shares agree with the one-thread run under the same instruments to within 0.6 points
(`phases.four_threads`; flame graph in `results/telemetry-2026-12-08/flame_4threads.svg`).

## 2. Hardware counters

Five `perf stat` passes over the same 16 events, one counter set each, with the same build, seed and thread count.
The instructions of the first pass normalise the others. One-thread runs of the image build reproduce bit for bit
(the repeat and the allocation-counter run match the reference), but the counter passes themselves were not
fingerprinted. Counts are user space, cut to the event loop. Each run of the "idle node" column shared the node with ten
other runs, one per CCX; one of them ran four threads. The full-node column covers the window in which all workers were in their event
loops. The DRAM rows count local DRAM; remote DRAM fills are 0.004 per 1,000 instructions. `perf` printed the
`L1-dcache-*` events without the `:u` modifier that was requested; whether kernel time is excluded for those two
events is not checked.

| Quantity | One thread, idle node | 16 x 8, full node |
|---|---|---|
| Instructions per cycle | 1.70 | 1.65 |
| Clock (user cycles per task-clock second) | 3.49 GHz | 2.95 GHz |
| Branches per 1,000 instructions | 163 | |
| Branch misses per 1,000 instructions | 1.56 (0.95% of branches) | 1.57 |
| L1 data loads per 1,000 instructions | 483 | 481 |
| Misses in the L1 data cache per 1,000 instructions | 29.0 | 29.0 |
| L2 demand misses per 1,000 instructions | 6.4 | 6.5 |
| Demand fills from the own L3 per 1,000 instructions | 2.1 | 2.2 |
| Demand fills from DRAM per 1,000 instructions | 0.08 | 0.10 |
| L1 instruction-cache misses per 1,000 instructions | 2.0 | |
| Op-cache misses per 1,000 instructions | 92 | |
| L1 data TLB misses / L2 TLB misses per 1,000 instructions | 21.9 / 0.16 | |
| Cycles with instruction fetch stalled | 49% | |
| Cycles with the micro-op queue empty (front end starved) | 12% | |
| Cycles with dispatch stalled on a full retire queue | 16% | 17% |
| Cycles with dispatch stalled on a full load queue | 7% | |

Zen 3 has no top-down counters, so boundness is inferred:

- Not memory-bandwidth or DRAM bound. At about 300 cycles per fill from DRAM, DRAM latency is at most 4% of the
  cycles. On the full node the demand traffic from DRAM is about 3.5 GB/s.
- Not branch bound. At 15 cycles per miss, mispredictions cost about 4% of the cycles.
- The rest is not attributed. The IPC is 1.7 on a core that dispatches up to 6 per cycle. Most L1 data misses are
  served by L2. Instruction fetch stalls in 49% of the cycles (`ic_fetch_stall`), the micro-op queue is empty in 12%,
  and the retire queue is full in 16%. These counters show stalls in both the front end and the back end; they do not
  separate front-end stalls from L2 and L3 latency. Our hypothesis is latency of L1 and L2
  data accesses plus an instruction footprint larger than the op cache (92 misses per 1,000 instructions), to be
  tested.

With assumed latencies and no overlap between misses, data misses would account for at most 72% of the cycles
(`counters.single_thread.boundness`). That figure is an upper bound built on assumptions; it is no measurement.

On a full node, a thread runs at 2.95 GHz instead of 3.49 GHz, and its IPC drops by 3%. At a fixed instruction count
that makes a thread about 21% slower; the clock alone gives 18%. The baseline shows 27% more CPU time per event in the
production layout than on one thread of an idle node (in the event action), from different events and another
instrument. The difference between 21% and 27% is not explained here. Different events, kernel time and a change
in the instructions per event were not measured, so the remainder is not assigned to the memory system or anything
else.

![Counters by category](img/telemetry_counters_by_category.png)

By category (two more runs under `perf record`, events sampled without precise attribution), every category with
more than 1% of the cycles has an IPC between 1.57 and 1.94. Fills from DRAM are highest in libc, navigation and the
DD4hep actions (figure). The uniform IPC is itself a result to check: sampling without precise attribution moves
events by a few instructions (skid), and near function boundaries that can move them into another category.

## 3. Scaling

### ttbar events

The 128 events of the baseline cost map: counts from the profiled run, CPU time from the paired run of the same
events without the profiler. Fit of CPU = A x^k in log-log.

![CPU against counts](img/telemetry_scaling_ttbar.png)

| Count | Exponent k | Scatter (rms of the log residual) | Linear fit R squared |
|---|---|---|---|
| Steps | 1.00 +- 0.01 | 3.1% | 0.994 |
| Deposited energy | 0.88 +- 0.01 | 6.2% | 0.971 |
| Tracks | 0.87 +- 0.01 | 7.2% | 0.959 |
| Primary particles | 1.1 +- 0.1 | 28% | 0.48 |

CPU time is proportional to the number of steps. Against tracks and deposited energy it grows slower than linearly:
events with more energy make more tracks, but the extra tracks are cheaper on average.

### Single particles

One process per point, one thread, particles from the origin with eta uniform in [-3, 3], 2,000 GeV per point in
total. Time and memory come from runs without the step profiler, steps and tracks from runs with it.

![Single particles against energy](img/telemetry_scaling_single_particle.png)

| Particle | CPU exponent | Steps exponent | Tracks exponent | CPU-ms per GeV at 1 / 10 / 100 GeV | Peak RSS |
|---|---|---|---|---|---|
| e- | 0.96 | 1.01 | 1.00 | 26.1 / 22.2 / 21.2 | 1.56 to 1.57 GiB |
| gamma | 0.97 | 0.98 | 0.99 | 23.5 / 22.0 / 20.0 | 1.56 to 1.57 GiB |
| neutron | 0.96 | 0.95 | 1.14 | 17.4 / 19.7 / 14.6 | 1.56 to 1.57 GiB |
| pi- | 0.85 | 0.87 | 1.02 | 31.0 / 21.8 / 15.7 | 1.56 to 1.57 GiB |

EM showers scale almost linearly with energy, a little below it. Pion showers are the most sub-linear: per GeV, a 100
GeV pion costs half of a 1 GeV pion. Peak memory does not depend on the energy: the high-water mark grows by 12 to 22
MiB during a run, against 1.55 GiB of geometry, physics tables and libraries.

## 4. Memory

### Allocations

`bench/telemetry/g5malloc.c` is preloaded and counts every `malloc`, `calloc`, `realloc`, `free` and aligned
allocation per thread; one call in 16,384 (at random) is sampled with its call stack. Sampling starts at the first
event.

| Quantity | One thread | Four threads |
|---|---|---|
| Allocations per event | 13.9 million | 13.8 million |
| Bytes requested per event | 767 MB | 917 MB |
| Allocation rate | 0.68 million per second | 2.1 million per second |
| Mean size | 55 bytes | 67 bytes |
| Allocations during start-up, before the first event | 357 million | 347 million |

![Allocation sites](img/telemetry_alloc_sites.png)

| Where the calls come from | Share of calls |
|---|---|
| Sensitive detectors (DD4hep `Geant4SensDetActionSequence`) | 59.2% |
| ... of which `G4HCtable::GetCollectionID`, building strings | 52.7% |
| End of event: truth handler (`endEvent`) | 19.2% |
| End of track: truth handler | 9.7% |
| End of event: EDM4hep output | 10.0% |
| Geant4 physics and transport | under 2% |

Sensitive detectors and truth handling together are 88.1% of the calls, and 98% with the output.

The largest source is a lookup. For every hit, DD4hep's `Geant4SensDetActionSequence::collection` asks Geant4 for
the collection id by index. `G4VSensitiveDetector::GetCollectionID(int)` builds the string "detector/collection",
and `G4HCtable::GetCollectionID` compares it with a string it builds for every registered collection. The CPU cost
is small (0.9% of the loop inclusive, `malloc` and `free` together 1.3%), so the allocations are not where the time
goes. Geant4's own transport allocates almost nothing per step, because tracks, steps and dynamic particles come
from `G4Allocator` pools.

### Resident memory over a long run

From the per-event memory of the 16 workers of the baseline long run, 1,024 events per process.

![RSS growth](img/telemetry_rss_growth.png)

| Events finished by the worker | Peak RSS per worker |
|---|---|
| 1 | 2.0 to 2.1 GiB |
| 64 | 4.14 to 4.60 GiB |
| 512 | 5.56 to 5.97 GiB |
| 1,024 | 5.60 to 5.97 GiB |

| Growth per worker | Mean | Largest |
|---|---|---|
| from 64 to 1,024 events | 1.45 GiB | 1.75 GiB |
| from 512 to 1,024 events | 0.05 GiB | 0.31 GiB |

Most of the growth is over by about 500 events, but not all of it: one worker still rose by 0.307 GiB after event
512. In the single-particle runs one shower adds little. We posit that the
growth comes from the largest events of a long run and from the memory the allocator keeps after them; that split
is not measured here.

## 5. Subdetector, particle and process together

![Stepping time by subdetector, particle and process](img/telemetry_crosstable.png)

Job 62908145 ran the stepping profiler of `bench/plugin` over all 1,024 golden events, with stock Geant4 in the
pinned image and seed 1001. Each of 64 single-thread workers took 16 events on its own physical core. The other
64 cores ran the same events without the profiler. Timing convention: a cell holds the time between consecutive calls of the
stepping action, charged to the subdetector and particle of the step and to the process that limited it. Shares
are of that stepping time, 30.4 CPU-s per event with the profiler. Another 10.8% of the event is outside stepping.
The profiler slows the events by a factor of 1.115, and cheap steps more than expensive ones, so the shares of
`Transportation` cells are slightly high. The node was full, so the ns per step are about 5% above those of the
baseline cost map, which ran on 32 cores. This is a table of shares and no ledger figure.

The error of a share is a delete-one jackknife over the 64 workers, which hold disjoint events.

| Subdetector | Particle | Process | Time | Error | Steps | ns per step | Steps per event |
|---|---|---|---|---|---|---|---|
| ECalEndcap | gamma | Transportation | 8.3% | 0.14 | 19.6% | 812 | 3,108,661 |
| ECalBarrel | neutron | Transportation | 7.3% | 0.10 | 11.8% | 1,181 | 1,878,274 |
| ECalBarrel | gamma | Transportation | 6.6% | 0.12 | 15.5% | 812 | 2,464,676 |
| ECalEndcap | e- | msc | 6.0% | 0.10 | 4.1% | 2,810 | 649,689 |
| ECalBarrel | e- | msc | 5.7% | 0.10 | 3.7% | 2,914 | 592,132 |
| ECalEndcap | neutron | Transportation | 5.0% | 0.05 | 8.0% | 1,206 | 1,269,275 |
| HCalEndcap | e- | eIoni | 4.0% | 0.07 | 2.5% | 2,978 | 403,911 |
| ECalEndcap | e- | eIoni | 3.0% | 0.05 | 2.0% | 2,911 | 317,270 |
| ECalBarrel | e- | eIoni | 2.9% | 0.05 | 1.8% | 3,046 | 292,123 |
| ECalEndcap | e- | Transportation | 2.1% | 0.04 | 1.0% | 4,173 | 154,898 |
| ECalBarrel | neutron | hadInelastic | 2.1% | 0.03 | 0.0% | 129,955 | 4,831 |
| ECalBarrel | e- | Transportation | 1.8% | 0.03 | 0.8% | 4,426 | 120,239 |

All 936 cells are in `results/telemetry-2026-12-08/crosstable-62908145/crosstable.csv`; the figure shows them in six
groups of subdetectors.

What the table adds to the one-dimensional splits:

1. Four cells are 27.3% of the stepping time and 55.0% of the steps: photons and neutrons that cross a volume
   boundary in the two ECals. Each such step is cheap (0.8 to 1.2 microseconds) and there are 8.7 million of them
   per event.
2. Electrons and positrons limited by multiple scattering or ionisation in the ECals are another 20.4%.
3. Inelastic hadronic interactions are 7.3% of the time in 0.11% of the steps, at about 0.13 ms each in the ECal.
4. The table is concentrated:

   | Largest cells | Share of stepping time |
   |---|---|
   | 10 | 51.0% |
   | 20 | 65.5% |
   | 60 | 90.1% |
   | 175 | 99.0% |

5. Over the full file the ECal barrel and the ECal endcap are level, at 34.0% and 34.1%. The baseline cost map,
   on the first 128 events, gave 36.4% and 31.6%.

## 6. Output writers

Inside ddsim the output is written at the end of each event by the output action (`Geant4OutputAction::end`, which calls `Geant4Output2EDM4hep`). ROOT and podio have no
frame pointers, so the compression and streaming below that action lose their stacks and are counted among the
unanchored samples. Of the 676,238 event-loop samples of the call graph run:

| Samples | Count | Share of the event loop |
|---|---|---|
| under the output action, on anchored stacks | 2,991 | 0.44% |
| unanchored, in zlib | 2,534 | 0.37% |
| unanchored, in `libRIO` | 169 | 0.02% |
| unanchored, in `libedm4hep` | 161 | 0.02% |
| sum | 5,855 | 0.87% |
| upper bound: the output action and every unanchored sample outside CLHEP and `libm` | 8,977 | 1.33% |

The event loop of that run was on a CPU for 338.19 s of its 338.53 s of wall time. Time off the CPU, from any cause, is 0.1% of the wall time, so waiting on the file system is
at most that. The output went to scratch. The file is closed after the event loop; that time is in
the 31 s of start-up and exit and is not split here.

For comparison, the writers of the stages after Geant4, from `docs/benchmarks/chain.md`:

| Stage | Writer | Cost |
|---|---|---|
| Geant4 (ddsim) | EDM4hep output action with ROOT compression | 0.9% of the event loop, at most 1.3% |
| Tracking | `RootParticleWriter`, serial, every truth particle to `particles.root` | 6.1 of 6.8 thread-s per event, 89% |
| Tracking | writer of `sim_with_tracks.root` | 0.32 thread-s per event |
| Pandora | `podio-merge-files` of the slices into `reco_edm4hep.root` on CFS | 39 of 48.9 node-ms per event |

## What is not covered

- The call graph is of user space only, with Geant4 and DD4hep rebuilt with frame pointers. ROOT, CLHEP, the C and
  C++ runtime and Python have none: 1.6% of the samples lose their stack, and a leaf in those libraries hides its
  direct caller. Functions inlined by the compiler do not appear (for example `G4VSensitiveDetector::Hit`).
- The phase rules are a hand-written list of marker functions. A function that is not on the list is filed under
  the nearest marker above it.
- Hardware counters by category use sampling without precise attribution (no IBS). Per-category differences of a
  few percent are not resolved.
- The overheads of `perf stat`, sampled counters and the allocation counter are not resolved: one repeat of the
  image build on that node differed by 2.9%. One repeat per node does not establish a noise floor.
- The full-node counters come from short runs (16 events per process) and the window in which all workers were in
  their event loops. They are not a ledger measurement.
- Pileup, other detectors, physics lists and Geant4 versions are not covered. The 16 golden events are the first 16
  of the file.
- Peak memory growth over a long run is not split into live data and memory kept by the allocator.
- The step profile charges a whole step to the process that limited it. It does not say which process cost the
  time inside the step; the phases of section 1 do that, from 16 events.
- The writer shares inside ddsim come from 16 events with one thread, with the output on scratch.

## Reproduce

```bash
source bench/jobs/env_perlmutter.sh        # with G5_WORK, G5_INPUT, G5_EXTRA_MOUNTS for your site
G5_CXX_FLAGS="-march=x86-64 -mtune=generic -fno-omit-frame-pointer -mno-omit-leaf-frame-pointer" \
    stack/run_in_image.sh bench/plugin/build.sh $G5_PLUGIN_PATH
stack/run_in_image.sh gcc -O2 -fPIC -shared -o $G5_PLUGIN_PATH/libg5malloc.so bench/telemetry/g5malloc.c -lpthread
salloc -A $G5_ACCOUNT -C cpu -q interactive -N 3 -t 01:30:00 --exclusive -J g5-telemetry bash bench/jobs/telemetry_job.sh
stack/run_in_image.sh python3 bench/telemetry/assemble.py --job-dir results/telemetry-2026-12-08/62882401 \
    --single-dir results/telemetry-2026-12-08/62882069 --baseline results/baseline-2026-12-08 \
    --out results/telemetry-2026-12-08/telemetry.json --img docs/benchmarks/img
python3 bench/telemetry/flamegraph.py results/telemetry-2026-12-08/62882401/fullfp_cg/calltree.json \
    --out docs/benchmarks/img/telemetry_flame.svg
```

The table of section 5:

```bash
sbatch -A $G5_ACCOUNT -C cpu -q debug -N 1 -t 00:30:00 --exclusive -J g5-crosstable bench/jobs/crosstable_job.sh
python3 bench/telemetry/crosstable.py $G5_RESULTS/<job>/plugin_costmap/prof*.json \
    --csv crosstable.csv --json crosstable.json --img docs/benchmarks/img/telemetry_crosstable.png
```

Job 62882401 ran the roles `callgraph counters scaling` with `G5_TEL_SKIP_SINGLE=1`; the single particles had run in
job 62882069, whose golden-unit runs failed because the input directory was not mounted (fixed with
`G5_EXTRA_MOUNTS`). The call trees in the results were recomputed on a login node from the same `perf.data` after the
phase and component rules were refined (hadronic split; after review: DD4hep stepping and tracking sequences, final-state
models before cross sections); the commit of the rules is the one of this page.
