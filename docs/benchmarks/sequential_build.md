# Processes with fewer threads

WP2, started on 2026-12-11. Idea S02 of the [register](../ideas.md): Geant4 without multithreading, with one process per hardware thread. The code would have no thread-local storage.
The memory is measured first, with the official build. The sequential build comes later, and only if the memory allows it.

## What the memory has to hold

A CPU node has 503 GiB. For 16,384 events the event files in `/tmp` take 76 GiB, and `/tmp` is memory. We keep 25 GiB for the system. So 400 GiB are left for the processes, which is 1.57 GiB for each of 256.

A run with one thread already uses the sequential run manager of Geant4, in the build with multithreading too. So the number of processes and the build can be tested apart from each other.

## Another cost: the end of the run

If each process has a fixed share of the events, the processes end at different times. This can be calculated from the measured CPU time of the 1,024 golden events. The calculation draws the events at random for 16,384 events on the node. It
doesn't know that threads run faster beside an idle neighbour.

| Processes x threads | Lost at the end, node-ms per event |
|---|---|
| 16 x 16, single events | 3.2 |
| 64 x 4 | 6.0 |
| 256 x 1 | 12.5 |
| one queue of events for the whole node | 2.0 |

In the timed pools 16 x 16 lost 1.8, less than calculated. But 256 separate processes would lose about 9 node-ms more than the layout of today. The sequential build is expected to save only 2 to 4. So the layout only makes sense if the
processes take their events from a common queue. A process that forks after its start-up could do this.

## The measurement

Pools on one node with the official options, 4,096 events each or more, pinned. Every 15 s a sampler reads the private and the shared pages of every process from `/proc`. One pool has one thread per process and a fork: each process
builds the geometry and the physics tables, forks once, and the child runs the events. The pages that the child still shares with its parent at the end are those that it never wrote to. All children of one parent would share them.

## Prediction

A test of one process with two events was made before this was written. It had 1.2 GiB of private memory and 0.36 GiB of files, such as libraries. After a fork 0.8 GiB stayed shared, and the two events were bit-identical to a run without the fork.

| Quantity | Prediction |
|---|---|
| private memory of a process with 1 thread, after 64 events | 1.5 GiB, between 1.3 and 1.8 |
| the same with 2 threads, after 64 events | 1.8 GiB, between 1.5 and 2.2 |
| the same with 4 threads, after 256 events | 2.4 GiB, between 1.9 and 3.0 |
| still shared with the parent after 64 events, one thread | 0.75 GiB, between 0.6 and 0.85 |
| node with 256 x 1, files in `/tmp` | 485 GiB, between 435 and 560: doesn't fit safely |
| node with 256 x 1 from one parent | 300 GiB: fits |
| node with 64 x 4 | 255 GiB: fits |

## Rules

1. A layout fits if its processes, 76 GiB of event files and 25 GiB for the system stay below 450 GiB. The worst sample counts, and private memory is scaled to the number of processes.
2. If 256 x 1 fits neither as separate processes nor with a fork, S02 is closed.
3. If it fits, the sequential build is made with a profile of its own, after the official options are final. Identity comes first: 1,024 new events against the official build.
4. The screen compares the two builds in the same layout on one node, with every hardware thread in use. Under 1 node-ms of saving S02 is closed.
5. At most 12 node-hours for this page, on top of what is left of the 25 of the [profile study](retrained_profile.md). All jobs end before the maintenance on 16 December at 06:00.

## Memory

Job 63023715 ran five pools on one node with the official build and options. GiB per process, at the sample with the largest private memory:

| Pool | Processes | Private, mean | Private, largest | Shared with the parent after a fork | Files, such as libraries |
|---|---|---|---|---|---|
| 128 x 1, 64 events each | 128 | 1.57 | 1.92 | | 0.34 |
| 128 x 1 with a fork, 64 events each | 128 | 0.73 | 1.01 | 0.80 | 0.15 |
| 128 x 2, 64 events each | 128 | 1.70 | 1.98 | | 0.34 |
| 64 x 4, 256 events each | 64 | 2.23 | 2.47 | | 0.34 |
| 16 x 16, 256 events each | 16 | 3.40 | 3.52 | | 0.34 |

Each thread adds about 0.12 GiB. A process with one thread has 1.57 GiB of its own, and after a fork 0.73 GiB of it stays private. The parents hold 0.07 GiB of their own.

| Layout, files in `/tmp` and 25 GiB for the system | Need, GiB | Fits below 450? |
|---|---|---|
| 256 x 1, separate processes | 503 | no |
| 256 x 1, forked from one parent | 290 | yes |
| 128 x 2 | 319 | yes |
| 64 x 4 | 244 | yes |

The need is the mean private memory times the number of processes, with one copy of the shared pages, 76 GiB of event files and 25 GiB for the system. The tables of physics and the geometry are the shared part.
256 separate processes don't fit, but 256 children of one parent do.

Processes with one thread write every event twice into their file, as on the [reproducibility page](reproducibility.md). Their files were 9.6 MB per event, against 5.0 with threads. The need above counts single copies. This has to be fixed before
any layout with one thread; the cause is on the reproducibility page. We don't know yet how much time the second copy costs.

The prediction for one thread was 1.5 GiB of private memory, and it was 1.57. After the fork 0.80 GiB stayed shared, near the upper end of the prediction.

## The fork as a way to 256 x 1

A parent would build the geometry and the physics tables once and fork 256 children, which take events from a common queue. The parts of the gain:

