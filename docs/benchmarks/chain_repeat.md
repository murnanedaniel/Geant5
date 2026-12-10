# The chain after Geant4, repeated with the new particle writer

We ran the four stages after Geant4 again as one chain on one node. With the new particle writer and the system
allocator in tracking they take 14.4 node-ms per event. Without these two changes they took 20.6 in the same jobs.
All published files are byte-identical between the two.
The figure is a sum of stage times, with the cached pages dropped before each stage.

The earlier figure was 25.1 ([chain page](after_geant4.md), job 62938932). The changes to tracking are on the
[perigee page](perigee.md).

## Set-up

The layout is that of job 62938932: 64 runs of 1,024 events, inputs and outputs on scratch, one stage after the other.
Each job ran the chain twice on its node, in two variants:

- reference: the current pipeline code
- new: the same, with the particle writer of the perigee page preloaded and `ARROW_DEFAULT_MEMORY_POOL=system` in tracking

Job 62952257 ran the new variant first, and job 62953715 the reference first. Before every stage the cached pages of the chain's
files were dropped. The earlier job didn't do that. The pipeline code is the one with the fix for empty calorimeter collections (9bb5c21).

## Result

Outer node-ms per event, from the first container start of a stage to its last container exit.

| Stage | New, ran first | New, ran second | Reference, ran second | Reference, ran first |
|---|---|---|---|---|
| Digitisation and tracking | 4.30 | 4.34 | 11.33 | 8.26 |
| Pandora | 4.49 (a) | 4.81 | 4.82 | 4.53 |
| Tables | 3.37 (b) | 3.92 | 4.69 | 3.99 |
| Packaging | 1.79 | 1.79 | 1.80 | 1.73 |
| Sum | 13.95 | 14.87 | 22.64 | 18.51 |
| Job | 62952257 | 62953715 | 62952257 | 62953715 |

(a) During this stage other folders on scratch were listed, archived and deleted, for about three minutes.
(b) This stage started 18 s after that deletion ended.

The mean of the two jobs is 14.41 for the new variant and 20.57 for the reference. The difference within a job is 8.69 and 3.64, so the two
changes to tracking are worth about 6. The rest of the step from 25.1 was already there in the reference. Packaging is per event of the 65,536, in 66 chunks.

The sums leave out the time between stages. In these jobs that time holds the cache drop and our checks of the output, so it isn't a figure for production.

Tracking with the new writer gave the same time in both jobs. The reference gave 8.26 and 11.33, and 9.47 in the earlier job.
We saw this spread with mimalloc on the perigee page too.

Pandora and the tables differ by up to 0.3 and 1.3 between the four chains. In both jobs the first chain on the
node was the faster one in these two stages, whichever variant it was. The disturbed Pandora stage (a) is the fastest of the four. What it would have taken without the work on scratch isn't known. We can't separate the order on the node from the load on scratch with two jobs.

## Where the time goes

Mean of the two jobs for the new variant, node-ms per event, with the earlier job below it. Packaging is per event of 66,000 here, as on the
[target page](after_geant4_targets.md).

| Stage | Outer | Start-up | CPU | Waiting | Container end | Idle tail |
|---|---|---|---|---|---|---|
| Digitisation and tracking | 4.32 | 0.38 | 4.54 | -0.69 | 0.05 | 0.05 |
| Pandora | 4.65 | 0.09 | 3.97 | 0.20 | 0.01 | 0.39 |
| Tables | 3.65 | 0.25 | 1.58 | 1.72 | 0.05 | 0.05 |
| Packaging | 1.78 | 0.34 | 0.68 | 0.64 | 0.02 | 0.11 |
| Sum | 14.40 | 1.05 | 10.77 | 1.87 | 0.13 | 0.59 |
| Job 62938932: tables | 6.01 | 0.63 | 2.22 | 2.37 | 0.20 | 0.58 |
| Job 62938932: packaging | 4.89 | 1.59 | 0.49 | 0.40 | 1.05 | 1.37 |

CPU is spread over 128 cores. Tracking now runs more than 128 threads at a time, so its waiting comes out negative.

Packaging takes 1.7 to 1.8 in all four chains, against 4.89 in the earlier job. The start-up, the container end and the idle tail
of that job are gone. The tables are 3.4 to 4.7, against 6.01. Packaging is now at the 1.9 of the separate job, and the tables are about 1 above their 2.5. So of the gap of 6.5 (target 1 on the target page) about 1 is left.
These chains differ from the earlier job in the cache drop before every stage. For the tables there is a [test](after_geant4.md#a-large-page-cache-slows-the-tables) that points to the cache. For packaging there
is none. We didn't run a chain without the drop in these jobs, so a one-off in the earlier job isn't ruled out.

## Check of the outputs

- Published files of the first 16 chunks: all 160 are byte-identical to the reference of WP3, in all four chains.
- Published files, all 66 chunks: 660 of 660 are byte-identical between the two variants, in both jobs.
- Tables of runs 0 to 15: all columns of the 80 files have the hashes of the reference, in all four chains.
- After every stage, each output file was compared in size with job 62938932 and checked for a complete end, and the logs were searched for
  write errors (`bench/chain/check_written.py`). No problem was found.

## Limits

- The new writer runs as a preloaded library. The image doesn't hold it yet ([ACTS fork pull request 4](https://github.com/murnanedaniel/acts/pull/4)).
- Two jobs, so two chains per variant.
- Both jobs dropped the cached pages before each stage. That took 1 to 17 s per stage and is not in the figures. No chain here ran without it, so we don't know whether it is needed.
- Of the 64 Geant4 input files, 48 are copies of the other 16.
- Each chain held up to 455 GB on scratch. The jobs removed it after the comparisons.
- Runs of 1,024 events; production runs have 1,280. Only ttbar without pileup.

Job script: `bench/jobs/chain_repeat_role.sh`. Results: `results/chain-repeat-2026-12-10`.
