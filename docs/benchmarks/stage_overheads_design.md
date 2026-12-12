# Design: start-up, container ends and idle tails of the stages after Geant4

WP8, 2026-12-12. Status: stopped after the design, with no job. Option A saves at most 0.65 node-ms per event on window files and can lose time when stages share the node; B saves at most 0.24; C loses time in the replay of its simplest rule. The page and the replay script are at the tag `stop/stage-overheads`.

On the files with the readout window (job 62972053, files in memory) the four stages take 12.33 node-ms per event. Of this, 1.94 is start-up, container ends and idle tails ([split](after_geant4_window.md), `bench/chain/stage_split.py`). On files without the window, in the official chain 62967900, the same parts are 2.32 of 13.47. This page compares three ways to cut them. Nothing here has run.

| Stage, window files | Outer | Start-up | Container end | Idle tail | Units at once |
|---|---|---|---|---|---|
| Digitisation and tracking | 4.16 | 0.39 | 0.08 | 0.04 | 64 runs, 4 threads each |
| Pandora | 4.60 | 0.14 | 0.01 | 0.31 | 64 runs, 2 processes each |
| Tables | 1.68 | 0.27 | 0.01 | 0.16 | 64 runs, 1 process each |
| Packaging | 1.87 | 0.33 | 0.02 | 0.18 | 66 chunks of 1,000 events |

## A. One container per run up to the tables (first step of R04)

Each run's container starts once and runs tracking, Pandora and the tables one after the other, with the same commands, configurations and files as now. A run moves on when its own previous step ends, without waiting for the other 63 runs. A packaging chunk starts when the tables of the runs that hold its events are written. The programs, their inputs and the order of events stay the same. A single process without intermediate files is the full R04. It needs ACTS, Pandora and the Python tables in one program, and is not part of this design.

Saved: the start-up and container end of Pandora and the tables, the container end of tracking, and the tails of the first three stages, except at the end of the chain. The three stages use different images (simulation, reco 20261127, reco 20261106) with different environment settings, so one container per run needs a combined environment first. Not saved: the spread of the per-run sums at the end, and packaging, which still runs after the last runs.

## B. Balancing Pandora's runs

Pandora's run time is 233 to 293 s on the window files, with equal runs of 1,024 events. It does not follow the input. The correlation between runs that read the same Geant4 file is 0.09, and the means per file lie within 257 to 285 s. A cost model for run sizes or order therefore has nothing to predict. What is left is smaller pieces from a queue, which adds Pandora start-ups. Three processes per run at once gave no gain earlier ([tables page](tables_waiting.md#tried-without-a-gain)).

## C. Packaging inside the tables process

The tables process would also write the published files. Most chunks of 1,000 events span two runs of 1,024 (1,280 in production), and such a chunk needs the tables of both runs. Either one process waits for the other, or a chunk is written by the later run from the files of the earlier one. Saved: the start-up, container end and tail of packaging, and part of reading the tables back.

## Prediction

For A and B, `bench/chain/pipeline_replay.py` replays the measured per-unit times of four chains (window, the same node without window, 62967900 and 62968674) in a schedule with the new dependencies. The replay assumes that a step takes as long next to steps of other stages as next to steps of its own stage. It costs 0 to 10 s for each change of step inside a container. C is an estimate from the split.

| Option | Window files | Range on the four chains | Upper limit |
|---|---|---|---|
| A | 0.34 to 0.65 | 0.27 to 0.76 | sum of the saved parts, 1.02 on window files; packaging can overlap, so this is no strict bound |
| B | 0 to 0.24 | 0 to 0.54 | about 0.31 if Pandora's total work were spread evenly over the 64 slots |
| C | unknown, can be negative | | packaging start-up, end and tail, 0.53 on window files |

The lower end of each option is below 0.8. In the replay of the window files the runs finish between 576 and 649 s, and the median is 622 s, so most packaging still runs at the end of the chain. For C, the rule that the later run writes a shared chunk gives one run three chunks, and the review's replay of it saved -2.13 on window files. C needs its own scheduling model before a prediction.

## Review

One Astra round (gpt-6.3-astra, on 3c998c8) gave BUILD: no. It reproduced the replay figures and put A at 0.3 to 0.6 on window files if the process times don't change. If each step inside a combined container keeps its current start-up, 0.21 is left. A uniform 5% slowdown of the processes when stages mix turns its saving of 0.46 into a loss of 0.09. Pandora's runs also get slower with the run number: the first group of 16 takes 256 s on average and the last 279 s. So the order of the runs matters, while the input file does not.

## Identity check

All 660 published files byte-identical (SHA-256 of the whole file) with the files of the unchanged chain on the same Geant4 files, as in job 62972053. Also: the tables of runs 0 to 15 identical by column, every published table with 65,536 rows and as many distinct event numbers, and `check_written.py` on every step.

## Limits

- One run per chain, and the per-unit times come from runs that waited for whole stages.
- Mixing stages changes what shares the cores. Tracking uses both hardware threads of a core. The tables and packaging use one core per run, and 64 tables runs leave half of the node waiting (0.64). How a mixed node behaves is not measured.
- The chain sums leave out the pauses between stages, so a pipelined chain is compared with a sum that is already favourable to the current layout.
