# New compiler profile, longer runs and the constant field

**Geant4 takes 89.3 node-ms per event with a new compiler profile and the constant field, 5.1% less than before in the same jobs. The 1,024 events of the identity test are bit-identical. With 2,048 events per process it
takes 87.7, which is a measured option and not the official figure. Since then [single events](single_events.md) brought the official figure to 87.6, and the [electron drop](drop_profile.md) with a profile trained with it to 83.6.**

WP2, started on 2026-12-11. Changes to Geant4 that should keep every event bit-identical. The official figure before them is
93.8 node-ms per event ([timing](window_timing.md)). The prediction and the rules below date from before the first job, except for rules 7 and 8 and the paragraph on files in memory. Those were added while the first job ran, before any long pool.

## The changes

1. A new compiler profile. The profile in use was trained in job 62922401, before the slab walk, the track arrays, the lean step loop, the zero-field
   driver, the late-track limit and the readout window existed. The new one is trained with all of them and with the constant field. The track
   arrays and the name order are patches to DD4hep, and the functions they change have no profile today.
   The benchmark plugin, which holds our own step loops, gets a profile as part of this change. So far it was built with the plain flags of the image, without
   link-time optimisation and without a profile. The detector plugin gets the new flags too, but it only builds the geometry.
2. The [constant field in the solenoid](constant_field.md), with 1.2% less CPU time in its own test, is switched on.
3. Longer runs: 2,048 or 4,096 events per process in place of today's 1,024.

The training run uses 512 new events, with two threads in each of 128 processes. They are in no timing pool and no identity test of this study. An earlier identity test of another build used events of the same file. The old training
run had 64 golden events and one thread per process.

## Where the node time goes today

This needs no new job. It comes from the two long pools of the arm `finish` in jobs 62961683 and 62961686:

| Part | node-ms per event | Changes with longer runs? |
|---|---|---|
| threads at work on events | 87.3 | no |
| threads without work at the end of the event loop, while others finish their last event | 2.9 | yes |
| start-up and exit of a process, 34 s | 2.1 | yes |
| wait for the last process of the node | 1.6 | partly |
| sum | 93.8 | |

So the start and the end of a run cost about 6.5 node-ms in all. The difference between node time and event loop shows only 3.6 of them, because the threads
without work are inside the event-loop figure. The wait for the last process was 2.3 in one job and 0.9 in the other.

## Prediction

| Change | Predicted saving of node time | Reason |
|---|---|---|
| new profile, with the plugins | 2%, between 0.5% and 4% | the first profile gave 10% in the screen. Most of the Geant4 code that runs is the same as in that training run |
| constant field | 1.2%, between 0.7% and 1.7% | its own timing, without the limit and the window |
| 2,048 events per process | 2.9 node-ms, between 2.4 and 3.3 | half of the two parts that a run has once, and a part of the wait |
| 4,096 events per process | 4.5 node-ms, between 3.6 and 5.0 | three quarters of the same |

Memory: the resident memory of a process was 4.78 GiB after 1,024 events. It still grew by 0.8 MB per event, more slowly than before. We expect 5.2 to 5.6 GiB
after 2,048 events. After 4,096 we expect 5.6 to 7.3 GiB. That is at most 117 GiB for the 16 processes of a node.

The event files count as memory too, because `/tmp` of the CPU nodes is a `tmpfs`. In the two pools above the peak use of the node was 170 and 171 GiB, of which the files were 76. With
4,096 events per process the files alone would take 303 GiB. Processes and system bring the sum to as much as 444 of the 503 GiB, which is too close to the limit.
Each process writes one file until it ends, so no file can be moved away earlier. The pool with 4,096 events therefore runs only after the one with
2,048 has shown how the memory grows, and with its files written to the scratch file system.

A process that dies is expected to lose all its events, because the event file is completed only at the end of the run. One process is killed in the job to test this.

## Arms

| Arm | Geant4 and DD4hep | Benchmark plugin | Constant field |
|---|---|---|---|
| base | official build | as today | off |
| constant | official build | as today | on |
| library | new profile | as today | off |
| profile | new profile | flags of Geant4 and its own profile | off |
| both | new profile | flags of Geant4 and its own profile | on |

All arms have the exact options, the limit of 25.5 ns with the rule `hit` and the window of 25 ns. All plugins are built from the same commit. Pools have 16
processes x 16 threads, pinned. The job script is `bench/jobs/retrain_node.sh`.

## Rules, written before the runs they apply to

Rules 1 to 6 and 9 date from before the first job. Rules 7 and 8 were added while it ran, before any long pool.

