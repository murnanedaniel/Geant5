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
