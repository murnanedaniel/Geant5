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
- `ddsim_golden.py --events-per-file N` sets the property. `bench.py` counts the files and bytes of all chunks of a worker; its check of
  the events asked for uses the event counts of the plugin, as for one file. The events in the chunks are counted by
  `bench/gate/chunk_check.py` after the pool (changed after the review: the design had `bench/gate/readable_events.py` here).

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

## Results

### Identity and kill tests

Job 63040204 built the DD4hep with the patch, on the Geant4 of the build trained with the drop and with its stored profile. The same objects
lack a profile as in that build.

| Test | Result |
|---|---|
| identity, 1,024 events, chunks of 10 | all 37 event collections bit-identical to the pool without chunks, every event compared, no event twice |
| chunks of the identity run | 7 closed chunks in each of the 16 processes, the last with 4 events |
| kill while events are written | 3 closed chunks, 192 events, all identical to the run that wasn't killed |
| kill inside the rotation | 3 closed chunks, 192 events, all identical to the run that wasn't killed |

`bench/gate/bitwise.py` compares the event collections, without the generic parameters and time stamps of a frame. Podio reads every closed
chunk by itself, and every chunk has a cell ID encoding for each of its hit collections and a frame `runs`. `chunk_check.py` tests that the
encodings and the frame are there. Their values and the frame `meta` are left unchecked. Whether the later stages read a chunk by itself isn't tested;
the chain check below reads the chunks merged. In the job the comparison of the killed runs
ran inside the image without its script, so it compared nothing. It was rerun on the stored fingerprints after the job
(`bench/gate/closed_chunks_compare.py`), and the job script now runs it outside the image.

### Pools

Jobs 63058764 and 63058765, two nodes, the arms in opposite order. All chunk files of the pools passed `bench/gate/chunk_check.py`, and the batch check
found single events in all eight pools.

| Node-ms per event, first / second node | official, two pools of 1,024 | chunks of 512, 2,048 | 2,048 without chunks |
|---|---|---|---|
| node | 82.5 / 82.6 | 81.0 / 81.5 | 81.4 / 81.6 |
| work in the loop | 79.2 / 79.5 | 79.2 / 79.7 | 79.4 / 79.8 |
| idle at the end of the loop | 0.7 / 0.7 | 0.3 / 0.3 | 0.3 / 0.3 |
| start-up and exit | 2.1 / 2.0 | 1.0 / 1.0 | 1.0 / 1.0 |
| wait for the last process | 0.6 / 0.4 | 0.5 / 0.4 | 0.6 / 0.5 |
| chunks against official | | -1.5 / -1.1 | |
| chunks against 2,048 without chunks | | -0.3 / -0.1 | |

| Node-ms per event, chunks against official | Predicted | First node | Second node |
|---|---|---|---|
| start-up and exit | -1.0 | -1.0 | -1.0 |
| wait for the last process | -0.4 | -0.1 | 0.0 |
| idle at the end | -0.3 | -0.4 | -0.3 |
| work in the loop | | 0.0 | +0.3 |
| total | -1.6, from -0.8 to -2.2 | -1.5 | -1.1 |

The saving is at least 1 node-ms per event on both nodes, so rule 2 is met, by a small margin on the second node: the margin there is
smaller than the spread of the two official pools of that node, and the chunked arm ran once per node. A repeat would be needed
before the threshold is relied on for production. There the work in the loop
was 0.3 node-ms higher with chunks. The two official pools of one node differ by up to 0.2 node-ms. Closing and
opening the files cost nothing that the pools can resolve: the arm with chunks was slightly faster than the one without. The saving comes from
paying start-up and exit once per 2,048 events and from the idle threads at the end, and the wait for the last process didn't change.

What is still open before production could use chunks: a chunk from the middle of a run through the digitisation of the chain, and the merge
of the chunks in event order for the digitisation (point 3 of the review changes). The budget used is about 5.0 node-hours of the 6.

### Build tree and compiler profile