1. Identity first: 1,024 new events, each arm against base at 16 x 16 on the DD4hep with a seed per event. Base and `both` are also compared
   in one-thread processes with the libraries that are timed. One event that differs stops the job.
2. The build stops if a file of the benchmark plugin has no profile. Objects of Geant4 and DD4hep without a profile are counted.
3. Screen: four pools per arm on one node, 1,024 events each, in the order base, library, profile, both, then reversed, and the same again. The measure is the CPU time of the event loop.
   If `profile` saves less than 1% against base, the new profile is dropped. If it passes, but `profile` saves less than 0.3% against `library`, the plugin stays as it is.
4. The constant field goes to the long pools in any case, because it passed its own test.
5. Long pools: two nodes in opposite order, at least 1,024 events per process, node time from the first start to the last exit. The official figure changes only
   if the new arm is faster than base on both nodes.
6. Each change is reported alone, and the combination is measured. Savings are not added up.
7. The pool with 4,096 events runs only if 2,048 events save at least 1 node-ms per event on the mean of the two nodes and the memory growth is harmless. Harmless means that a straight line through the
   second half of the 2,048-event runs stays below 12 GiB per process at event 4,096, and that the CPU time per event does not rise with the length of the run.
8. The files of that pool go to a new folder on scratch that only its job uses, one node after the other. The job removes them while it still runs, after the event counts, the
   summaries and a read check of every file. If a check fails the files stay.
9. The limit is 25 node-hours for all jobs of this page.

## Identity

Job 63010600 built everything and ran the tests. Each comparison has the same 1,024 new events on both sides.

| Comparison | Events that differ |
|---|---|
| base and constant, 16 x 16 threads | 0 |
| base and library, 16 x 16 threads | 0 |
| base and profile, 16 x 16 threads | 0 |
| base and both, 16 x 16 threads | 0 |
| base and both, one-thread processes with the timed libraries | 0 |

The DD4hep with a seed per event was used for the threaded comparisons, because a threaded run of the timed DD4hep isn't reproducible. The timed libraries were therefore compared with one thread only.
Base here has the plugin built from the commit of this job. The earlier runs with 93.8 had an older one.

All files of the benchmark plugin have a profile. In Geant4 135 objects have none, and in DD4hep 129. They belong to parts that this simulation doesn't use, such as `G3toG4` and `DDDigi`.

## Screen

Four pools per arm on one node, in the same job. The errors come from the spread of the four pools.

| Arm against base | CPU time of the event loop | Node time |
|---|---|---|
| library: new profile for Geant4 and DD4hep | -1.32% (0.06) | -1.1% (0.3) |
| profile: the same and the benchmark plugin | -3.65% (0.09) | -2.6% (0.4) |
| both: the same and the constant field | -4.88% (0.11) | -3.6% (0.3) |

The new profile passes the limit of 1%. Most of its saving is in the benchmark plugin, which takes 2.4% off the arm `library`. We did not separate the
profile of the plugin from its link-time optimisation and link options. The constant field saves 1.3% on top, in line with its own test.

About a quarter of the node time of these short pools is start-up, so the node-time column says little about long runs.

## A process that is killed

One process was killed after 240 s. ROOT recovers a tree with 275 events from its file. The podio reader refuses the file, because the table `podio_metadata` is written only
at the end. The stages after Geant4 read with podio, so all events of the process are lost for the pipeline as it is. We have not tested whether the recovered events are complete.

## Long pools

Jobs 63013933 and 63013934 ran the same six pools on two nodes, in opposite order. Node time runs from the first start to the last exit.

| Arm | Events per process | Node time, node-ms per event, each node | Mean | Against base, each node |
|---|---|---|---|---|
| base | 1,024 | 94.2, 94.1 | 94.1 | |
| constant | 1,024 | 92.9, 92.8 | 92.9 | -1.4%, -1.3% |
| profile | 1,024 | 90.8, 90.9 | 90.8 | -3.7%, -3.4% |
| both | 1,024 | 89.6, 89.0 | 89.3 | -4.9%, -5.3% |
| base | 2,048 | 92.2, 92.0 | 92.1 | -2.1%, -2.2% |
| both | 2,048 | 87.9, 87.6 | 87.7 | -6.7%, -6.9% |

Base agrees with the official 93.8 within 0.4%. The new profile saves 3.3 node-ms, near the upper end of the prediction. The constant field saves 1.3 node-ms, as predicted.

## What longer runs change

