# Waiting threads at 16 x 16, and pinning

WP2, measured on 2026-12-10. With this result `bench.py` pins pools that use every hardware thread of a node.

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

## Long pools

The short pools were confirmed with 1,024 events per process in the configuration of the [stacked run](stacked_total.md): track
arrays, lean step loop and zero-field driver. One pool of each arm ran on each of two nodes, in opposite order.

| Job and pool | Arm | Node time, node-ms per event | Event loop, node-ms per event | CPU time in the loop, s per event | Waiting, s per event | Largest waiting of a process, s per event |
|---|---|---|---|---|---|---|
| 62957581, first | unpinned | 121.0 | 117.8 | 29.02 | 0.11 | 0.23 |
| 62957581, second | cores | 118.5 | 114.9 | 28.41 | 0.08 | 0.09 |
| 62957583, first | cores | 118.4 | 114.3 | 28.16 | 0.08 | 0.09 |
| 62957583, second | unpinned | 120.2 | 116.7 | 28.78 | 0.11 | 0.23 |

| Pinned to cores over unpinned | Node time | Event loop | CPU time |
|---|---|---|---|
| 62957581, unpinned first | 0.979 | 0.975 | 0.979 |
| 62957583, pinned first | 0.986 | 0.980 | 0.979 |

Geant4 takes 118.5 node-ms per event with pinned processes, the mean of the two nodes. This is without the limit on late tracks. The official figure now
includes it ([hill climb](../hill_climb.md)).

These long pools confirm the gain in time. They do not confirm that pinning prevents long waits, because no pool of these two jobs
had a process above 1 s.

The official figure before 118.5, which was 122.2, and the earlier official figures at 16 x 16 were unpinned. Part of the step to 118.5 is therefore the
mode of running and not faster code.

## Identity

Pinned pools with the three changes and the same plugin were compared with unpinned pools of the build with the slab walk alone, at
16 x 16 threads on the DD4hep with a seed per event (job 62960158). The pinned pools used `--pin auto`.

| Events | Compared | Differ | Collections |
|---|---|---|---|
| golden events 0 to 255 | 256 | 0 | 37 |
| new events, file 1002 | 1,024 | 0 | 37 |

## The default

`--pin auto` is now the default of `bench.py` for `throughput`, `memory` and `packing`. It pins each process to its own cores if the
pool has several processes, uses every hardware thread of the node and gives whole cores to each process. Any other pool is left to the kernel as
before, for two reasons. Some job scripts run two smaller pools at the same time on one node, and pinning would put both on the same
cores. Full pools that run at the same time need `--pin none`, as in the threaded gate of `buildopt_role.sh`. Also, only pools of 16 x 16 threads were measured. The result file records which of the two was used. `--pin none` gives the earlier behaviour.

A comparison with those earlier node times needs `--pin none`.

## Reading

- No pinned pool has a process above 1 s, and one unpinned pool has (table above). With so few affected pools, a rare case with
  pinning is not excluded.
- Binding the memory adds nothing that these pools can show. With the cores pinned, each process already has all of its anonymous
  memory in its own domain.
- Pinned short pools have 1.9% to 2.7% less node time, on both nodes and in both orders. Their CPU time is about 1.5% lower. Part of this
  gain can come from better cache and memory locality, apart from the waiting.
- The unpinned arm had a process above 1 s in 1 of 16 pools. Earlier pools of this layout had one more often (table above), so short pools may show it less.

## Limits

- The long run has one pool per arm and node.
- The plugin of the long run was built from main at `a4305ff`. Main has changed the plugin since then: the
  readout window (#90), a counting mode of the lean step loop (#92) and a rule for late tracks (#94). The plugin with these changes was
  not timed here.
- The sampler ran next to every pool, in all arms alike. It reads the state of the threads once per second, their counters every 20 s and `numa_maps` of
  every process once per minute. It was not checked that it disturbs pinned and unpinned pools equally.
- The arm pinned to cores always ran in the middle of a round.
