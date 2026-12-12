# Compiler profile with the electron drop

WP2, started on 2026-12-11. Decision [0012](../decisions/0012-dropped-electrons.md) drops electrons of low energy that can't leave their absorber plate. No official time with it exists yet. The
[compiler profile](retrained_profile.md) in use was trained before that option, with an older benchmark plugin. So this page has a new training with the option, and the time of the result. The prediction and the rules
date from before the first job.

## Arms

| Arm | Geant4 and DD4hep | Benchmark plugin | Electron drop |
|---|---|---|---|
| official | official build | the one of that build | off |
| newoff | new profile | new source, new profile | off |
| newon | new profile | new source, new profile | on |

All arms have the constant field and [single events](single_events.md), and the steering script of commit `000e127`. There is no arm with the drop on the profile in use: the plugin source has changed since that training, so
the compiler can't use the counts of many functions, and the comparison would favour the new build.

## Prediction

| Change | Saving, node-ms per event |
|---|---|
| official to newoff: new training alone | 0, between -0.5 and 0.5 |
| newoff to newon: the drop | 3.1, between 2.5 and 3.7 |
| official to newon: the step of the official figure | 3.1, between 2.3 and 4.0 |

The drop saved 3.64% of the CPU time in one-thread processes with an earlier build. That is the source of the 3.1. The lab lead expects about 3.

## Rules

1. Identity comes before any timing. The arm newon has to reproduce the 1,024 events with the drop from job 63023788, which were compared with the build of the gate. The arms official and newoff have to agree on 1,024 other events, at
   16 x 16 with a seed per event, and in one-thread processes with the timed libraries. One event that differs stops the job.
2. Long pools on two nodes in opposite order, with 1,024 events per process. Node time runs from the first start to the last exit.
3. The official arm has to reproduce 87.6 within 1%. If it doesn't, the cause is looked for before a figure is entered.
4. The official figure changes to newon only if it is faster than the official arm on both nodes.
5. The training events are in no identity test and no timing of this page.

## Results

Training and identity ran in job 63025169. The arm with the drop on the new build gave events bit-identical to WP9's reference of the drop
(1,024 events of run 1187). This test ran on the DD4hep with a seed per event, as WP9's reference did, and the pools on the timed DD4hep
without it. The official arm and the new build without the drop were bit-identical to each other at 16 x 16 and in processes with
one thread.

The pools ran in jobs 63025170 and 63025171, on two nodes in opposite order, with 1,024 single events per process. Every batch check found single
events. Every worker of the arm with the drop printed its count of stopped electrons, and no worker of the other arms did.

| Node-ms per event | official, node A | official, node B | new build, node A | new build, node B | with the drop, node A | with the drop, node B |
|---|---|---|---|---|---|---|
| node time | 89.0 | 87.9 | 88.4 | 87.5 | 84.1 | 83.2 |
| work | 84.7 | 84.1 | 84.5 | 83.9 | 80.2 | 79.5 |
| idle | 0.7 | 0.7 | 0.7 | 0.7 | 0.7 | 0.7 |
| start-up and exit | 2.1 | 2.0 | 2.0 | 2.0 | 2.0 | 2.1 |
| wait | 1.4 | 1.0 | 1.2 | 0.9 | 1.2 | 1.0 |

| Saving, node-ms per event | node A | node B | predicted |
|---|---|---|---|
| official to new build | 0.6 | 0.3 | 0, from -0.5 to 0.5 |
| new build to drop | 4.3 | 4.3 | 3.1, from 2.5 to 3.7 |
| official to drop | 4.9 | 4.7 | 3.1, from 2.3 to 4.0 |

Rule 3 as written is not met on node A: its official arm took 1.5% more than 87.6. On node B it took 0.3% more. All three arms were about 1%
slower on node A, in both orders. The rule was there to show a change in the official arm. A slower node moves all arms alike, and the
saving side by side is the same on both nodes. So we go on without a third node. This was decided by the project lead on 2026-12-11 at
12:00 PST.

The new figure is 83.6 node-ms per event, the mean of 84.1 and 83.2. Side by side the arm with the drop saves 4.8 node-ms against the official
arm: 4.3 from the drop and 0.45 from the new build, whose plugin source changed too. The official arm took 88.4 in the same jobs, so the official figure falls by 4.0 against
the row of 87.6.

### Why the saving is larger than predicted

The saving was above the predicted range, so two things were checked on the files of the pools before it was entered.

The arm with the drop simulated the same events, completely. In both jobs and all three arms every process ended with code 0 and wrote
all its 1,024 events. Each process had the same events, the whole golden file. The files of all arms had 4.95 to 4.98 MB per event. The
files were not read back after the pools.

The number of dropped electrons is about the same as in the study that measured 3.64% in one-thread processes:

| | Dropped electrons per event | CPU time of the loop saved |
|---|---|---|
| one-thread study, run 1184, earlier build | 526,000 | 3.64% (mean of three runs) |
| these pools, golden events, node A | 510,000 | 5.0% |
| these pools, golden events, node B | 510,000 | 5.2% |

The saving is spread over the events. For each golden event we take the mean CPU time of its 16 copies, one per process, with and without the
drop. The median ratio is 0.953 on node A and 0.951 on node B. On both nodes 80% of the events lie between 0.93 and 0.97.

The pools count the tracks and steps of electrons. Per event, the same on both nodes:

| | Electron tracks | Electron steps |
|---|---|---|
| new build without the drop | 1,001,000 | 2,768,000 |
| with the drop | 488,000 | 2,250,000 |
| removed | 513,000 | 518,000 |

So the drop removes about one electron step per dropped electron. These totals don't show which electrons were removed. That they are the
ones the rule selects rests on the identity test against the gate reference. These pools save about 2.1 µs of thread CPU time per
dropped electron, and the one-thread study 0.86 µs. A thread at 16 x 16 takes 1.7 times the CPU time per event of a one-thread process,
most likely because two threads share a core. Scaled by that factor the study would give 1.5 µs. The data can't tell where the rest comes from: the
builds, the events and the layout all differ between the two measurements. The study didn't count steps.

Tables: `results/drop-profile-2026-12-11/summary.txt`.