| Part | Change, node-ms per event | Basis |
|---|---|---|
| work: build without multithreading | 1.7 to 4.2 less | 2% to 5% of 83.8, the estimate of the register. Not measured |
| work: one thread per process | unknown | see below |
| end of the run: one queue for the node | about the same | calculated 2.0, against 3.2 calculated and 1.8 measured for 16 x 16 |
| start-up | about the same | one start-up of the parent in place of 16 at the same time. The node waits in both cases |
| memory | allows the layout | 290 GiB in place of 503 |

So the expected gain is that of the build, 1.7 to 4.2 node-ms. A common queue would cost several days of work. The events must stay identical: the event seed depends on the run number, so all children must keep run 0, and the input file
has to be read at any event.

In the same job the pools with fewer threads per process had less node time in the event loop than 16 x 16:

| Pool | Node-ms per event in the event loop | Node time with start-up and the end of the run |
|---|---|---|
| 16 x 16 | 86.5 | 97.9 |
| 64 x 4 | 85.6 | 91.1 |
| 128 x 2 | 85.1 | 99.5 |

These are single pools with 64 or 256 events per process, so start-up and the end of the run weigh much more than in the official runs. The lower times in the loop may be a real effect of fewer threads per process. A test of this needs no new
build, only long pools of 64 x 4 and of today's layout on two nodes. Its end of the run would lose more than 16 x 16, by about 3 node-ms from the calculation above.

## Long pools of 64 x 4 and 128 x 2

The short pools above leave open whether fewer threads per process save time in a full run. These pools test it with the official options and the
electron drop (decision 0012), on the build whose profile was trained with the drop (WP2, December 11). Nothing is built for them.

Each node runs as many events as a 16 x 16 pool with 1,024 events per process. The event files stay in the memory of the node until the
pool ends. With 1,024 events per process the files of the layout with 2 threads would take about 650 GB. So the pools have the same events per node:

| Layout | Events per process |
|---|---|
| 16 x 16 | 1,024 |
| 64 x 4 | 256 |
| 128 x 2 | 128 |

With fewer than 1,024 events per process the processes start at staggered points of the golden file, so every layout runs each golden event
equally often. Two nodes run the three pools, in opposite order. Before them one job runs the same 1,024 events of `1004.hepmc` in the three
layouts, with the DD4hep that sets a seed per event, and compares the files.

The seed of an event comes from its index in the input of its process. The first try of this job (63028791) gave every worker its own seed, so
the layouts could share a seed only for the first events of the first process: these 16 events were identical, and the job stopped on the
others. Now every worker has the same seed, and only events with the same index in both cuts of the input are compared (`bench/gate/by_event_number.py`):

| Layout against 16 x 16 | Events compared, of 1,024 |
|---|---|
| 64 x 4 | 256 |
| 128 x 2 | 128 |

An earlier try (63028059) stopped on the check of the batches, which couldn't tell
single events from batches with 4 events per thread; it now names such processes.

### Prediction

The loop times come from the short pools above. The end of the run comes from the calculation, which gave more for today's layout than was measured
(3.2 against 1.8 node-ms). The calculated losses of the other layouts are scaled by the same factor.

| Node-ms per event, against 16 x 16 | 64 x 4 | 128 x 2 |
|---|---|---|
| event loop | -0.9 | -1.4 |
| end of the run, scaled | +1.6 | +3.1 |
| total | +0.7 | +1.7 |
| range | -1.0 to +2.5 | -0.5 to +4.5 |

Start-up may also change, since more processes load the geometry at the same time. The prediction is that neither layout is adopted.

### Rules

1. The three layouts give bit-identical events. If not, no pool counts.
2. A layout is adopted only if its node time is at least 1 node-ms per event below 16 x 16 on both nodes.
3. The work in the loop, the idle time at the end and the start-up are reported apart, so a gain in the loop is visible even if the layout loses.

### Result

Jobs 63040181 and 63040183, two nodes, the three pools in opposite order. In the identity job 63031520 the compared events of both layouts were
bit-identical to those of today's layout. The batch check (`bench/gate/event_batches.py`) found single events in all six pools.

| Node-ms per event | 16 x 16 | 64 x 4 | 128 x 2 |
|---|---|---|---|
| node, first node | 82.8 | 84.8 | 89.1 |
| node, second node | 83.6 | 85.5 | 89.9 |
| work in the loop | 79.3 / 80.0 | 79.4 / 80.2 | 79.4 / 80.0 |
| idle at the end of the loop | 0.7 / 0.7 | 0.4 / 0.4 | 0.3 / 0.3 |
| start-up and exit | 2.1 / 2.1 | 2.3 / 2.3 | 2.7 / 2.9 |
| wait for the last process | 0.7 / 0.8 | 2.6 / 2.6 | 6.7 / 6.8 |
| against 16 x 16, first / second node | | +2.0 / +1.9 | +6.4 / +6.4 |
| predicted against 16 x 16 | | +0.7, from -1.0 to +2.5 | +1.7, from -0.5 to +4.5 |

Both layouts are slower than 16 x 16 on both nodes, so neither is adopted.

The prediction had the loop faster with fewer threads per process. The work in the loop didn't change on either node, and only the idle time at
the end of the loop fell. The loss is in the wait for the last process, which grew by 1.9 and 6.0 node-ms. A process with
128 events ends at a less even time than one with 1,024, and the node waits for the slowest of 128 processes. The start-up grew too: with more processes the
geometry is loaded more times at once. The layout with 4 threads lies inside its predicted range, and the one with 2 threads lies above it.

Summaries of every pool are in `results/sequential-build-2026-12-11/layouts/summary.txt` (`bench/jobs/retrain_summary.py`).
