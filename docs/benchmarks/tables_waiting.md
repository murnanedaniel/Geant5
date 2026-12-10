# Why the tables stage waits

Tables take 3.65 node-ms per event in the [repeated chain](chain_repeat.md), and 1.7 of it is waiting. We measured two
causes, one for the waiting and one for the system time that makes it longer.

1. Half of the cores have no work. Each run is one Python thread, and 64 runs share 128 cores. The main thread was running
   in 91% of the samples. In the chain a run used 0.95 to 0.96 cores over its whole time.
2. numpy asks for huge pages, and with a full page cache the kernel then compacts memory while the process waits. The stage
   takes 2.2 to 2.3 times as long, so the second core also has no work for longer.

## Huge pages

numpy marks every array above 4 MiB with `MADV_HUGEPAGE`. The compute nodes have `defrag` set to `madvise`, so exactly these
arrays may reclaim and compact memory at their first use. `NUMPY_MADVISE_HUGEPAGE=0` turns the request off.

Each arm is 64 runs of 1,024 events at once on one node, with inputs from scratch and tables in the node's memory. Before the
arms of job 62961264 the page cache was filled with 219 GiB of files that the stage doesn't read.

| Arm | Job | Outer node-ms | User (s per run) | System (s per run) | Compaction stalls |
|---|---|---|---|---|---|
| Empty page cache | 62960794 | 1.98 | 84 | 17 | 12,664 |
| Full page cache | 62961264 | 4.63 | 83 | 171 | 71,381 |
| Full, repeated as the fifth arm | 62961264 | 4.37 | 79 | 162 | 80,666 |
| **Full, numpy doesn't ask for huge pages** | 62961264 | **2.01** | 84 | 17 | 0 |
| Full, no huge pages at all | 62961264 | 2.01 | 83 | 17 | 0 |
| Full, no page migration between NUMA domains | 62961264 | 4.63 | 80 | 176 | 78,456 |
| Full, each run on one NUMA domain | 62961264 | 4.04 | 74 | 146 | 74,537 |

In the slow arms, two steps hold most of the system time: the grouping of contributions per particle, and the joining of the
truth columns. Both create large arrays.

In the chain the system time is 93 to 132 s per run, also with the cached pages dropped before the stage. The tables logs
place the extra time in the truth tables. We haven't run the chain with the setting. That is, the chain's slow state being the same
one is an inference from the same kind of time in the same kind of step.

## Tried without a gain

| Change | Outer node-ms | Against |
|---|---|---|
| Two processes per run, for reconstructed and for truth tables | 2.08 | 1.98 |
| glibc keeps all freed memory | 2.09 | 1.98 |
| glibc takes its memory in reserved pages of 2 MiB | 2.09 | 1.98 |
| Pandora with 3 processes per run instead of 2 (job 62961271, 384 events per run) | 5.06 | 4.95 and 5.02 |

Two processes fill the second core, but the CPU per run rises from 101 to 154 s. With 8 runs on the node a run needs 58 s
of CPU. So the runs slow each other down, and more processes at once don't help.

## Checks

- The checksums of all 320 tables are the same in every full arm. For runs 0 to 2 they also match the files of the first chain.
- Pandora's clusters, particles and cells are identical for 2 and 3 processes, in 24,576 events.
- Job 62961264 reached its time limit during the clean-up, after all arms and comparisons had ended.
- These arms wrote to memory and not to scratch, so 2.01 isn't a chain figure.

Scripts: `bench/jobs/tables_wait_role.sh`, `bench/jobs/pandora_processes_role.sh`, `bench/chain/tables_phases.py` and
`bench/telemetry/thread_states.py`. Results: `results/tables-waiting-2026-12-10/`.