A plugin built outside the tree that trained the profile lost the profile in its hottest functions (job 63066576). The chunk DD4hep was
built in the trained tree. Its source and build directories are the same paths as those of the official build
(`/tmp/g5src/bo-pgo3-dd4hep`, `/tmp/g5build/bo-pgo3-dd4hep`), with the stored profile of that build unpacked into the build directory.
Compared with the official build of job 63025169:

| Build log | Official DD4hep | Chunk DD4hep (jobs 63040204, 63066290) |
|---|---|---|
| objects without a profile | 129 | the same 129 objects |
| functions with a profile mismatch | none | 47 warnings, all in `Geant4Output2EDM4hep.cpp`, the file of the patch |

The Geant4 libraries and the plugin are the same files in both arms. So only the writer, which the patch changes, lost its
profile, and the hot functions of the event loop kept theirs. The DD4hep with a seed per event, used only in the identity tests,
has further mismatches in `Geant4Random.cpp` and `Geant4EventSeed.cpp`, as the official build with a seed per event has.

## Changes after the review of the results

Astra (gpt-6.3-astra) reviewed the results and the patch on 2026-12-12 (`reviews/wp2/build/astra_w_review.txt` in the work area). It found one
blocking fault. The name of the chunks and the frames `runs` and `meta` were kept from the first run of a process and never reset, so a
second run in the same process would have written the frames of the first. DDSim starts one run per process, so no test here was
affected. The patch now resets them when the first thread starts a run; with the same file name the chunk numbers go on, so no chunk of
an earlier run is overwritten. The frames are built again by the thread whose context has the run, if the first thread didn't have it.
`bench/gate/chunk_runs_test.py` runs two runs in one process, in one file name and with `FilesByRun`. The kill test now takes the list
of closed chunks after the kill.

## Chain check (design)

The ledger takes the saving only if the chunks give the same published tables as the official run. One job on one node:

1. Geant4 on the 1,280 events of `1024.hepmc` in today's layout, once with the official build and once with the patch and chunks of 32.
   Every process then writes 3 chunks. Seeds as in the identity test.
2. The chunks of each process are merged in the order of their event numbers (`bench/chain/unique_events.py`, which stops unless the
   numbers are consecutive and each is there once). The merged files are compared with the official ones by event number.
3. Both go through the chain after Geant4 (`bench/jobs/order_chain.sh`): every file in event order, then tracking, Pandora, tables and
   packaging with the same configuration and seeds.
4. The published tables must be byte-identical, and `bench/window/table_diff.py` must find every column of every event the same.

| Prediction | |
|---|---|
| merged chunks against the official files | bit-identical in all 1,280 events |
| published tables | byte-identical, every column of every event the same |
| cost | about 30 minutes on one node, 0.5 node-hours |

The run frames that the chunks add aren't read by any stage that makes a published table. The same job rebuilds the DD4hep with the
corrected patch and runs the test of two runs first.

## Chain check (result)

Job 63066951 ran the design above. The first two tries stopped on faults of the job script (63066290, at a test of two runs that DDSim can't
start that way; 63066616, at a wait for the merges), before the chain ran.

| Check | Result |
|---|---|
| chunks of 32 in 16 processes of 80 events | every chunk good (`chunk_check.py`) |
| merged chunks against the official files, by event number | bit-identical in all 1,280 events |
| published tables | 10 of 10 byte-identical |
| every column of every event (`table_diff.py`) | 198 columns, the same in all 1,280 events |
| other Parquet files of the chain | 130 of 170 byte-identical. The other 40, five tables of eight runs, have equal content in every column |
| ROOT files of the chain | the event collections are equal; frame parameters differ |

The verdict of `order_chain.sh` fails, because its allow list was written for a check of hit order and doesn't allow these
parameters. The differing items are the time stamp of the event header, which it allows, and frame parameters in the three files that carry
the Geant4 frames through the chain: the string parameters of the events, and the frames `runs`, `meta` and `metadata`. The official
file has one frame `metadata` per thread, the merged chunks one. Job 63067870 ran the chain again on 256 events with chunks of 6 and printed the frame parameters of both arms
(`bench/gate/frame_params_diff.py`, run 0). The published tables were again byte-identical, with every column the same.

