# Next targets after Geant4

The stages after Geant4 take 13.5 node-ms per event in the [official run](chain_repeat.md#faster-tables-no-cache-drop) on scratch, one run on one node.
On files with the readout window, read from the node's memory, they take [12.3](after_geant4_window.md). The list below was made from the two chains of 14.4 before it. Target 2, the numpy setting in the tables, is done since then.

All figures are node-ms per event. The sizes are upper bounds: what we'd gain if the named part took no time at all. The numpy
setting is a difference between jobs instead. The two smaller CPU targets (tables, profile guidance) and the Gaudi histograms
are estimates.

The sizes overlap, so they can't be added. One process up to the tables and one container for Pandora and the tables are
alternatives. The set-up script is part of the start-up in other targets, and the profile-guided build covers code of the cone
clustering.

| Rank | Target | Size | What the size is |
|---|---|---|---|
| 1 | One process up to the tables, no intermediate files (R04) | 2.1 | start-up, container ends and idle tails of three stages (1.3), and the CPU for the event files (0.8, from the older profile) |
| 2 | numpy without huge pages in the tables (done) | 1.6 | 3.65 in the chain against 2.01 in job 62961264, which wrote to memory. In the chain the tables now take [1.94](tables_waiting.md#the-two-changes), with part of target 7 |
| 3 | Packaging outside its CPU | 1.1 | start-up, waiting, container ends and idle tail. In the latest chain packaging took 2.25, with twice the system time and for a reason we don't know |
| 4 | Pandora's cone clustering | 0.8 | its CPU |
| 5 | The set-up script in the containers | 0.7 | from the older profile |
| 6 | Pandora and the tables of a run in one container, without waiting for the other runs | 0.65 | Pandora's idle tail (0.39) and container end, and the tables' start-up (0.25). Part of target 1 |
| 7 | Less CPU in the tables and packaging: contributions, encoding of the intermediate files | 0.3 | 0.13 and 0.10 in the tables, 0.07 in packaging, from a test on one process. Done in part: the tables gained about 0.16, and packaging showed no clear gain |
| 8 | Profile-guided build of PandoraSDK and LCContent (R03) | 0.2 | 10% of the code's 2.2, the gain Geant4 had from [the same step](build_level.md). These libraries already have link-time optimisation |
| 9 | Histogram fits and performance files of tracking | 0.2 | their CPU, from the older profile |
| 10 | Histograms that Gaudi keeps in Pandora | 0.03 | assumes a fixed cost per process, as they are written once at its end. The earlier 0.25 came from processes of 64 events, and production-like ones have 512 |

Done since the first version of this list: the [perigee](perigee.md) in the particle writer, and the readout window inside the
Geant4 job.

## The repeated chain

These are from before the changes to the tables. They are means of two jobs with the new particle writer. Each ran 64 runs of 1,024 events on one node. Waiting is negative for
tracking, because its 256 threads use both hardware threads of a core.

| Stage | Outer | Start-up | CPU | Waiting | Container end | Idle tail |
|---|---|---|---|---|---|---|
| Digitisation and tracking | 4.32 | 0.38 | 4.54 | -0.69 | 0.05 | 0.05 |
| Pandora | 4.65 | 0.09 | 3.97 | 0.20 | 0.01 | 0.39 |
| Tables | 3.65 | 0.25 | 1.58 | 1.72 | 0.05 | 0.05 |
| Packaging | 1.78 | 0.34 | 0.68 | 0.64 | 0.02 | 0.11 |

The sections below are the first profile, from before these changes.

## Where the node time went in the first chain

These are the full-length runs of job 62938932, 64 runs of 1,024 events on one node.

| Stage | Outer | Start-up | CPU | Waiting | Container end | Idle tail |
|---|---|---|---|---|---|---|
| Digitisation and tracking | 9.47 | 0.38 | 7.14 | 1.84 | 0.04 | 0.07 |
| Pandora | 4.73 | 0.12 | 4.00 | 0.29 | 0.04 | 0.29 |
| Tables | 6.01 | 0.63 | 2.22 | 2.37 | 0.20 | 0.58 |
| Packaging | 4.89 | 1.59 | 0.49 | 0.40 | 1.05 | 1.37 |
| Sum | 25.10 | 2.72 | 13.85 | 4.90 | 1.33 | 2.31 |

CPU is the time of the stage's processes, spread over 128 cores. Waiting is the rest of their wall time, and includes
time in which a thread was ready but had no core. The kernel's
I/O-wait counter holds 0.15 in all. It doesn't count most waiting for scratch, so we can't split waiting into I/O,
locks and memory. The script is `bench/chain/stage_split.py`.

The readout window has never run in this chain. On a full node of 128 processes (job 62947640) it takes 4.6 node-ms,
mostly CPU. The earlier estimate was 1.8. Without an output file it took 3.7 in a
second pass over the same files. Each process had only
128 events, so start-up weighs more than in production: the event loop holds about 81% of the samples.

## The idle time in tables and packaging

Packaging needs 0.49 of CPU. In the chain it took 4.89, because containers started over 218 s and half of them needed more
than 79 s to end. The second arm of the same job packaged the same events in 1.89.

We repeated packaging at full length with 48 chunks, inputs on scratch and outputs in memory. It took 1.85 with the page
cache dropped and 1.99 with 275 GiB of other files in it. So in this layout a full page cache doesn't reproduce packaging's 4.89. A
third repeat lost one container at its start, and we left it out.

Tables are different. 72% of their CPU in the chain is system time, and they were slow in both arms (6.0 and 6.8). A full
page cache made them 1.9 times slower in an [earlier test](after_geant4.md).

## Self time by function group

These are the runs of job 62947640 with all files in memory, 64 runs of 128 events. We count user time inside the event
loop. The last column scales the shares to the user CPU of the full-length runs: 5.9 for tracking and 3.8 for Pandora.

| Tracking | Share | node-ms |
|---|---|---|
| Particle writer, perigee propagation | 49.2% | 2.9 |
| Particle writer, rest | 6.0% | 0.4 |
| Track finding and fits | 9.0% | 0.5 |
| Digitisation | 6.0% | 0.4 |
| Reading the Geant4 file | 4.1% | 0.2 |
| Histograms and their fits | 3.8% | 0.2 |
| Arrow tables | 3.4% | 0.2 |
| Other ROOT writers | 2.5% | 0.1 |
| Not attributed | 16.1% | 0.9 |

| Pandora | Share | node-ms |
|---|---|---|
| Cone clustering | 21.8% | 0.8 |
| Other Pandora algorithms | 34.0% | 1.3 |
| Reading | 10.0% | 0.4 |
| Gaudi histograms | 6.7% | 0.3 |
| Writing | 4.2% | 0.2 |
| Calorimeter digitisation | 3.3% | 0.1 |
| Not attributed | 20.0% | 0.8 |

| Readout window | Share |
|---|---|
| Freeing the event | 28.3% |
| Writing | 22.0% |
| Applying the window | 19.3% |
| Reading | 19.2% |
| Not attributed | 11.1% |

For the two Python stages we used cProfile, summed over 64 runs of 128 events. It slows Python code, so these are
shares of profiled time.

| Function group | Tables | Packaging |
|---|---|---|
| Writing Parquet | 14% | 33% |
| Reading Parquet | | 8% |
| Importing modules | 24% | 15% |
| Opening ROOT files (uproot) | 20% | 30% |
| Merging contributions per particle | 13% | |

Imports and opening files happen once per run. At 1,024 events per run their shares are smaller.

## The perigee propagation

The packaged particle table needs `perigee_d0` and `perigee_z0`, so the values have to stay. The writer gets them from a
numerical propagation with field look-ups for each charged particle, while it holds a lock.
[R01](particle_writer.md) moved this work out of the lock. That doesn't reduce the CPU, and its gain on a full
node isn't established. A cheaper calculation would. We have since built one that keeps the outputs, see [the perigee page](perigee.md).

## Limits of the profile

- Files were in memory and runs had 128 events, so the shares hold for the event loop only. The
  node-ms at full length assume that the shares don't change.
- perf starts each new thread with a high sampling rate. Counts of short processes are too large, and we don't use them.
- perf lost 1,749 chunks of data in tracking.
- Call stacks were cut at 16 KiB, which explains part of the samples that aren't attributed.
- The call-stack pass of packaging didn't finish. Its CPU is 0.49.
- The Geant4 files are from before the 25.5 ns limit, so the window removes more here than it will in production.
