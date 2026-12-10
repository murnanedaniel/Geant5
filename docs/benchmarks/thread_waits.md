# Waiting threads at 16 x 16, and pinning

WP2, measured on 2026-12-10. A measurement, with no change of a default.

With 16 threads per process, some pools had a few processes whose threads waited more than 1 s per event without CPU time.
One such pool measured 147.2 node-ms per event where the same build gave 142.9 in another job. This page asks where that time goes
and whether pinning removes it. Result files are in `results/thread-waits-2026-12-10/`, the job script is
`bench/jobs/thread_waits_node.sh` and the sampler is `bench/telemetry/thread_waits.py`.

## Earlier pools

Waiting of a process is its time in the event loop without CPU time, summed over threads and divided by the events. The table
counts the pools of `earlier_pools.txt` with at least 1,024 events per process. Shorter pools are left out, because their start
weighs on the waiting per event.

| Layout | Pools | Pools with a process above 1 s |
|---|---|---|
| 16 x 8 threads | 19 | 0 |
| 16 x 16 threads | 12 | 4 |

The affected pools include first pools of a job, pools with output on Lustre and pools of the build with track arrays. The node
had about 26 GiB in use before each pool, so a full `/tmp` is not the cause.

## Three arms

The official build with the slab walk, 64 events per process, eight rounds of three arms on each of two nodes, in opposite order
(jobs 62951640 and 62951641).

| Arm | `--pin` | What it does |
|---|---|---|
| unpinned | `none` | the kernel places the threads |
| cores | `compact` | each process on 8 physical cores with both hardware threads |
| cores and memory | `compact-mem` | the same, and its memory bound to the NUMA domain of these cores |

| Arm, node | Pools | Pools with a process above 1 s | Waiting, s per event | Run-queue delay, s per event | Node time, node-ms | CPU time in the loop, s per event |
|---|---|---|---|---|---|---|
| unpinned, first | 8 | 1 | 0.27 | 0.18 | 190.5 | 30.54 |
| cores, first | 8 | 0 | 0.09 | 0.01 | 185.4 | 30.10 |
| cores and memory, first | 8 | 0 | 0.10 | 0.01 | 185.2 | 30.06 |
| unpinned, second | 8 | 0 | 0.17 | 0.09 | 188.6 | 30.40 |
| cores, second | 8 | 0 | 0.09 | 0.01 | 184.9 | 29.90 |
| cores and memory, second | 8 | 0 | 0.10 | 0.01 | 185.1 | 29.80 |

Node time includes the start, which is about a quarter of these short pools.

| Pinned to cores over unpinned | Node time | Event loop | CPU time |
|---|---|---|---|
| first node | 0.974 | 0.978 | 0.986 |
| second node | 0.980 | 0.979 | 0.984 |

## What the threads wait in

- The long waits are run-queue delay: threads that are runnable and have no hardware thread. In the affected unpinned pool, four
  processes have a delay of 1.0 to 1.3 s per event.
- The rest of the waiting, about 0.1 s per event in every arm, is a residual: waiting minus the sampled delay. Of all sleeping threads
  that the sampler saw, helper threads included, almost all were in futex waits. Waits in the Lustre client are under 0.3% of
  these samples.
- The delay is the change of the second field of `schedstat` between the first and the last sample of a thread. It misses threads
  that start or end between samples, and it can include time outside the event loop.
- In the affected unpinned pool, about 4 runnable threads were beyond one per hardware thread. Over all unpinned pools it is 1.9 on
  the first node and 1.0 on the second, and 0.2 when pinned. The sampler reads the threads one after the other, so this is an
  estimate.
- Unpinned, up to 17 of the threads of one process ran in more than one NUMA domain. Pinned, none did.
- The kernel has NUMA balancing on. In the affected unpinned pool it moved about 910,000 pages, and about 1,600 in a pinned pool.
- Every NUMA domain kept more than 49 GiB free in all arms, so memory pressure is not the cause.

## Reading

- No pinned pool has a process above 1 s, and one unpinned pool has (table above). With so few affected pools, a rare case with
  pinning is not excluded.
- Binding the memory adds nothing that these pools can show. With the cores pinned, each process already has all of its anonymous
  memory in its own domain.
- Pinned pools have 1.9% to 2.7% less node time, on both nodes and in both orders. Their CPU time is about 1.5% lower. Part of this
  gain can come from better cache and memory locality, apart from the waiting.
- The unpinned arm had a process above 1 s in 1 of 16 pools. Earlier pools of this layout had one more often (table above), so short pools may show it less.

## Limits

- The pools are short. A long pinned pool against an unpinned one, in the official configuration, has to confirm the gain before
  `--pin compact` becomes the default.
- The output of pinned and unpinned pools was not compared. Pinning changes where threads run and no input of the simulation.
- The sampler ran next to every pool, in all arms alike. It reads the state of the threads once per second, their counters every 20 s and `numa_maps` of
  every process once per minute. It was not checked that it disturbs pinned and unpinned pools equally.
- The arm pinned to cores always ran in the middle of a round.
