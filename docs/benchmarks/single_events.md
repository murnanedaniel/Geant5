# Events handed out one at a time

WP2, started on 2026-12-11. Idea S18 of the [register](../ideas.md). Geant4 gives its threads events in batches of `int(sqrt(events / threads))`. With 1,024 events on 16 threads that is 8 events.
At the end of a run some threads still have most of a batch to do while the others have no work. This costs 2.9 node-ms per event in the [long pools](retrained_profile.md#what-longer-runs-change).
`/run/eventModulo 1` hands out one event at a time. It is an option of Geant4 and needs no new code. The prediction and the rules below date from before the first run.

## Can the events stay identical?

In the DD4hep with a seed per event, the seed is a hash of the run seed, the run number and the number of the event in the input file. It is set after the reader has given the event that number. So it
depends neither on the thread nor on the order in which events are handed out. The events should stay bit-identical. Only their order in the output file can change, as it does today from run to run.

The DD4hep of the official timing has no seed per event, and a threaded run isn't reproducible there ([page](reproducibility.md)). With any batch size the events of such a run depend on the timing of the threads. The test of identity
is therefore made with the seed per event.

## Prediction

| | node-ms per event |
|---|---|
| idle time at the end, measured with batches of 8 | 2.9 |
| the same from a calculation of the schedule with the measured times per event | 2.7 |
| the calculation with single events | 0.65 |
| upper bound of the saving | 2 |
| expected saving at 1,024 events per process | 1.2, between 0.6 and 1.8 |
| expected saving at 2,048 events per process | 0.9, between 0.4 and 1.5 |

The expected saving is below the bound, because a thread runs almost twice as fast while its neighbour on the core has no work. The end of the run already profits from that.

## Rules

1. Identity first: 1,024 new events with a seed per event, at 16 x 16, on each of two nodes with different events. One event that differs stops the job.
2. Two pools per node with 1,024 events per process: the official configuration and the same with single events, on two nodes in opposite order. Every pool is checked for its batch size from the number of events per thread.
3. If the mean saving is at least 0.5 node-ms, one pool with 2,048 events per process follows.
4. The option becomes part of the official configuration only if it is faster on both nodes.
5. All jobs count towards the 25 node-hours of the [profile page](retrained_profile.md).
