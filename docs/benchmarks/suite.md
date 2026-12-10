# The benchmark suite

Everything in `bench/` runs inside the pinned image (see [the software stack](../stack/index.md)) and writes JSON.
Every result file carries the Slurm job id, the git commit, the image digest and the host. One command gives one
measurement.

## Set-up

```bash
export G5_G4DATA=/path/to/g4data                 # Geant4 datasets
export G5_PLUGIN_PATH=/path/to/plugin            # where the benchmark plugin is installed
export G5_PYDEPS=/path/to/pydeps                 # uproot, awkward, matplotlib (analysis tools only)
stack/run_in_image.sh bench/plugin/build.sh $G5_PLUGIN_PATH
stack/run_in_image.sh python3 -m pip install --target $G5_PYDEPS -r stack/requirements-analysis.txt
```

`BENCH` below stands for `stack/run_in_image.sh python3 bench/bench.py`, and `GOLDEN` for the golden input file.

## The measurements

| # | Question | Command | Main numbers in the result |
|---|---|---|---|
| a | Full-node throughput | `BENCH throughput --input GOLDEN --result r.json --procs 16 --threads 8 --events-per-proc 64` | `events_per_node_hour_steady`, `events_per_node_hour_outer`, `cpu_s_per_event_loop` |
| a | CPU seconds per event on one thread | `BENCH single-thread --input GOLDEN --result r.json --events 32` | `cpu_s_per_event`, one row per event |
| b | Peak memory per worker and per node | `BENCH memory --input GOLDEN --result r.json` | `max_worker_peak_rss_mb`, `peak_sum_worker_rss_gb`, a time series |
| c | Cost map: steps and time by volume, particle, process | `BENCH costmap --input GOLDEN --result r.json --procs 16 --events-per-proc 8` | `costmap.by_subdetector`, `by_particle`, `by_process`, `top_joint`, `profiler_overhead` |
| c | Function-level profile | `bench/perf_profile.sh <result dir> 8 2` (on the host) | `perf.json`: share by category and by class |
| d | Thread scaling, 1 to 256 | `BENCH thread-scaling --input GOLDEN --result r.json` | events per hour, CPU per event and utilisation per thread count |
| d | Process x thread packing | `BENCH packing --input GOLDEN --result r.json --layouts 16x16,32x8,128x2` | throughput and memory per layout |
| d | Time against primaries, secondaries, steps, hits | `python3 bench/report.py` on the cost map and output files | fits in the baseline report |
| e | Output bytes per event by collection | `stack/run_in_image.sh python3 bench/output_size.py run/*/edm4hep.root --result r.json` | `by_collection` |
| f | Bit identity of two runs | `... python3 bench/gate/bitwise.py compare ref.root cand.root` | `identical`, differing events by collection |
| f | Statistical equivalence | `... python3 bench/gate/equivalence.py report --reference a.json --candidate b.json --paired` | verdict and power per quantity |
| | Single particles | `BENCH single-particle --result r.json` | CPU per event and per GeV, cost map per point |
| | Geometry only | `BENCH geantino --result r.json` | steps and time per geantino, neutral and charged |
| | Are fixed seeds reproducible | `BENCH reproducibility --input GOLDEN --result r.json --events 16 --threads 8` | three bit comparisons |
| | Call tree, step phases by particle and subdetector, hardware counters, allocations | `bench/jobs/telemetry_job.sh` (three nodes), then `bench/telemetry/assemble.py` | `telemetry.json` (schema `geant5-telemetry/1`), see [telemetry](telemetry.md) |
| | Event generation | `bench/generation/gen_ttbar_release1.sh <process tarball> <work dir> r.json` (on the host) | node-ms and CPU seconds per generated event |

The baseline job, `bench/jobs/baseline_job.sh`, runs the `bench.py` measurements on four nodes in about an hour.
`bench/jobs/followup_job.sh` runs the rest, one role per node: `profile` (the `perf` profile, then Geant4 and
DD4hep from source, each checked for bit identity with `bench/jobs/check_build.sh`), `generation`, `longrun` (the
production layout with 1,024 events per process) and `crosscheck`. `bench/jobs/env_perlmutter.sh` holds the site
paths; a different site needs its own copy of that file and nothing else.

`bench/report.py <result dirs> --out <dir>` turns the result files into the tables and plots of the baseline page.

## Definitions

Throughput is measured with all workers of a layout started together on one node.

- *Steady* events per node-hour: the sum over workers of events divided by event-loop time. The event loop runs from
  the start of the first event to the end of the last one in that process. This is the figure for long production
  runs, where start-up is negligible.
- *Outer* events per node-hour: all events divided by the time from the first process start to the last process
  exit. On a long run (at least 1,024 events per worker) this is the ledger headline, because it is what a
  production run delivers. In a short benchmark run it is dominated by start-up (36 s per process here).
- *At production run length*: the steady rate with one measured start-up charged per 1,280 events, which is the
  ColliderML run length.
- *CPU seconds per event*: process CPU time over the event loop divided by events (`cpu_s_per_event_loop`). The
  per-event records also give the thread CPU time inside the event action alone, which leaves out reading the
  input and writing the output.
