# Reproducibility with threads (issue #10)

Question: why is the stock multithreaded `ddsim` not bit-reproducible with a fixed seed and
`random.enableEventSeed = True`, and what makes the random stream of an event depend only on the run seed and
the event number?

Short answer: in the DD4hep fork in `sw:pr-9` the event seeding does nothing in a multithreaded run, and the
random numbers of an event come from a seed that Geant4 attaches to a different event than the one the thread
reads from the input file. A patch to DDG4 (`stack/patches/dd4hep/0001-event-seed-per-thread.patch`) moves the
seeding to the right place and to the right engine. With it, on the tested path (one HepMC3 input file, the
golden steering of `stack/ddsim_golden.py`), 1, 8 and 16 threads per process give bit-identical events, and so do
two repeats of the 16x8 layout. Other paths are listed under "What is not covered".

## Diagnosis

Three things go wrong. The first two are enough to explain the issue's table; the third breaks the claim of
`enableEventSeed` even with one thread.

1. The event seeder never runs on a worker thread. `DDSim/Helper/Random.py` creates `Geant4EventSeed` as a
   run action of the master kernel. It registers its reseeding on the master's event-action sequence. In
   multithreaded mode every worker has its own kernel and its own event actions, built by
   `DD4hepSimulation.__setupWorker`, so the master's sequence is never called for an event. At print level 3 the
   seeder logs one line per event with one thread and none with eight (stock diagnostic below).
2. Geant4's per-event seeds are paired with the wrong input event. Without the DD4hep seeder, a worker's
   engine is reseeded by `G4WorkerRunManager::GenerateEvent` from the master's seed queue, keyed on the Geant4
   event number the master hands out. Then the shared input action (`Geant4InputAction`, run under a lock) reads
   the next event of the file and overwrites the event number with its own counter
   (`event->SetEventID(m_firstEvent + m_currentEventNumber)`). Which thread reaches the lock first decides which
   seed goes with which input event. The output is labelled with the file index, so an event keeps its number
   but gets the random stream of another event. This does not depend on what the thread did before, and it
   shows up with one event per thread.
3. Draws in generator actions use the master's engine, and come before the reseed. `Geant4Random` holds the
   engine that was current when it was built, the master thread's. Vertex smearing
   (`Geant4InteractionVertexSmear`) draws through `Geant4Random` and ROOT's `gRandom`, which DDG4 redirects to
   that same engine, so on worker threads all smearing draws come from one engine shared without a lock. Also,
   Geant4 calls the generator action before the begin-of-event action, so even with one thread the vertex of
   event N is drawn from the stream left by event N-1, and only the tracking that follows is reseeded.

What we did not find: carried-over state in the worker's engine or lazy initialisation inside the first event.
The issue's check 2 (one event per thread) was run and still gives differing events. That points at the
pairing of seeds and events. A thread's history plays no part when every thread runs one event.

### Stock diagnostic

The first 8 golden events with seed 1001, at print level 3. Job 62879709, `diag_stock` in the results.

| Run | Seeder lines | Smearing lines | Against |
|---|---|---|---|
| 1 thread | 8 | 8 | |
| 8 threads, repeat a | 0 | 8 | |
| 8 threads, repeat b | 0 | 8 | a: 6 of 8 events differ |
| 1 thread | | | 8 threads a: 8 of 8 differ |

With one event per thread the vertex shifts were the same in both repeats: each thread drew once, in the order
in which the threads left the input lock. Yet 6 of the 8 events differed. That leaves the tracking stream, which is
what point 2 predicts. In the one-thread log every "Smearing primary vertex" line comes before the "At beginEvent" line
of the same event, which is point 3.

## The fix

`stack/patches/dd4hep/0001-event-seed-per-thread.patch`, applied by `stack/build_dd4hep.sh` to the pinned
DD4hep commit. No Geant4 change is needed.

1. `Geant4EventSeed` becomes a generator action. It reseeds the engine Geant4 uses in the calling thread with
   the same hash as before, of the run seed, the run ID and the event ID: `engine->setSeed(hash, 0)`. The run
   seed is passed in as the property `InitialSeed`.
2. `DDSim` places it in every worker's generator sequence after the input readers, which set the event ID, and
   before every other generator action (smearing, boosts, guns, user plugins). The readers keep their relative
   order and so do the other actions.
3. `Geant4Random`, when it is the main instance, draws from the engine of the calling thread. In a one-thread run
   that is the same engine as before.

On the tested path the seed of an event is a function of (run seed, run ID, position in the input file) only. The Geant4 seed
queue is still filled and still applied by the worker run manager, and then overwritten by the seeder before any
random number is drawn.

The engine routing of point 3 changes whether or not event seeding is on: with `enableEventSeed = False`,
draws in generator actions on a worker now come from that worker's engine instead of the master's. Those runs stay
irreproducible with threads (point 2 is untouched), but their output changes too.

The patch changes one-thread output as well: the vertex shift of event N now comes from event N's own stream.
Fingerprints made with the stock build, for example the one-thread build checks of `bench/jobs/check_build.sh`,
are not a reference for the patched build.

## Evidence

Job 62879709, roles `layouts:stock` and `layouts:patched` of `bench/jobs/reproducibility_job.sh`. Results in
`results/issue10-2026-12-08/62879709/` (`bitwise_layouts_*.json` holds every comparison and the job id of every
run).

