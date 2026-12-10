# Next targets after Geant4

We profiled the stages after Geant4 on full nodes. The chain is at 25.1 node-ms per event without the readout window.
The two largest targets are the idle time around the tables and packaging containers, and one propagation in the
particle writer of tracking.

All figures are node-ms per event. Each size is what we'd gain if the named part took no time at all, except for targets 1
and 7. Target 1 is a difference between jobs, and target 7 assumes a gain. The sizes overlap, so they can't be added.

| Rank | Target | Size | What the size is |
|---|---|---|---|
| 1 | Tables and packaging run as fast in the chain as in separate jobs | 6.5 | about 1 of this was left in the [repeat](chain_repeat.md) with the cache drop (3.6 and 1.8). 10.9 in the chain against 2.5 and 1.9 in job 62938091, which had shared input files and a fresh node. 4.4 of it is start-up, container ends and idle tails |
| 2 | The perigee of every charged particle in the ROOT particle writer | 3.3 | built, see [the perigee page](perigee.md). All CPU of the writer. Tracking also waits for 1.8, and we don't know how much of that is the writer's lock |
| 3 | The readout window inside the Geant4 job, with no extra file | 4.6 (on top of the 25.1) | the whole step, measured here at 128 events per run |
| 4 | One process up to the tables, no intermediate files (R04) | 3.2 | start-up, container ends and idle tails of three stages (2.4), and the CPU for the event files that tracking and Pandora read and write (0.8). With packaging in the same process it would be about 8 |
| 5 | Pandora's cone clustering | 0.8 | its CPU |
| 6 | The set-up script in the containers | 0.7 | 17 s per tracking run, 15 s per packaging chunk, 13 s per tables run |
| 7 | Link-time and profile-guided builds of ACTS, Pandora and k4 (R03) | 0.6 to 1.2 | 10% to 20% of the 5.9 of CPU in that code |
| 8 | Histograms that Gaudi keeps in Pandora | 0.25 | their CPU |
| 9 | Histogram fits and performance files of tracking | 0.2 | their CPU |

Part of target 4 is the same idle time as target 1. Target 7 falls to about half if the perigee is cheap, since most of the
ACTS code that runs today is this propagation.

## Where the node time goes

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
