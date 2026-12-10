# Why the tables stage waits

With the [two changes](#the-two-changes) that came out of this study, the tables take 1.94 node-ms per event in the chain.

Before, they took 3.65 in the [repeated chain](chain_repeat.md), and 1.7 of it was waiting. That is the part of the
run time that its CPU time, spread over two cores per run, doesn't cover. We measured two causes.

1. A run uses about one core, and 64 runs share 128 cores. In the chain it was 0.95 to 0.96 CPU-seconds per second. The main
   thread was running or ready to run in 91% of the samples. So about half of the run time counts as waiting, also when no
   thread waits for anything.
2. numpy asks for huge pages, and with much of the memory in the page cache this costs system time. The stage takes 2.2 to 2.3
   times as long. Nearly all of the longer run time is system CPU, and the waiting grows along with it.

## Huge pages

numpy's allocator marks large blocks, from 4 MiB, with `MADV_HUGEPAGE`. The compute nodes have `defrag` set to `madvise`: for
marked memory the kernel may reclaim and compact pages while the process waits, when no huge page is free. Other memory can
still get huge pages, but without this step. `NUMPY_MADVISE_HUGEPAGE=0` turns numpy's request off.

Each arm is 64 runs of 1,024 events at once on one node, with inputs from scratch and tables in the node's memory. The inputs
were dropped from the page cache before each arm. In the arms marked "filled", 219 GiB of files that the stage doesn't read
were then loaded into it. The last column is a count for the whole node.

| Arm | Job | Outer node-ms | User (s per run) | System (s per run) | Compaction stalls |
|---|---|---|---|---|---|
| Not filled, fresh node | 62960794 | 1.98 | 84 | 17 | 12,664 |
| Filled | 62961264 | 4.63 | 83 | 171 | 71,381 |
| Filled, repeated as the fifth arm | 62961264 | 4.37 | 79 | 162 | 80,666 |
| **Filled, numpy doesn't ask for huge pages** | 62961264 | **2.01** | 84 | 17 | 0 |
| Filled, transparent huge pages off for the process | 62961264 | 2.01 | 83 | 17 | 0 |
| Filled, local-allocation policy, which NUMA balancing skips | 62961264 | 4.63 | 80 | 176 | 78,456 |
| Filled, each run on the cores of one NUMA domain | 62961264 | 4.04 | 74 | 146 | 74,537 |

In the slow arms, two steps hold most of the system time: the grouping of contributions per particle, and the joining of the
truth columns. Both create large arrays. The grouping is slow in every one of them, while the joining varies from 1 to 43 s.

The counters and the arms point to the allocation of requested huge pages. They don't say how the extra system time divides
between reclaim, compaction and other kernel work. The node also keeps a history: each arm started with somewhat less free
memory than the one before. The repeated arm was slow again, so the order doesn't explain the fast ones.

In the chain the system time was 92.6 and 132.5 s per run, also with the cached pages dropped before the stage. The tables logs
place the extra time in the truth tables. With the setting in the chain the system time is 19 s
per run, which agrees with this, although other things changed as well.

## The two changes

1. The tables script sets `NUMPY_MADVISE_HUGEPAGE=0` before it imports numpy. A value that is already set stays.
2. The contributions are grouped with a stable sort. The tables of the runs, which packaging reads, are written with LZ4
   and without dictionaries.

We tested them on one node with 64 runs of 1,024 events. The tables went to scratch, and the published files to the node's memory.
Before each arm the cached pages of the runs were dropped.
Then 219 GiB of other files were read into the page cache, except in the arm marked "unfilled cache". That arm also dropped the pages before packaging.
Packaging ran with numpy's request for huge pages in the first arm and without it in the others. The arms are in the order in which they ran,
and the times are per event of the 65,536.

| Arm | Job | Tables | System (s per run) | Packaging |
|---|---|---|---|---|
| Without the changes | 62962602 | 5.80 | 242 | 1.66 |
| First change | 62962602 | 2.01 | 17 | 1.76 |
| First change, unfilled cache | 62962602 | 2.04 | 16 | 1.70 |
| Both | 62964420 | 1.84 | 16 | 1.62 |
| First change | 62964420 | 2.03 | 17 | 1.78 |
| Both, repeated | 62964420 | 1.89 | 17 | 1.78 |

The first change explains nearly all of the gain. With it, the tables took about the same time with a filled and an unfilled cache, in one arm each. The second change
saves about 0.16 in the tables, within one job and for grouping and encoding together. Packaging shows no clear gain in these arms, from its own setting or from the new tables. So the pipeline change leaves packaging as it is.

All 660 published files are identical to the reference in every arm. Without the second change the 320 tables of the runs are identical too. The second
changes their bytes, so in these jobs only their number was checked. Their content was compared in the chain for runs 0 to 15, all 80 files, and is the same. The tables grow from 105.7 to 107.8 GB.

In the [chain](chain_repeat.md#faster-tables-no-cache-drop), both changes together give 1.94 in one run on one node, and 1.86 in a run with the cache drop.

Job 62964053 stopped after one arm, because the sizes in its check were those of the old encoding. Its times (1.94 and 1.74) are
not in the table. Job script: `bench/jobs/numpy_pages_role.sh`. Results: `results/tables-pages-2026-12-10/`.

## Tried without a gain

| Change | Outer node-ms | Against |
|---|---|---|
| Two processes per run, for reconstructed and for truth tables | 2.08 | 1.98 |
| glibc's trim threshold at its maximum | 2.09 | 1.98 |
| `glibc.malloc.hugetlb=2` | 2.09 | 1.98 |
| Pandora with 3 processes per run instead of 2 (job 62961271, 384 events per run) | 5.06 | 4.95 and 5.02 |

With two processes a run uses 1.4 cores on average, but its CPU rises from 101 to 154 s. The first 8 runs alone on a node
need 58 s each. This suggests that the runs slow each other down. Only this one split was tested.

## Checks of jobs 62960794, 62961264 and 62961271

- Every arm of 64 runs wrote the 320 expected tables with equal checksums. For runs 0 to 2 they also match the files of the
  first chain. The list is compared by path and checksum (`bench/chain/sha_tree.py`).
- The kernel and glibc settings returned success in all 64 runs of their arms.
- The phase clock and the thread sampler ran in all arms, so the times include their cost.
- Pandora's clusters, particles and cells are identical for 2 and 3 processes, in 24,576 events.
- Job 62961264 reached its time limit during the clean-up, after all arms and comparisons had ended.
- These arms wrote to memory and not to scratch, so 2.01 isn't a chain figure. The chain gave 1.94 later, with the second change as well.

Scripts: `bench/jobs/tables_wait_role.sh`, `bench/jobs/pandora_processes_role.sh`, `bench/chain/tables_phases.py` and
`bench/telemetry/thread_states.py`. Results: `results/tables-waiting-2026-12-10/`.