The sample is the first 256 golden events, cut into 16 slices of 16 events as the throughput layouts do it. Worker
w reads slice w and runs with seed 1001 + w in every layout, so the same worker gets the same events and the same
seed whatever the thread count. `bench/gate/layouts.py` merges the 16 worker fingerprints of a layout and compares
two layouts event by event, over all 37 stored collections. A second sample stresses the threads harder: one
process with the first 64 golden events, on one thread and on eight, so each thread runs eight events.

| Comparison | Events | Stock: events that differ | Patched: events that differ |
|---|---|---|---|
| 16x1 against 16x8 | 256 | 256 | 0 |
| 16x8 against 16x8, repeated | 256 | 98 | 0 |
| 16x1 against 16x16 | 256 | 256 | 0 |
| 16x8 against 16x16 | 256 | 222 | 0 |
| 1x1 against 1x8, 64 events | 64 | 64 | 0 |

The patched build gives the same 256 events, bit for bit, whatever the number of threads per process. Two repeats
of the 16x8 layout agree too. As a check that the comparison can fail, the patched and stock 16x1 layouts differ in
all 256 events, as expected from the change to the one-thread stream. A smoke test before these runs, one process
on the first 16 events with eight threads twice and one thread once (`smoke_patched/`), was also identical.

The 16x8 rates of these short layouts are not throughput results: with 2 events per thread the start-up dominates.

## Throughput cost

The 16x8 long-run layout of the baseline: 16 processes of 8 threads, each with the same 1,024 events and its own
seed. Stock ran on one node and patched on another, started within a minute of each other in job 62879709.

| | Stock | Patched | Patched / stock |
|---|---|---|---|
| Outer events per node-hour | 14,077 | 14,000 | 0.995 |
| In-loop (steady) events per node-hour | 14,475 | 14,408 | 0.995 |
| Long-run events per node-hour (tail left out) | 14,926 | 14,843 | 0.994 |
| CPU seconds per event in the loop | 30.81 | 30.98 | 1.005 |
| Peak node memory, GB | 91.5 | 91.5 | |

No cost of the fix is resolved at this precision. The patched run is 0.5% slower, and one run per build on
different nodes cannot resolve a 0.5% difference. The two builds ran on different nodes
and simulated different random streams. The same stock layout on another node, in the baseline job 62876519, ran
0.7% slower in the loop than today's stock run. The fix adds one hash and one reseed per event, against about 31
CPU seconds of simulation. The patched DD4hep was loaded from the shared file system and the stock one from the image; that
can only move start-up, which the outer rate includes.

The result JSON of these two runs was lost: `bench.py` wrote it inside the container to a result directory that
was not mounted (fixed in `bench/jobs/reproducibility_role.sh`). The outer and in-loop rates above are the lines
`bench.py` printed (`role_longrun_*.log`). The long-run rate and the CPU per event are recomputed with the
formulas of `bench.py` from the per-worker plugin files, which were on scratch
(`throughput_16x8_longrun_recovered.json`, `plugin_files_longrun.tar.gz`). The recomputed in-loop rates match the
printed ones to the last digit.

## Upstream

All three faults sit in DDG4 code that the fork shares with upstream DD4hep: `Geant4EventSeed`, `Geant4Random`
and the order of the generator actions in `DDSim`. Point 3 should affect upstream single-threaded runs too, since
the vertex smearing of an event is drawn before its event seed is set; `skipNEvents` would then not reproduce the
vertices of a full run. We read that from the code and did not run it. Points 1 and 2 need the multithreaded `ddsim`, which
the fork merged from `wdconinc/ddsim-mt`; we have not checked how upstream master sets up its workers today.

So the fix belongs upstream, after a rebase onto upstream DD4hep and a decision on the interface. The patch turns
`Geant4EventSeed` from a run action into a generator action, which breaks any steering that creates it with
`DDG4.RunAction`. Nothing has been sent upstream.

## What is not covered

The stages after Geant4 need their events in a fixed order as well: see [event order](event_order.md).

The guarantee above was tested on one path: a single HepMC3 input file with the golden steering. These paths were
not run:

- Several input files in one run (overlay). Each shared reader is locked on its own, so with threads the readers
  of one event can pick up events from different positions in their files. The seed follows the event ID the last
  reader sets, so the same seed can go with different input mixtures.
- Particle guns and user input plugins. They run after the seeder, so draws through Geant4's engine or
  `Geant4Random` are covered. A plugin that uses another random generator, or that changes the event ID, is not.
- `skipNEvents`. The reader's offset enters the event ID and so the seed, but a skipped run was never compared with
  the same events of a full run.
- Geant4 draws before the generator reseed. Draws after it and before begin-of-event are covered. Anything drawn
  earlier in the event with an effect that lasts into the event would escape the per-event seed; none showed up in
  the comparisons, which is the only check we have.
- Runs without `enableEventSeed`: still irreproducible with threads (point 2), and their output changes because of
  the engine routing (see the fix).
- Every one-thread output file holds each event twice, in the stock build as in the patched one (the
  `duplicate entries` of `bitwise.py`). The two copies are identical and the comparisons use the first. The cause is
  in DD4hep (WP2, December 11): DDSim sets `NumberOfThreads = 1` for a sequential run, and DD4hep counts any number above
  0 as multithreaded. The EDM4hep writer is then made as a shared action. This puts the writer in the event sequence
  once directly and once inside its shared wrapper, and in a sequential run both are the same sequence. Upstream
  DD4hep fixed it in `setupEDM4hepOutput` (commit f145e7d8, August 2026), which our DD4hep predates. Plain `ddsim` with a
  muon gun shows it too. Without that line in DDSim the file holds each event once, equal to the first copy.
- Thread-local caches in Geant4 physics models that persist across events would show up as differences. None did,
  on the events listed above.
