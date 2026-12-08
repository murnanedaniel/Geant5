# Baseline: Geant4 as shipped, on the golden unit

Deliverable D0.1. Measured on 2026-12-08 with the benchmark suite of this repository, in the pinned image, on
Perlmutter CPU nodes. Every number has its result file under
[`results/baseline-2026-12-08/`](https://github.com/murnanedaniel/Geant5/tree/main/results/baseline-2026-12-08);
the complete tables are in [baseline_tables.md](baseline_tables.md).

## The numbers

| Quantity | Value | Where from |
|---|---|---|
| Throughput, 16 processes x 8 threads (the production layout), long run, first start to last exit | **13,963 events per node-hour, 258 node-ms per event** | 16 x 1,024 events, job 62876519; the ledger headline |
| The same run, event loops only | 14,379 events per node-hour, 250 node-ms per event | |
| The same layout, three short repeats (64 events per process), event loops only | 13,285 / 13,183 / 13,132, mean 13,200 | job 62875347 |
| The same repeats, first start to last exit | 10,061 / 10,132 / 10,149 (356 node-ms per event) | start-up is a quarter of these runs |
| Best layout in the event loop, 128 processes x 2 threads, 8 events per process | 15,415 in the loop, 9,957 from first start to last exit | job 62875347; a short run |
| CPU seconds per event, one thread, idle node | 23.9 (32 events) | job 62875347 |
| CPU seconds per event, production layout, full node | 30.8 (1,024 events) | job 62875347 |
| Peak resident memory, one thread | 1.99 GiB | 32 events |
| Peak resident memory, one 8-thread worker | 5.97 GiB in the long run, 4.83 GiB after 64 events | |
| Peak resident memory, node, 16 x 8 (sum over workers) | 90.7 GiB in the long run, 69.4 GiB after 64 events | |
| Start-up plus exit per process | 36 s | |
| Output on disk | 6.33 MB per event | |
| Steps and tracks per event | 14.9 million steps, 1.6 million tracks | cost map, 128 events |

Memory is in GiB (2^30 bytes) throughout. In the long run every process simulates all
golden inputs with its own seed, so the 16,384 simulated events come from 1,024 generator events.

The budget is 36 node-ms per event for the whole chain. Stock Geant4 alone is at 258.

## What we did not expect

The prior was that electromagnetic showers in the calorimeters dominate. The calorimeter part holds. The rest of
the picture is different, and it changes what to attack first.

1. The imported ledger row understates stock for production-length runs. At the imported run length (32 events
   per process) and on the same input, outer throughput is 8,315 events per node-hour here. The imported row
   has 6,517, so the like-for-like factor is 1.28, and most of it is the shorter start-up. The factor of about 2
   between the imported row and the long run comes from the run length and the timer: in a long run, start-up
   and the idle tail no longer weigh. The cross-check table in section 1 has the figures. CPU time per event agrees with the earlier study. The "first optimisation
   round" was a short run too. On the event-loop times in the result files of that earlier study it is 2.4 times
   stock, where the ledger suggests 3.35. Those files are imported evidence and are not in this repository:
   `metrics_pu0_base_P16_T8_k32.json` and `metrics_pu0_pure_P16_T16_smt_ccd.json` of the ColliderML study
   `ddsim_speedup_2026-11-23` (issue #12 has the figures).
2. Neutrons take a quarter of the stepping time (26%). Electrons take 34% and photons 25%. An event has 4.0
   million neutron steps, and 3.5 million of them end on a volume boundary.
3. Geometry limits most steps. Of all steps, 68% end on a volume boundary and not on a physics process, and they
   hold 46% of the stepping time. In the ECal a photon or a neutron moves about 1 mm per step.
4. In the `perf` profile, navigation is the largest category with 22% of the cycles. EM physics has 15% and
   hadronic physics 12%. Navigation, solids, field propagation and the transportation process together have 34.5%,
   and 39% with the evaluation of the DD4hep field.
   A geantino needs 721 steps to leave the detector.
5. The ECal has 68% of the stepping time and the HCal 18.5%. Inside the ECal the time is spread over six materials
   (air included); tungsten has 27% of the total.
6. The stock multithreaded run is not bit-reproducible. Two runs with the same seed and 8 threads differ in about
   two thirds of the events (issue #10). With one thread the run is reproducible, across nodes and jobs. With one
   thread it also stores every event twice (issue #5).
7. Threads lower the throughput. One process that fills the cores with threads reaches 40% of the rate of
   independent one-thread runs, measured over its event loop. With the end-of-run tail removed the estimate is 59%. One process with 256
   threads is the slowest way to fill a node. The production layout leaves the second hardware thread of every
   core idle. Layouts that use all hardware threads are about 14% faster in the tail-removed estimate. More and smaller processes are faster and need
   more memory (table in section 4). Memory also grows with run length: the long run needs 90.7 GiB where the
   64-event repeats need 69.4 GiB.
8. Output writing is 0.3% of the cycles in the event loop. Start-up plus exit is 36 s per process, even with the
   Geant4 data on memory-backed local disk.
9. A 0.1% equivalence test needs about 100,000 events per sample. Stock against stock with another seed is
   inconclusive on every primary quantity with 1,024 events (issue #13).
10. Event generation costs more than stock Geant4: 411 node-ms per event, on a node that is 3% busy
    ([generation.md](generation.md), issue #14).

## How it was measured

Everything below comes from `bench/` (see [the benchmark suite](suite.md)) at the commits given in the result
files, in the pinned image (`sw:pr-9`, digest `sha256:d91907fa...0b1b`). The machine is a Perlmutter CPU node: two
AMD EPYC 7763, 128 cores with two hardware threads each, 512 GB.

- Input: the golden file, 1,024 ttbar events at 14 TeV with no pileup (SHA-256 `a38a3e5c...a310bf`).
- Steering: `stack/ddsim_golden.py`, the ColliderML production configuration.
- Geant4 datasets on node-local memory-backed `/tmp`, outputs on Lustre scratch. Nothing is pinned unless stated.
- Throughput follows the ledger convention ([hill climb](../hill_climb.md#the-ledger-convention)). The headline
  is the outer rate of a long run: all events divided by the time from the first process start to the last process
  exit. The in-loop rate, over the event loops alone, is given next to it. Short runs are compared on the in-loop
  rate; their outer rate is listed and is dominated by start-up. Start-up plus exit is 36 s per process.

## 1. Throughput

| Run | Job | Host | Events | Events per node-hour (event loop) | Without the end-of-run tail | In-loop node-ms per event | At production run length | First start to last exit (outer) | Outer node-ms per event | CPU-s per event | Start-up and exit (s) | Peak RSS per worker (GiB) | Peak RSS, node (GiB) | Output MB per event |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| repeat 1 | 62875347 | nid200037 | 1,024 | 13,285 | 15,086 | 271.0 | 13,200 | 10,061 | 357.8 | 30.75 | 36 | 4.68 | 68.5 | 6.33 |
| repeat 2 | 62875347 | nid200037 | 1,024 | 13,183 | 15,063 | 273.1 | 13,100 | 10,132 | 355.3 | 30.82 | 35 | 4.75 | 68.3 | 6.33 |
| repeat 3 | 62875347 | nid200037 | 1,024 | 13,132 | 14,985 | 274.1 | 13,051 | 10,149 | 354.7 | 30.96 | 35 | 4.83 | 69.4 | 6.34 |
| seed 2002 | 62875347 | nid200037 | 1,024 | 12,943 | 15,056 | 278.1 | 12,863 | 10,250 | 351.2 | 31.05 | 36 | 4.72 | 68.9 | 6.34 |
| pinned | 62875347 | nid200037 | 1,024 | 13,326 | 15,205 | 270.1 | 13,243 | 10,139 | 355.1 | 30.45 | 34 | 4.76 | 69.2 | 6.36 |
| long run, 1,024 events per process | 62876519 | nid200058 | 16,384 | 14,379 | 14,824 | 250.4 | 14,279 | 13,963 | 257.8 | 31.02 | 36 | 5.97 | 90.7 | 6.33 |

The ledger headline is the outer rate of the long run: all events divided by the time from the first process
start to the last process exit. "Event loop" is events divided by the time from the first event to the last in
each process, summed over processes. In the 64-event runs the threads run out of events one after the other, and that idle tail is inside
the event-loop time. The column "without the end-of-run tail" divides thread count times events by thread time
(defined in [the suite page](suite.md)). The long run is the direct measurement: with 128 events per thread the
tail is 3% of the event loop. Over the event loops it gives 14,379 events per node-hour. The tail-free estimate from the short repeats is 15,045, which is 4.6% higher. The tail-free column is
therefore about 5% optimistic, here and in the packing table of section 4.

Pinning each worker to its own eight cores changes nothing measurable (13,326 against 13,200 in the loop).

### Cross-check against the imported ledger row

| Quantity | Imported row (sw:pr-8, 2026-11-23) | This suite (sw:pr-9) |
|---|---|---|
| Events per node-hour, first start to last exit | 6,517 | 8,315 |
| Events per node-hour, event loop | 6,666 (includes start-up of each process) | 11,704 |
| Start-up and exit per process (s) | about 90 | 36 |
| CPU-s per event, one thread, first 16 events | 27.6 | 26.94 |

## 2. CPU time per event and memory

| Events | CPU-s per event (event loop) | CPU-s per event (inside the event action) | Median | Min | Max | Peak RSS (GiB) | Start-up and exit (s) | Job | Host |
|---|---|---|---|---|---|---|---|---|---|
| 32 | 23.91 | 23.49 | 21.32 | 10.46 | 47.32 | 1.99 | 32 | 62875347 | nid200040 |

The one-thread run uses the serial run manager, which stores every event twice (issue #5). The CPU time inside
the event action leaves the output out and is the cleaner figure: 23.5 s per event on these 32 events. The same
32 events inside the production layout on a full node take 29.9 s, which is 27% more. (The two runs use different
random streams, so this compares samples of the same events.) Event to event the time ranges from 10 to 47 s.

Memory grows by about 0.3 GiB per thread (thread table in section 4). It also grows with the length of the run
until the largest events have been seen. In the 64-event repeats the largest worker peaks at 4.7 to 4.8 GiB and the node at 69.4 GiB. In the long run
the largest worker reaches 5.97 GiB and the node 90.7 GiB, which is 31% more. A worker levels off after about
500 events. Short runs therefore understate the memory of a production run, and that matters for packing: the
memory column of the packing table in section 4 comes from short runs.

![Resident memory of the production layout](img/memory_16x8.png)

## 3. The cost map

128 events, one thread per process, with the stepping profiler of `bench/plugin`. The profiler slows these ttbar
events by a factor of 1.107. The factor depends on the kind of step: for neutral geantinos, whose steps are cheap,
it is 1.188, and for charged geantinos 1.060. Shares are of the time seen by the stepping action; another 10.7% of the event is spent outside stepping
(event set-up and the end-of-event work of the truth handler).

| Events | Steps per event | Tracks per event | Mean time per step (ns) | CPU-s per event, profiled | Share of event time outside stepping | Profiler slow-down |
|---|---|---|---|---|---|---|
| 128 | 14,889,305 | 1,609,642 | 1,816 | 30.27 | 10.7% | x1.107 |

![Stepping time by subdetector](img/cost_by_subdetector.png)

| Subdetector | Time | Steps | ns per step | Steps per event | Mean step (mm) |
|---|---|---|---|---|---|
| ECalBarrel | 36.4% | 42.1% | 1,567 | 6,273,993 | 0.90 |
| ECalEndcap | 31.6% | 37.4% | 1,536 | 5,567,509 | 0.82 |
| HCalEndcap | 13.2% | 10.3% | 2,329 | 1,531,281 | 6.27 |
| HCalBarrel | 5.3% | 4.1% | 2,351 | 606,671 | 7.90 |
| ShortStrips | 4.3% | 1.4% | 5,600 | 207,878 | 30.27 |
| LongStrips | 3.9% | 1.6% | 4,295 | 242,728 | 33.26 |
| World | 2.1% | 0.9% | 4,268 | 131,538 | 226.07 |
| Pixels | 1.4% | 0.4% | 6,913 | 53,000 | 14.01 |
| MuonSpectrometerEndCap | 1.1% | 1.2% | 1,706 | 174,507 | 46.89 |
| Solenoid | 0.6% | 0.3% | 2,959 | 51,355 | 17.10 |
| MuonSpectrometerBarrel | 0.2% | 0.3% | 1,477 | 43,480 | 62.79 |
| PST | 0.0% | 0.0% | 3,635 | 2,946 | 2.93 |
| BeamPipe | 0.0% | 0.0% | 3,694 | 2,419 | 2.24 |

![Stepping time by particle type](img/cost_by_particle.png)

| Particle | Time | Steps | ns per step | Steps per event | Mean step (mm) |
|---|---|---|---|---|---|
| e- | 34.5% | 19.4% | 3,228 | 2,889,984 | 0.68 |
| neutron | 26.3% | 27.2% | 1,761 | 4,046,665 | 5.57 |
| gamma | 24.8% | 46.5% | 970 | 6,922,808 | 6.87 |
| e+ | 7.2% | 4.0% | 3,284 | 593,417 | 1.43 |
| pi+- | 2.7% | 0.6% | 8,737 | 85,015 | 12.04 |
| proton | 1.6% | 0.5% | 5,791 | 73,815 | 2.66 |
| ion | 1.1% | 0.2% | 8,015 | 36,719 | 0.00 |
| neutrino | 0.7% | 1.4% | 951 | 213,161 | 31.68 |
| kaon | 0.5% | 0.1% | 13,992 | 9,375 | 14.66 |
| mu+- | 0.2% | 0.1% | 5,825 | 7,897 | 14.12 |
| other | 0.2% | 0.0% | 12,969 | 3,309 | 16.02 |
| light ion | 0.1% | 0.0% | 5,285 | 7,140 | 0.99 |

![Stepping time by process](img/cost_by_process.png)

| Process | Time | Steps | ns per step | Steps per event | Mean step (mm) |
|---|---|---|---|---|---|
| Transportation | 46.4% | 68.0% | 1,240 | 10,120,122 | 6.79 |
| msc | 15.2% | 10.1% | 2,748 | 1,499,649 | 0.12 |
| eIoni | 14.9% | 8.2% | 3,315 | 1,218,598 | 1.54 |
| hadInelastic | 7.4% | 0.1% | 122,337 | 16,260 | 10.91 |
| eBrem | 4.0% | 2.0% | 3,637 | 296,693 | 0.59 |
| hadElastic | 3.7% | 3.5% | 1,932 | 524,474 | 7.79 |
| hIoni/ionIoni/muIoni | 2.7% | 0.8% | 6,060 | 120,413 | 8.43 |
| phot | 2.2% | 2.5% | 1,603 | 378,317 | 1.91 |
| compt | 2.2% | 3.8% | 1,052 | 572,751 | 6.79 |
| Rayl | 0.3% | 0.4% | 1,437 | 53,816 | 3.67 |
| captureAtRest | 0.2% | 0.0% | 390,723 | 161 | 0.00 |
| conv | 0.2% | 0.2% | 1,682 | 37,166 | 4.88 |

The process is the one that limited the step. `Transportation` means the step ended on a volume boundary. The
time of a step is charged to that process, but it contains everything Geant4 did for the step: all processes
proposed a step length, the navigator computed the distance to the boundary, the field was integrated.

![Largest cells of the cost map](img/cost_top_cells.png)

| Subdetector | Particle | Process | Time | Steps | ns per step | Steps per event | Mean step (mm) |
|---|---|---|---|---|---|---|---|
| ECalBarrel | neutron | Transportation | 7.6% | 12.6% | 1,105 | 1,868,972 | 1.11 |
| ECalEndcap | gamma | Transportation | 7.5% | 17.9% | 762 | 2,665,406 | 0.89 |
| ECalBarrel | gamma | Transportation | 7.1% | 16.9% | 763 | 2,516,119 | 0.99 |
| ECalBarrel | e- | msc | 6.1% | 4.0% | 2,758 | 599,498 | 0.09 |
| ECalEndcap | e- | msc | 5.5% | 3.7% | 2,671 | 557,898 | 0.10 |
| ECalEndcap | neutron | Transportation | 4.9% | 7.9% | 1,125 | 1,173,662 | 1.13 |
| HCalEndcap | e- | eIoni | 3.9% | 2.4% | 2,918 | 357,118 | 0.24 |
| ECalBarrel | e- | eIoni | 3.1% | 2.0% | 2,878 | 295,801 | 0.13 |
| ECalEndcap | e- | eIoni | 2.9% | 1.8% | 2,832 | 272,726 | 0.13 |
| ECalBarrel | neutron | hadInelastic | 2.2% | 0.0% | 123,250 | 4,807 | 3.24 |
| ECalEndcap | e- | Transportation | 1.9% | 0.9% | 3,979 | 131,760 | 0.34 |
| ECalBarrel | e- | Transportation | 1.9% | 0.8% | 4,194 | 122,680 | 0.33 |
| ECalEndcap | neutron | hadInelastic | 1.5% | 0.0% | 123,538 | 3,199 | 3.24 |
| LongStrips | gamma | Transportation | 1.4% | 0.8% | 3,369 | 113,540 | 37.71 |
| HCalEndcap | neutron | hadInelastic | 1.4% | 0.0% | 84,871 | 4,399 | 19.55 |

| Energy | Time | Steps | ns per step | Steps per event | Mean step (mm) |
|---|---|---|---|---|---|
| 0.1-1MeV | 39.7% | 42.9% | 1,682 | 6,388,635 | 5.70 |
| 1-10MeV | 25.7% | 28.4% | 1,642 | 4,223,694 | 4.07 |
| 10-100keV | 12.3% | 10.9% | 2,052 | 1,625,537 | 4.77 |
| 10-100MeV | 8.5% | 7.1% | 2,172 | 1,062,977 | 9.59 |
| 1-10keV | 4.9% | 4.9% | 1,822 | 732,518 | 4.07 |
| <1keV | 3.4% | 3.8% | 1,621 | 570,759 | 5.76 |
| 0.1-1GeV | 3.3% | 1.4% | 4,145 | 213,335 | 8.37 |
| 1-10GeV | 1.6% | 0.4% | 7,706 | 57,604 | 15.35 |
| 10-100GeV | 0.4% | 0.1% | 9,656 | 12,400 | 42.82 |
| >100GeV | 0.0% | 0.0% | 4,636 | 1,847 | 122.77 |

Two thirds of the stepping time is spent on particles between 100 keV and 10 MeV.

### Where the tracks come from

| Particle | Creator process | Tracks per event | Share | Mean kinetic energy at creation (MeV) |
|---|---|---|---|---|
| e- | compt | 572,136 | 35.5% | 0.475 |
| e- | phot | 378,315 | 23.5% | 0.216 |
| gamma | eBrem | 277,741 | 17.3% | 6.037 |
| gamma | annihil | 74,585 | 4.6% | 0.744 |
| e- | eIoni | 48,964 | 3.0% | 0.895 |
| e+ | conv | 37,166 | 2.3% | 30.927 |
| e- | conv | 37,166 | 2.3% | 30.443 |
| gamma | neutronInelastic | 32,734 | 2.0% | 1.213 |
| gamma | nCapture | 27,028 | 1.7% | 1.897 |
| e- | hIoni | 26,739 | 1.7% | 0.592 |

Two thirds of all tracks are electrons, and most of those are Compton and photoelectric electrons of a few hundred
keV. Neutrons are 1.6% of the tracks and 27% of the steps. A neutron takes 150 steps on average, a photon 17 and
an electron 3.

### Function-level profile

`perf`, user-space cycles, 16 events with 2 threads, cut to the event loop. Self time: each sample is charged to
the function it was taken in.

![Cycles by category](img/perf_categories.png)

| Category | Share of cycles |
|---|---|
| navigation | 22.0% |
| EM physics | 15.3% |
| hadronic physics | 12.1% |
| stepping and tracking kernel | 11.6% |
| DD4hep actions and hits | 9.4% |
| field propagation | 5.5% |
| field evaluation (DD4hep) | 4.8% |
| transportation process | 3.8% |
| solids | 3.1% |
| random numbers and CLHEP | 2.2% |
| particles and materials | 1.9% |
| libc (malloc, memcpy) | 1.6% |
| libm | 1.4% |
| thread-local storage access | 1.2% |
| process management | 1.2% |
| C++ runtime | 0.8% |
| math, tables and utilities | 0.8% |
| output and ROOT I/O | 0.3% |
| physics lists | 0.3% |
| hits (Geant4 side) | 0.2% |
| decay | 0.1% |
| other physics (unplaced) | 0.1% |
| kernel and unresolved | 0.0% |

### Geometry only, and single particles

| Particle | Particles | Steps per particle | CPU microseconds per particle | ns per step | Profiler slow-down | Steps by subdetector |
|---|---|---|---|---|---|---|
| geantino | 100000 | 721.3 | 586.0 | 812 | x1.188 | ECalBarrel 27%, ECalEndcap 25%, Pixels 7% |
| chargedgeantino | 100000 | 758.4 | 1,670.2 | 2,202 | x1.060 | ECalBarrel 26%, ECalEndcap 24%, Pixels 7% |

A neutral geantino costs 812 ns per step with no physics at all. The mean step of the ttbar cost map costs
1,816 ns with the profiler, about 1,640 ns without (using the ttbar factor of 1.107). A charged geantino in the field costs 2,202 ns per step.

| Particle | Energy (GeV) | Events | CPU-s per event | CPU-ms per GeV | Steps per event | Tracks per event | Largest subdetector |
|---|---|---|---|---|---|---|---|
| e- | 1 | 2000 | 0.0288 | 28.81 | 13,389 | 1,467 | ECalEndcap (34%) |
| e- | 10 | 200 | 0.2486 | 24.86 | 143,609 | 14,560 | ECalBarrel (49%) |
| e- | 100 | 20 | 2.3918 | 23.92 | 1,404,172 | 146,234 | ECalEndcap (51%) |
| gamma | 1 | 2000 | 0.0263 | 26.28 | 14,114 | 1,461 | ECalBarrel (40%) |
| gamma | 10 | 200 | 0.2455 | 24.55 | 144,097 | 14,481 | ECalEndcap (48%) |
| gamma | 100 | 20 | 2.2383 | 22.38 | 1,310,224 | 140,670 | ECalEndcap (59%) |
| pi+ | 1 | 2000 | 0.0295 | 29.54 | 13,231 | 907 | ECalBarrel (36%) |
| pi+ | 10 | 200 | 0.2236 | 22.36 | 111,292 | 11,097 | ECalBarrel (43%) |
| pi+ | 100 | 20 | 1.7659 | 17.66 | 874,540 | 121,722 | ECalBarrel (39%) |
| neutron | 1 | 2000 | 0.0193 | 19.27 | 9,854 | 614 | ECalBarrel (43%) |
| neutron | 10 | 200 | 0.2212 | 22.12 | 108,887 | 9,882 | ECalBarrel (41%) |
| neutron | 100 | 20 | 1.6342 | 16.34 | 779,728 | 117,758 | ECalBarrel (26%) |
| mu- | 1 | 2000 | 0.0070 | 6.99 | 2,125 | 237 | ECalBarrel (19%) |
| mu- | 10 | 200 | 0.0158 | 1.58 | 6,030 | 1,488 | HCalEndcap (21%) |
| mu- | 100 | 20 | 0.0481 | 0.48 | 22,526 | 7,141 | HCalEndcap (60%) |

Electron, photon, pion and neutron showers all cost 16 to 30 CPU-ms per GeV. The figures include the profiler, whose factor was not measured for single particles (for ttbar it is 1.107).

## 4. Scaling

### Event time against counts

| Count | Sample | Events | a (s per unit) | b (s) | R squared | RMS residual / mean |
|---|---|---|---|---|---|---|
| Primary particles | cost map run, with profiler | 128 | 0.224 | -5.32 | 0.478 | 31.6% |
| Tracks | cost map run, with profiler | 128 | 1.6e-05 | 4.46 | 0.956 | 9.2% |
| Steps | cost map run, with profiler | 128 | 2.04e-06 | -0.03 | 0.992 | 3.8% |
| Primary particles | throughput repeat 1, no profiler | 1024 | 0.191 | 0.40 | 0.340 | 31.8% |
| Stored hits and cells | throughput repeat 1, no profiler | 1024 | 0.000526 | -2.89 | 0.905 | 12.0% |

![Event time against counts](img/event_time_scaling.png)

The number of steps predicts the event time to 4% (RMS), and the number of tracks to 9%. Stored hits and cells
predict it to 12%. The number of primary particles is a poor predictor (32%).

### Threads

| Threads | Events | Events per hour (event loop, measured) | Efficiency, measured | Events per hour with the tail removed (estimate) | Efficiency with the tail removed | Thread CPU-s per event | Thread utilisation | Peak RSS (GiB) | Start-up and exit (s) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 16 | 177 | 1.00 | 182 | 1.00 | 19.95 | 0.98 | 1.86 | 31 |
| 2 | 16 | 353 | 1.00 | 371 | 1.02 | 20.09 | 0.99 | 2.13 | 30 |
| 4 | 16 | 570 | 0.80 | 723 | 0.99 | 20.20 | 0.80 | 2.44 | 30 |
| 8 | 32 | 882 | 0.62 | 1,140 | 0.78 | 24.15 | 0.74 | 3.75 | 32 |
| 16 | 64 | 1,692 | 0.60 | 2,118 | 0.73 | 25.59 | 0.75 | 6.57 | 32 |
| 32 | 128 | 2,789 | 0.49 | 4,296 | 0.74 | 26.99 | 0.65 | 11.18 | 35 |
| 64 | 256 | 5,512 | 0.49 | 8,094 | 0.69 | 28.04 | 0.67 | 20.86 | 39 |
| 128 | 512 | 9,050 | 0.40 | 13,760 | 0.59 | 30.14 | 0.59 | 40.48 | 49 |
| 256 | 1024 | 10,598 | 0.23 | 13,276 | 0.28 | 37.42 | 0.43 | 77.29 | 65 |

![Thread scaling](img/thread_scaling.png)

Each point is one process on an otherwise idle node, with 4 events per thread from 8 threads up (16 events below
that). "Efficiency" is the rate divided by the thread count times the one-thread rate. It is given twice: as measured
over the event loop, and with the end-of-run tail removed, which is an estimate. At 128 threads the two are 40%
and 59%. Thread CPU time per event
includes the effect of a busier node (lower clock frequency, shared caches and memory); utilisation is thread CPU
time inside events divided by thread count times event-loop time.

### Processes x threads

| Layout | Threads in total | Events per process | Events per node-hour (event loop) | Without the end-of-run tail | First start to last exit (outer) | At production run length | CPU-s per event | Start-up and exit (s) | Peak RSS per worker (GiB) | Peak RSS, node (GiB) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 x 256 | 256 | 1024 | 10,532 | 13,396 | 8,881 | 9,172 | 37.65 | 65 | 77.83 | 78 |
| 4 x 64 | 256 | 256 | 13,083 | 16,791 | 10,670 | 12,707 | 54.77 | 42 | 21.58 | 83 |
| 16 x 16 | 256 | 64 | 13,828 | 17,080 | 11,343 | 13,733 | 55.05 | 37 | 6.96 | 100 |
| 32 x 8 | 256 | 32 | 14,316 | 17,054 | 10,810 | 14,266 | 55.89 | 36 | 4.63 | 124 |
| 64 x 4 | 256 | 16 | 14,642 | 16,866 | 11,006 | 14,616 | 56.53 | 37 | 3.60 | 171 |
| 128 x 2 | 256 | 8 | 15,415 | 17,137 | 9,957 | 15,398 | 56.48 | 42 | 2.49 | 261 |
| 32 x 4 | 128 | 32 | 13,439 | 14,988 | 10,617 | 13,396 | 30.89 | 35 | 3.58 | 93 |
| 64 x 2 | 128 | 16 | 14,111 | 15,038 | 9,697 | 14,086 | 31.12 | 36 | 2.87 | 141 |
| 128 x 1 | 128 | 8 | 14,970 | 15,021 | 9,690 | 14,954 | 31.26 | 40 | 2.24 | 235 |

![Packing](img/packing.png)

All 1,024 events are shared between the processes of a layout, so layouts with more threads in total have fewer
events per thread and a relatively longer tail. The outer column shows what these short runs delivered. The layout with the most processes leads in the loop
and is behind 16 x 16 from first start to last exit, because start-up dominates its 8-event runs. No layout other than 16 x 8 has a
long run, so none of these figures is a ledger headline. The tail-free column is the fairer comparison of the
layouts as such. In it, the layouts
that fill all 256 hardware threads with at least 4 processes all give about 17,000 events per node-hour. The
layouts on 128 threads all give about 15,000, so hyperthreading is worth 14%. Within each group the layouts differ
in memory and hardly in speed. These are estimates; only 16 x 8 has been checked against a long run.

## 5. Output

| Type | kB per event |
|---|---|
| SimCalorimeterHit | 2,634.6 |
| CaloHitContribution | 2,583.6 |
| MCParticle | 706.7 |
| SimTrackerHit | 398.8 |
| other | 2.7 |
| EventHeader | 0.2 |

Calorimeter hits and their per-particle contributions are 82% of the file. The file is the `ddsim` output, before
the ColliderML packaging step that the 1 MB budget refers to.

## 6. Reproducibility and the physics gate

| Comparison | Runs | Events compared | Events differing | Bit-identical |
|---|---|---|---|---|
| serial repeat | A_T1 vs B_T1 | 16 | 0 | yes |
| threaded repeat | C_T8 vs D_T8 | 16 | 3 | no |
| serial vs threaded | A_T1 vs C_T8 | 16 | 16 | no |
| 16 x 8 repeat 1 vs repeat 2 |  | 1024 | 672 | no |
| 16 x 8 repeat 1 vs repeat 3 |  | 1024 | 703 | no |

- One thread, fixed seed: reproducible, on the same node and across nodes and jobs.
- Threads, fixed seed: not reproducible (issue #10). The bit-identity route of the gate is therefore only usable
  with one thread per process, and all build checks here are run that way.
- Geant4 11.3.2 built from source in the image, and Geant4 plus DD4hep built from source, both reproduce the image
  build bit for bit on 16 events. The from-source path of `stack/` is a valid starting point for patches.

### What the equivalence test can resolve

Stock against stock with another seed, 1,024 events each, paired by generator event:

Verdict of the gate: inconclusive.

| Quantity | Set | Reference mean | Relative difference | 90% interval | Verdict | Resolvable margin (80% power) | Events needed for 0.1% |
|---|---|---|---|---|---|---|---|
| edep_gev:tracker | primary | 0.64718 | +0.715% | -0.302% to +1.732% | inconclusive | 1.809% | 334,991 |
| energy_gev:ECal | primary | 20.973 | +0.266% | -0.261% to +0.792% | inconclusive | 0.937% | 89,845 |
| energy_gev:HCal | primary | 7.5839 | -0.424% | -1.177% to +0.330% | inconclusive | 1.341% | 184,106 |
| n_cells:ECal | primary | 37626 | +0.428% | -0.019% to +0.876% | inconclusive | 0.796% | 64,935 |
| n_cells:HCal | primary | 21407 | -0.149% | -0.596% to +0.297% | inconclusive | 0.794% | 64,618 |
| n_hits:tracker | primary | 4237.9 | -0.134% | -0.748% to +0.481% | inconclusive | 1.093% | 122,351 |
| n_particles:MCParticles | primary | 7683.8 | +0.209% | -0.598% to +1.015% | inconclusive | 1.435% | 210,984 |

Every primary quantity is inconclusive, as it should be for a sample that cannot resolve 0.1%. The last column
is the planning number: confirming 0.1% on the calorimeter energy needs about 90,000 to 180,000 events per sample
when the two samples have independent random streams. At the long-run rate that is 6 to 13 node-hours per sample
on stock. Only primary quantities are shown; the per-collection ones are in the full tables.

## What was not checked

- Pileup 200.
- Reconstruction-level gate quantities (tracks, particle-flow objects, jets).
- The cost map and the `perf` profile agree on the picture but are different measurements: the cost map charges
  whole steps to the process that limited them, `perf` charges cycles to functions. We have not tried to reconcile
  them number by number, and there are no call graphs.
- The tail-free rate is an estimate. For 16 x 8 the long run checks it (4.6% too high); for the other layouts nothing does.
- Thread scaling was measured once per point.
- Why CPU time per event rises by a quarter to a half on a full node (clock frequency, memory bandwidth, caches):
  no hardware counters were read.
- One node type, one image, one detector.
- Every result file records the exact commit of the suite (`git_commit`). Those commits are on `main`; none is
  tagged, although the hill-climb page asks for a tagged commit.
- The long run was done once.
