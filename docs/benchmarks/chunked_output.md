# Workers that write their events in closed chunks

WP2, started on 2026-12-11. Idea 2 of the Astra 6.3 list, approved by Daniel on 2026-12-11. Design for review: nothing is built yet.

## Why

A process of the official run simulates 1,024 events and writes one EDM4hep file. Three costs come once per process, in node-ms per event of
the official run:

| Cost per process | Node-ms per event |
|---|---|
| start-up and exit | 2.0 |
| wait for the last process of the node | 1.1 |
| idle threads at the end of the event loop | 0.7 |

A process with more events pays them less often. With 2,048 events per process the same build took 86.4 against 87.6
([single events](single_events.md#2048-events-per-process)). But a longer process puts more events at risk. The podio reader refuses the file of a killed process, because podio writes its table
`podio_metadata` only when it closes the file. ROOT could still recover part of the events
([retrained profile](retrained_profile.md#a-process-that-is-killed)).

## Design

One process builds the geometry and the physics tables once and runs one Geant4 run, as today. The EDM4hep writer starts a new file after
every N events it has written, and closes the full one at once.

- The change is a DD4hep patch to `Geant4Output2EDM4hep` (`stack/patches/dd4hep/`), with a new property `EventsPerFile` (0: one file, as
  today). In `commit()`, after the event is written and under the lock the writer already holds, the count of the file goes up by one. At N
  the writer writes the frame `metadata` with the cell ID encodings, calls `finish()`, and opens `<output>.chunk<k>.root` for the next events.
  The functions that write these frames take the same lock, so the patch calls their bodies without locking again.
- A chunk holds the next N events that finish, in the order of their end. With 16 threads these are not N consecutive input events. Each
  event keeps its event number, so a chunk can be matched to its input.
- The frames `runs` and `meta` are written at the end of the run, as today, into the last chunk only (changed after the review: every
  chunk gets them). The writer prints
  `G5_CHUNK closed file=<name> events=<n>` after each close.
- Seeds don't change. The run is the same, and the seed of an event comes from its index in the input of its process and the run number.
- `ddsim_golden.py --events-per-file N` sets the property. `bench.py` counts the events of all chunks of a worker, and its summary checks
  the count against the events asked for.
- A closed chunk is checked after the pool with `bench/gate/readable_events.py`, in the kill test while the process still runs.

Nothing changes in Geant4 or in the event loop. Downstream, a run of the production would have several Geant4 files where it has one today.

## Tests

1. Identity: the official layout on the DD4hep with a seed per event, on 1,024 events of `1004.hepmc`, with chunks of 10 events, against
   the same pool without chunks. Each process has 64 events, so its last chunk holds 4. Every event must be bit-identical, compared by event number (`bench/gate/by_event_number.py`), and every event must be in
   exactly one chunk.
2. Kill: one process of 16 threads with 512 events and chunks of 64 is killed with `SIGKILL` after it has closed at least three chunks.
   Every closed chunk must read back with all its events, and the events must be identical to those of a run of the same process that
   isn't killed. The seed of an event depends on its place in the input of its process, so the identity run can't serve as reference.
3. Pools: two nodes in opposite order, 32,768 events per node each way. One arm is today's official layout, two pools of 1,024 events per
   process one after the other. The other is one pool of 2,048 events per process with chunks of 512. A third arm has 2,048 events per
   process on the same DD4hep without chunks. The chunks are checked after their pool, outside the timed part.

## Prediction

| Node-ms per event, chunked against two official pools | Predicted |
|---|---|
| start-up and exit | -1.0 |
| wait for the last process | -0.4 |
| idle at the end | -0.3 |
| chunks: closing and opening files | +0.0 to +0.1 |
| total | -1.6, from -0.8 to -2.2 |

The total follows the pool with 2,048 events per process, which was 1.2 below the official run on one node, and the one-node difference of
idle and wait between the two.

## Rules

1. The identity and the kill test come first. If either fails, no pool runs.
2. The chunked arm is adopted only if it saves at least 1 node-ms per event on both nodes.
3. The cost: one DD4hep build with the existing profile of the official build, and about 4.5 node-hours of the 6 granted, in the regular
   queue.

## Changes after the design review

Astra (gpt-6.3-astra) reviewed the design on 2026-12-11 before anything was built
(`reviews/wp2/build/astra_v_review.txt` in the work area). The prediction and the adoption rule above stay as they were. The design changes:

1. Locking and the end of the run. The writer's mutex isn't recursive, so the patch adds functions that write the frames with the lock held.
   Threads reach the end of the run at different times, while others still write events. Only the last thread to end its run closes the last
   chunk, as today with `m_fileUseCount`, which the rotation leaves alone. The next chunk is opened only when an event arrives for it, so no
   empty chunk is left at the end.
2. Every chunk stands alone. It gets the frame `metadata` with all cell ID encodings, and the frames `runs` and `meta`. Their content is
   built when the first thread starts its run, and written into every chunk before it is closed. Today's files have no frame `runs` at
   all, so this adds one. `bench/gate/chunk_check.py` requires a cell ID encoding for every hit collection in every chunk. A test of one
   chunk from the middle of a run in the digitisation of the chain is still to be set up.
3. Order of events downstream. A chunk holds events in the order they finish, so its events aren't consecutive and a lost chunk leaves gaps.
   The digitisation of ACTS draws its random numbers by the position of an event in its file ([event order](event_order.md)). So production
   would have to merge the chunks in event order before the digitisation, or rerun lost events by event number. This study measures
   the time in Geant4 and the cost of the closing; it doesn't change production.
4. Stronger tests:
   - Identity: both arms read the same input slices, so `by_event_number.py` compares every event, without `--events-per-file`. The counts
     must be exact, with no event twice. A chunk size that doesn't divide the events leaves a partial last chunk, and the test uses one.
   - Kill: two kills, one while events are written and one inside the rotation. For the second, a test setting
     (`G5_CHUNK_TEST_PAUSE_S`, off by default) makes the writer wait after the third closed chunk, before the next is opened. Every closed chunk is
     compared with the fingerprints of the identity reference and must hold the cell ID encodings. `readable_events.py` reads only a few
     events and no metadata, so these checks are new.
   - The pools get a third arm, 2,048 events per process without chunks, to show the cost of the rotation by itself.

With three arms per node the budget is about 5.6 of the 6 node-hours.
