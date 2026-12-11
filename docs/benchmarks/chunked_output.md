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
- The frames `runs` and `meta` are written at the end of the run, as today, into the last chunk only. The writer prints
  `G5_CHUNK closed file=<name> events=<n>` after each close.
- Seeds don't change. The run is the same, and the seed of an event comes from its index in the input of its process and the run number.
- `ddsim_golden.py --events-per-file N` sets the property. `bench.py` counts the events of all chunks of a worker, and its summary checks
  the count against the events asked for.
- A closed chunk is checked after the pool with `bench/gate/readable_events.py`, in the kill test while the process still runs.

Nothing changes in Geant4 or in the event loop. Downstream, a run of the production would have several Geant4 files where it has one today.

## Tests

1. Identity: the official layout on the DD4hep with a seed per event, on the events of `1004.hepmc`, with chunks of 128 events, against
   the same pool without chunks. Every event must be bit-identical, compared by event number (`bench/gate/by_event_number.py`), and every event must be in
   exactly one chunk.
2. Kill: one process of 16 threads with 512 events and chunks of 64 is killed with `SIGKILL` after it has closed at least three chunks.
   Every closed chunk must read back with all its events, and the events must be identical to those of the identity run.
3. Pools: two nodes in opposite order, 32,768 events per node each way. One arm is today's official layout, two pools of 1,024 events per
   process one after the other. The other is one pool of 2,048 events per process with chunks of 512.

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