| Part, node-ms per event, mean of the two nodes | both, 1,024 events | both, 2,048 events |
|---|---|---|
| threads at work on events | 83.4 | 83.8 |
| threads without work at the end of the event loop | 2.9 | 2.0 |
| start-up and exit | 2.0 | 1.0 |
| wait for the last process | 1.0 | 0.9 |
| node time | 89.3 | 87.7 |

- Twice the events save 1.6 node-ms with the new build and 2.0 with base. We predicted 2.9, so the prediction was too high.
- Start-up takes 33 s and the exit 1 s.
- The idle time at the end doesn't halve. The batches of Geant4 are a likely cause. It gives the events to the threads in batches, and the default batch is the square root of the events per thread. That is 8 events in the shorter
  runs and 11 in the longer ones. The number of events of every thread fits these batches in all pools. A thread that takes the last batch works up to three minutes longer than the others.
- With the measured times per event, a [calculation of the schedule](https://github.com/murnanedaniel/Geant5/blob/main/results/retrained-profile-2026-12-11/schedule.py) gives 2.4 to 2.8 node-ms of idle time with the default batches. The measured value is 2.9. With single events it gives about 0.65. So `/run/eventModulo 1` could save
  about 2 node-ms without longer runs. This is an estimate from a model, and the test with single events has to show whether the batches are the cause. Threads run faster while their neighbours on the same core are idle, so the real saving is smaller. The events also have to stay identical. [That test](single_events.md) has since been made. It saves 1.4 node-ms, and single events are now the official setting.

The second half of a 2,048-event run has the same input events as the first. Away from the end of the run both halves take the same CPU time, with ratios of 0.999 to 1.003 per 256 events. The last events
of every run are cheaper, because half of the threads on their cores have no work. All steps, tracks and hits double from 1,024 to 2,048 events within 0.5%.

Over the whole run the CPU time per event is higher in the longer runs. The rise is 0.4% to 0.8% in the four pairs of pools. The cheap events at the end are a smaller part of a longer run, which fits the
comparison of the two halves. Rule 7 asks for a CPU time that doesn't rise, and it makes no exception for this. As written it is not met, although the saving and the memory growth are within their limits.
Pools with 4,096 events therefore need a decision of the lab lead that goes beyond the rule.

| Resident memory of a process | GiB |
|---|---|
| after 1,024 events, mean | 4.8 |
| after 2,048 events, mean | 5.1 to 5.2 |
| at 4,096 events, from a straight line through the second half, mean | 5.8 to 6.0 |
| the same, worst process | 6.8 |

The peak use of the node was 257 GiB with 2,048 events, event files included.

## Rebuilding the profile

The profile belongs to the code. It has to be trained again when Geant4, DD4hep or the benchmark plugin change, or when an option is switched on that sends events through other code.
Otherwise the new code is compiled without counts, and the build still succeeds. Identity has to be checked again too, because every training gives another binary.

```bash
source bench/jobs/env_perlmutter.sh     # or the file of your site: image, work and scratch directories, Geant4 data
export T_TAR=<reference build>.tar T_MT_TAR=<the same, DD4hep with a seed per event>.tar       # what the new build is compared with
export T_NEW_TAR=<dir>/new.tar T_NEW_MT_TAR=<dir>/new-mt.tar T_PLUGINS=<dir>/plugins             # what the job writes
export B_INPUT=<512 events for the training> I_INPUT=<1,024 other events> G5_INPUT=<golden file> G5_SOURCES=<sources of stack/fetch_sources.sh>
export G5_EXTRA_MOUNTS=<directories of these files, separated by colons, if they are outside G5_WORK and G5_SCRATCH>
bash bench/jobs/retrain_node.sh <result dir> build identity screen
```

This takes 1.5 hours on one CPU node, of which the two builds and the training are 21 minutes. The steps are in the script: an instrumented build, the training run, and the final build in the same directories with the
counts. The final build stops if a file of the benchmark plugin has no counts.
Use new paths for every training. The script stops if one of its output files exists, so it never takes a stored build for a new one. This check was added after the build of this page, and was
tested without a full build.

The training runs the options of the official configuration. `T_EXTRA` adds options to the training and to every arm but `official` and `newoff`, and `T_EXTRA_MARK` is a pattern that every worker of those arms then has to print. No worker of the two others may print it. An option
that becomes official later goes there, as the electron drop of decision 0012 did ([page](drop_profile.md)).

| File of this build | SHA-256, first 12 digits |
|---|---|
| profile | a0e9f1887038 |
| Geant4 and DD4hep | 9b4c6a95f7b6 |
| DD4hep with a seed per event | f7792cc84cf0 |
| benchmark plugin | 4aa3b67d1592 |
