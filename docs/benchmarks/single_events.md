# Events handed out one at a time

**Single events save 1.4 node-ms per event with 1,024 events per process, 1.5% of the node time. 2,048 events in the identity tests are bit-identical.**

WP2, started on 2026-12-11. Idea S18 of the [register](../ideas.md). Geant4 gives its threads events in batches of `int(sqrt(events / threads))`. With 1,024 events on 16 threads that is 8 events.
At the end of a run some threads still have most of a batch to do while the others have no work. This costs 2.9 node-ms per event in the [long pools](retrained_profile.md#what-longer-runs-change).
`/run/eventModulo 1` hands out one event at a time. It is an option of Geant4 and needs no new code. The prediction and the rules date from before the first run.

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

## Identity

| Job | New events | Events that differ |
|---|---|---|
| 63021199 | 1,024 from file 1004 | 0 |
| 63021200 | 1,024 from file 1006 | 0 |

Both sides ran with 16 processes x 16 threads and the official options, on the DD4hep with a seed per event. The number of events per thread fits batches of the default size on one side, and smaller batches are not excluded there. On the other side it fits no batch of two or more events.

## Time

The same two jobs, in opposite order, with 1,024 events per process:

| | Node time, node-ms per event, each node | Mean |
|---|---|---|
| official configuration, batches of 8 | 89.1, 88.9 | 89.0 |
| single events | 87.7, 87.6 | 87.6 |
| saving | 1.5, 1.3 | 1.4 |

| Part, node-ms per event, mean of the two nodes | Batches of 8 | Single events |
|---|---|---|
| threads at work on events | 82.7 | 83.8 |
| threads without work at the end of the event loop | 3.0 | 0.7 |
| start-up and exit | 2.0 | 2.0 |
| wait for the last process | 1.2 | 1.1 |

- The idle time falls from 3.0 to 0.7 node-ms, and the calculation of the schedule gave 0.65. So most of the idle time in these runs came from the batches.
- The work rises by 1.1 node-ms. The CPU time per event is 1.3% higher. A likely reason is that fewer threads run beside an idle neighbour on the same core. These runs don't test that alone.
- The saving is 1.4 node-ms. The prediction was 1.2.

The option is faster on both nodes, so it meets rule 4 and is part of the official configuration. The official figure goes from 89.3 to 87.6. Of this step 1.4 is measured side by side, because the earlier setting gave 89.0 in these jobs. The lab lead set a limit for the pools with 4,096 events while these jobs were in the queue: they run only if at least 1 node-ms of idle time is left. It isn't one of the rules above. The measured 0.7 is below it, so those pools don't run.

## 2,048 events per process

Job 63023133 ran one pool with single events and 2,048 events per process. It is a measured option and doesn't enter the official figure.

| Node-ms per event | 1,024 events, mean of two nodes | 2,048 events, one node |
|---|---|---|
| node time | 87.6 | 86.4 |
| threads at work on events | 83.8 | 84.5 |
| threads without work at the end of the event loop | 0.7 | 0.3 |
| start-up and exit | 2.0 | 1.0 |
| wait for the last process | 1.1 | 0.5 |

The longer runs take 1.2 node-ms less. The two columns come from different nodes, and there is only one pool with 2,048 events, so the size of the saving is uncertain. With batches the same step saved 1.6. If a process fails, all its
events are lost in the pipeline as it is ([test](retrained_profile.md#a-process-that-is-killed)).