| Frame | Official file | Merged chunks |
|---|---|---|
| events | parameters equal but `G5_options`, which records the options of the steering and in the chunk arm also `"events_per_file": 6` | |
| `metadata` | 16 frames, one per thread | 1 frame, equal to the first of the official file |
| `runs`, `meta` | none | 1 each, added by the patch |

So the only event parameter that differs is the record of the option that makes the chunks. The frames that differ aren't read by any
stage that makes a published table. A production with chunks would see the same differences, so the allow list of a production gate
would have to take `G5_options` and the frames `runs`, `meta` and `metadata`.

### Test of two runs

Job 63068424 ran `bench/gate/chunk_runs_test.py` on the corrected build: a muon gun on two threads, two runs through a macro, and
chunks of three events. Both ddsim runs ended without error. The check in the job crashed in the test itself, which read a collection of a frame
that Python had already freed. The files were kept in the result directory, and the corrected check read them after the job
(`results/chunked-output-2026-12-11/63068424/check_after_job.txt`):

| Mode | Chunks | Events | Run of the events and of the frame `runs` |
|---|---|---|---|
| one file name | `chunk0000`, `chunk0001` | 3, 2 | run 0 |
| | `chunk0002`, `chunk0003` | 3, 2 | run 1 |
| `FilesByRun` | `run00000000.chunk0000`, `chunk0001` | 3, 2 | run 0 |
| | `run00000001.chunk0000`, `chunk0001` | 3, 2 | run 1 |

So the second run doesn't overwrite the chunks of the first, and each chunk carries the frame `runs` of its own run, with the
parameters of DDSim. The earlier tries of this test (63066290, 63067870, 63068297) failed on faults of the test: the post-run command
that DDSim ignores, a missing preload of the build, and the preload in the process that reads the files.

## Before the merge: EventsPerFile 0 and a repeat (prediction)

The patch changes the DD4hep of the official build, so two checks come before the merge, in one job on a new node, on the build with the
corrected patch from the trained tree (job 63066290). The project lead approved 1.75 node-hours.

1. With `EventsPerFile` 0 the patched DD4hep has to give the same output as the official one. Both with a seed per event, today's layout,
   the same events of `1004.hepmc`: first one event per process, then 512 events. The job stops unless every event is bit-identical.
2. A repeat of the pools: two official pools of 1,024 events per process and one pool of 2,048 with chunks of 512.

| Prediction | |
|---|---|
| `EventsPerFile` 0 against the official DD4hep | bit-identical in all 512 events, all 37 collections, no event twice |
| chunks against official, node-ms per event | -1.3, from -0.8 to -1.8 |
| start-up and exit | -1.0 |

The repeat is a third node beside the two of the first pools. Rule 2 stays as it was: at least 1 node-ms on every node.

## Before the merge (result)

Job 63069037, one node (nid004296), at the head that carries this step (02dc4c8).

With `EventsPerFile` 0 the patched DD4hep gave bit-identical output to the official one: 16 events (one per process) and then 512
events, all compared, none twice in a file.

| pool | events per process | node-ms | work | idle | start and exit | wait |
|---|---|---|---|---|---|---|
| official | 1,024 | 81.60 | 78.50 | 0.67 | 2.03 | 0.40 |
| official | 1,024 | 81.69 | 78.52 | 0.68 | 2.03 | 0.46 |
| chunks of 512 | 2,048 | 80.67 | 78.65 | 0.34 | 1.02 | 0.67 |

On this node the chunked pool takes 0.97 node-ms per event less than the mean of the two official pools, inside the predicted range
of 0.8 to 1.8. The saving comes from start-up, exit and idle time, while work and wait are a little higher (table). The chunk check passed
in all 16 workers.