- Memory is in binary units. The result fields named `..._mb` and `..._gb` hold MiB and GiB (2^20 and 2^30
  bytes); the documentation and the ledger say GiB.
- *Peak RSS per worker*: `ru_maxrss` of the worker process. *Per node*: the largest sum of worker RSS seen by a
  one-second sampler, and next to it the largest drop in `MemAvailable`.

By default (`--pin auto`) each worker of `throughput`, `memory` and `packing` has its own cores if the layout has several workers, uses every hardware
thread of the node and gives whole cores to each worker. Other layouts are not pinned. `--pin none` and `--pin compact` set it by hand ([pinning](thread_waits.md#the-default)). Results from before
2026-12-10 without `--pin` were not pinned.

Worker `w` of a layout gets its own input file, cut from the golden file, and runs with seed `seed + w`. Geant4
numbers the events of each process from zero. If the event seed follows from the run seed and that number, one
seed for all workers would give every worker the same random streams; separate seeds rule that out. (The cut
replaces `skipNEvents`, which fails on the golden file, issue #6.)

Three rates are reported. The event-loop rate is measured, but in a short run it includes the idle tail at the
end, when threads run out of events one after the other. `events_per_node_hour_long_run` leaves the tail out: it
is threads times events divided by thread time, over the events that are not the first of their thread, where
thread time runs from the end of the thread's previous event to the end of this one. It includes input, output and
waiting. The baseline report checks it against one long run.

## The benchmark plugin

`bench/plugin` is a DDG4 plugin with four actions (`G5BenchEventAction`, `G5BenchTrackAction`, `G5BenchStepAction`,
`G5BenchRunAction`). The event action records wall time, thread CPU time, primaries, tracks, steps and memory for
every event. It costs nothing per step and is attached to every benchmark run.

The stepping action builds the cost map. For every step it reads the time-stamp counter on entry and on return and
charges the time since the previous return to the current step. That interval holds what Geant4 did for the step:
physics, navigation, field propagation, the sensitive detector and, for the first step of a track, the set-up of
the track. The profiler's own work is outside the interval. Each step is filed under four keys:

- the region: the daughter volume of the world that contains the step, the material, and whether the volume is
  sensitive. `bench/costmap.py` reduces the volume name to a subdetector name.
- the particle type (nuclei heavier than helium are grouped as `ion`),
- the process that limited the step,
- the decade of kinetic energy before the step.

What the stepping action cannot see is reported once per run: the share of the event outside stepping (event
set-up and the end-of-event work of the truth handler) and the share between events (input and output).

The profiler slows the run. The `costmap` command runs the same events with and without the stepping action and
reports the ratio as `profiler_overhead`. Time shares in a cost map are shares of profiled time.

The plugin library is loaded in the main thread by `stack/ddsim_golden.py`. If the first load is left to the worker
threads, a multithreaded run can hang before its first event; we saw this three times in three attempts.

## The function-level profile

`bench/perf_profile.sh` samples user-space cycles with Linux `perf` on the host. The libraries live in the image, so
the script copies the shared objects the process had mapped to a directory and resolves symbols against it
(`perf report --symfs`). The report is cut to the event loop with two time stamps from the plugin.
`bench/perf_classify.py` then files every symbol under navigation, solids, field propagation, transportation, EM
physics, hadronic physics, the stepping kernel, hits, output and so on. A Geant4 class is placed by the directory of
its header in the Geant4 source tree, so there is no hand-written class list. The profile is self time. The image
is built without frame pointers, so this profile has no call graph. The call graph comes from Geant4 and DD4hep
rebuilt with frame pointers ([telemetry](telemetry.md)).

## The physics gate

`bench/gate/bitwise.py` computes one SHA-256 per event and collection over the raw bytes of every stored field and
compares two runs event by event. Events are matched by event number, so thread scheduling does not matter. The
only field left out is the wall-clock time stamp in the event header. A fingerprint is a small JSON file and can
stand in for the run it came from, which is how references are kept.

`bench/gate/equivalence.py` is for changes that cannot be bit-identical. For each gate quantity (hits, cells,
deposits, particles and summed energies, per collection and per calorimeter) it estimates the relative difference of
the means and tests it against a margin of 0.1% with two one-sided tests at 5%. A quantity is *equivalent* when its
90% interval is inside the margin, *different* when it is beyond the margin at 5% after a Bonferroni correction for
the number of quantities, and *inconclusive* otherwise. The verdict of the gate uses seven primary quantities:
particles, tracker hits and tracker energy, and cells and energy in the ECal and in the HCal. It passes only if
every one of them is equivalent. The per-collection quantities are listed as secondary. The report states the power in two columns: the smallest margin the
sample could have confirmed with 80% probability, and the number of events needed to confirm 0.1%. With `--paired`
the two samples are matched event by event, which removes the spread of the generator.

These quantities are simulation-level. The handbook's gate asks for downstream quantities (tracks, particle-flow
objects, jets), which need the reconstruction chain. That part of the gate is not built yet.

## What is not covered

- Pileup 200. The suite takes any HepMC3 input, but no pileup run is part of the baseline.
- Reconstruction-level gate quantities.
