# Reproducibility with threads (issue #10)

Question: why is the stock multithreaded `ddsim` not bit-reproducible with a fixed seed and
`random.enableEventSeed = True`, and what makes the random stream of an event depend only on the run seed and
the event number?

Short answer: in the DD4hep fork in `sw:pr-9` the event seeding does nothing in a multithreaded run, and the
random numbers of an event come from a seed that Geant4 attaches to a different event than the one the thread
reads from the input file. A patch to DDG4 (`stack/patches/dd4hep/0001-event-seed-per-thread.patch`) moves the
seeding to the right place and to the right engine. With it, 1, 8 and 16 threads per process give bit-identical
events, and so do two repeats of the 16x8 layout.

## Diagnosis

Three things go wrong. The first two are enough to explain the issue's table; the third breaks the claim of
`enableEventSeed` even with one thread.

1. **The event seeder never runs on a worker thread.** `DDSim/Helper/Random.py` creates `Geant4EventSeed` as a
   run action of the master kernel. It registers its reseeding on the master's event-action sequence. In
   multithreaded mode every worker has its own kernel and its own event actions, built by
   `DD4hepSimulation.__setupWorker`, so the master's sequence is never called for an event. At print level 3 the
   seeder logs one line per event with one thread and none with eight (stock diagnostic below).
2. **Geant4's per-event seeds are paired with the wrong input event.** Without the DD4hep seeder, a worker's
   engine is reseeded by `G4WorkerRunManager::GenerateEvent` from the master's seed queue, keyed on the Geant4
   event number the master hands out. Then the shared input action (`Geant4InputAction`, run under a lock) reads
   the next event of the file and overwrites the event number with its own counter
   (`event->SetEventID(m_firstEvent + m_currentEventNumber)`). Which thread reaches the lock first decides which
   seed goes with which input event. The output is labelled with the file index, so an event keeps its number
   but gets the random stream of another event. This does not depend on what the thread did before, and it
   shows up with one event per thread.
3. **Draws in generator actions use the master's engine, and come before the reseed.** `Geant4Random` holds the
   engine that was current when it was built, the master thread's. Vertex smearing
   (`Geant4InteractionVertexSmear`) draws through `Geant4Random` and ROOT's `gRandom`, which DDG4 redirects to
   that same engine, so on worker threads all smearing draws come from one engine shared without a lock. Also,
   Geant4 calls the generator action before the begin-of-event action, so even with one thread the vertex of
   event N is drawn from the stream left by event N-1, and only the tracking that follows is reseeded.

What we did not find: carried-over state in the worker's engine or lazy initialisation inside the first event.
The issue's check 2 (one event per thread) was run and still gives differing events, which points at the
pairing of seeds and events, not at the history of a thread.

### Stock diagnostic

8 golden events, seed 1001, print level 3, job 62879709 (`runs`: `diag_stock`).

| Run | Seeder lines | Smearing lines | Against |
|---|---|---|---|
| 1 thread | 8 | 8 | |
| 8 threads, repeat a | 0 | 8 | |
| 8 threads, repeat b | 0 | 8 | a: 6 of 8 events differ |
| 1 thread | | | 8 threads a: 8 of 8 differ |

With 8 events on 8 threads the vertex shifts were the same in both repeats (each thread drew once, in the order
in which threads left the input lock), yet 6 of 8 events differed. That leaves the tracking stream, which is what
point 2 predicts. In the one-thread log every "Smearing primary vertex" line comes before the "At beginEvent" line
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

The seed of an event is now a function of (run seed, run ID, position in the input file) only. The Geant4 seed
queue is still filled and still applied by the worker run manager, and then overwritten by the seeder before any
random number is drawn.

The patch changes one-thread output as well: the vertex shift of event N now comes from event N's own stream.
Fingerprints made with the stock build, for example the one-thread build checks of `bench/jobs/check_build.sh`,
are not a reference for the patched build.

## Evidence

Job 62879709, `bench/jobs/reproducibility_job.sh`, results in `results/issue10-62879709/`.

LAYOUT_TABLE

## Throughput cost

THROUGHPUT_TABLE

## Upstream

All three faults are in DDG4 code that the fork shares with upstream DD4hep: `Geant4EventSeed`, `Geant4Random`
and the order of the generator actions in `DDSim`. Point 3 affects upstream single-threaded runs too: the
vertex smearing of an event is not covered by its event seed, so `skipNEvents` does not reproduce the vertices of
a full run. Points 1 and 2 need the multithreaded `ddsim`, which the fork took from a branch
(`wdconinc/ddsim-mt`). So the fix belongs upstream, after a rebase onto upstream DD4hep and a decision on the
interface: the patch turns `Geant4EventSeed` from a run action into a generator action, which breaks any
steering that creates it with `DDG4.RunAction`. Nothing has been sent upstream.

## What is not covered

- Several input files in one run (pileup overlay). Each shared reader takes its own lock, so with threads the
  readers of one event can still pick up events from different positions in their files. The seeding is right
  for the event ID the last reader sets; the mix of input events is not fixed by this patch.
- Particle guns and user input plugins: placed after the seeder, so their draws are covered, but no run with them
  was compared.
- Without `enableEventSeed` nothing changes, and multithreaded runs stay irreproducible (point 2).
- Geant4 itself was trusted beyond what the comparisons test: thread-local caches in physics models that persist
  across events would show up as differences, and none did, on the events listed above.