| node | job | saving, node-ms per event |
|---|---|---|
| first | 63058764 | 1.50 |
| second | 63058765 | 1.08 |
| third | 63069037 | 0.97 |
| mean | | 1.18 |

Rule 2 asks for at least 1 node-ms on every
node, and this node falls 0.03 short of it, inside the repeat spread of the official pools. The decision on the rule was left to
the coordinator of the lab.

The savings in this table come from the wall time and event count in the pool files. The summary tables round each pool first, which
gave 0.98 for the third node and 1.19 for the mean.

## Decision

The coordinator of the lab accepted the change on 2026-12-12; Daniel has not reviewed this decision. The output with `EventsPerFile` 0 is bit-identical to the official build, and the
chunked pools save time on all three nodes. The third node misses the rule of 1 node-ms by 0.03, which is inside the spread between
repeated official pools. The ledger row uses the mean of the three nodes, 1.18 node-ms per event, and states the range of 0.97 to 1.50.

The final review found one open point in the patch. The run frame is built in `beginRun` from `context()`, under the lock of the
output action, while the shared event action of another thread can swap that context under its own lock. The original code reads the
context in the same way in `endRun`. A fix would build the run frame from a stable context, then a new build and the two-run test.

## Fix of the run frame (prediction)

The project lead held the merge for the open point above and approved 0.4 node-hours for a fix. The output action now overrides
`updateContext`: with chunks, a swap of the context by the shared event action takes a mutex of the output action, and
`keepRunFramesLocked` holds the same mutex while it reads the context and builds the run frames. No thread waits for another lock while
it holds this mutex, so it adds no deadlock. With `EventsPerFile` 0 the override calls the original code at once.

Two gaps in the job steps are closed in the same change. The identity steps check the exit code of `by_event_number.py` and remove an
old result first, and each pool without chunks in these steps has to have one `edm4hep.root` per worker and no chunk file.

One job, built in the trained tree as before (step `chunkbuild`), then the identity check and the test of two runs:

| Prediction | |
|---|---|
| build | the same objects without a profile as the build before; mismatch warnings only in the patched file and, for the build with a seed per event, in the files of that patch |
| `EventsPerFile` 0 against the official DD4hep, 16 events (one per process) | bit-identical, all 37 collections, one file per worker |
| two runs | RUNS GOOD in both modes, with the same chunks, run numbers and parameters as the test before |

The timing is not measured again: with chunks the mutex is taken four times per event (the swap and the restore at the start and at the end of each event), which we estimate to be far below the resolution of the pools.

## Fix of the run frame (result)

Job 63074459, one node, 13 minutes, at commit f7dd663. All three predictions hold.

| Check | Result |
|---|---|
| build in the trained tree | 129 objects without a profile in both builds, as before; mismatch warnings only in `Geant4Output2EDM4hep.cpp`, and for the build with a seed per event also in `Geant4Random.cpp` and `Geant4EventSeed.cpp` |
| `EventsPerFile` 0 against the official DD4hep, 16 events | bit-identical, one file in each of the 16 workers |
| two runs | RUNS GOOD in both modes; the same chunks, event counts and run numbers as the test before (the check compares run numbers; the parameters in the run frame are outside it) |

The file names of the mismatch warnings come from the build logs in the result folder. The stored builds are in `build3chunk3/` of the
work area on scratch.

The review of the fix (comment on PR 136) found no remaining point that blocks the merge, and left three limits on record:

1. The context that the run frames read is fixed while they are built, but it can be the context of another worker. The detector name
   and run number are the same in every context. Whether the run frame holds the parameters of the input in every case is not tested.
2. The original code writes the run number in `beginRun` under the lock and reads it in `saveEvent` without it, when an event has no
   `EventParameters`. This is older than the patch and does not depend on it.
3. The identity checks compare the event collections. Timestamps, generic parameters and whole files are outside them.

After the review, `one_file_each` checks each expected worker directory, in place of counting files over all of them. It was tested on
dummy pools (a good pool, a chunk file, a missing file, an empty file, an extra worker, no pool).
