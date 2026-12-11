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
