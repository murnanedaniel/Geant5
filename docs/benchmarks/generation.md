# Event generation cost

One golden event costs 411 node-ms to generate, and 3.2 CPU seconds. The node is 3% busy while it does so.

The hill climb had no number for event generation. This page gives it for the golden unit as ColliderML produced
it: ttbar at 14 TeV with MadGraph5_aMC@NLO 3.5.8, showered with Pythia 8 through the MadGraph interface. The
process is `p p > t t~` with up to two extra jets at NLO, merged with FxFx (`ickkw = 3`, `ptj = 20`, `Qcut = 40`).

## How ColliderML generates

One generation run is one node. The compiled process and its integration grids come from an earlier, one-off
`madgraph_init` step. A run unpacks that tarball, sets the number of events and the seed, and calls
`bin/generate_events -oxf`. The process is not recompiled and the grids are not rebuilt. The run generates the
events, compiles the small shower driver (MCatNLO for Pythia 8), and showers. Release 1 asked
for 17,500 events per run. FxFx merging rejects a little more than half of them in the shower.

## Archived production job

The Release 1 job (Slurm 43808127, 2025-10-10, 200 nodes, one run per node) left a log with a time stamp on every
line. From it, for the 198 runs that completed:

| | |
|---|---|
| Events requested per run | 17,500 |
| Events out per run, mean | 8,103 (46%) |
| Run time, start of `generate_events` to end of the HepMC split | mean 2,858 s, median 2,816 s, range 2,404 to 3,512 s |
| Start of the shower, median | 2,657 s |
| Events out in total | 1,604,358 |
| Node-ms per event, counting each node until its run ended | 353 |
| Events per node-hour | 10,200 |
| Node-ms per event, counting all 200 nodes until the last run ended | 438 |

About 93% of a run is matrix-element event generation, which MadGraph runs on all 256 hardware threads. The shower
and the HepMC split take the last three to four minutes, on one core.

These figures are read from a log. They were not produced by `bench/` and do not enter the ledger.

## Measured run

`bench/generation/gen_ttbar_release1.sh` repeats one production run on one otherwise idle Perlmutter CPU node (job
62876519): the same process tarball, the same cards, the same command, 17,500 events requested. A sampler reads the
node's CPU counters every 5 s.

| | Measured run | Archived job, mean of 198 runs |
|---|---|---|
| Events out | 8,116 (46.4%) | 8,103 (46.3%) |
| Wall time of the run: `generate_events` with its environment set-up | 3,302 s | 2,858 s |
| Wall time of `generate_events` itself (`/usr/bin/time`) | 3,294 s | |
| Unpacking the process tarball to scratch | 33.5 s | not recorded |
| Node-ms per event, tarball staging included | **411** | |
| Node-ms per event, without staging | 407 | 353 |
| Events per node-hour, staging included | 8,759 | |
| Events per node-hour, without staging | 8,848 | 10,200 |
| CPU seconds per event | 3.2 | not recorded |
| Busy hardware threads, mean over the run | 7.9 of 256 (3.1%) | not recorded |
| Largest process | 0.47 GiB | |
| HepMC output, gzip | 41 kB per event | |

The ledger row is the staged figure, 411 node-ms per event. It uses the wall time of the wrapper (`generate_events` with its
environment set-up, 9 s longer than `generate_events` itself) and adds the staging. The timing boundary:
unpacking the tarball, the environment set-up and `generate_events` are inside. Splitting the HepMC output into files of 1,280 events, which production does after
each run, is outside, and so is the one-off `madgraph_init`.

Inside `generate_events`, from the time stamps of its log:

| Phase | Wall time | Busy threads, mean |
|---|---|---|
| Matrix-element event generation | 3,118 s | 8.2 |
| Collecting events, reweighting, preparing the shower | 31 s | about 1 |
| Compiling MCatNLO for Pythia 8 | 22.6 s | about 1 |
| Shower and FxFx merging | 113 s | 1.0 |

(The result file has two phases only. Its `matrix_elements` phase of 3,172 s runs up to the start of the shower and
so contains the collection and the 22.6 s compilation.)

The measured run is 16% slower than the archive mean and inside the archive's range (2,404 to 3,512 s). We ran it
once.

![Node use during one generation run](img/generation_utilisation.png)

## Where the time goes

MadGraph splits the event generation into 323 jobs, one per integration channel, and runs each on one core. The
number of events a channel has to produce follows its share of the cross-section. Most channels finish within
seconds. Six run for more than a quarter of an hour, and the last one runs alone for the final ten minutes of
the matrix-element phase. The wall time of the run is the time of that one job, on a node with 256 hardware threads.
The shower then runs on one core.

So the node-hours go to waiting. The CPU work is 3.2 seconds per event.

This next figure is a projection and was not measured: if that CPU work were spread perfectly over the 128 physical cores of a node,
with no loss from sharing the node, it would be 25 node-ms per event. No packing has been run, and real packing
will not be perfect.

## What this means for the hill climb

- Generation, as produced, costs more than stock Geant4 (411 against 258 node-ms per event, both by the ledger
  convention; the Geant4 figure is the long run of the baseline). The pivot
  question of milestone M1 has its answer: Geant4 is not the dominant term once generation is counted.
- Nearly all of that cost is idle cores. Two changes need no new physics and are the obvious first tests: run many
  generation runs side by side on one node (the largest process needs 0.47 GiB), or split the heavy channels into
  several jobs (`nevt_job` in the run card). Both were tried later, in the pinned image: 49.6 node-ms per event with
  16 runs per node and `nevt_job = 50`, against 563 for one run per node in the image, see
  [generation on the whole node](generation_packed.md). That row is pending its physics gate.
- Even the projected 25 node-ms per event is two thirds of the 36 node-ms budget for the whole chain.
  The matrix-element cost itself has to come down as well, or the budget has to say what it assumes for generation.
- FxFx merging discards 54% of the showered events. The CPU figure above already includes that loss.

## Channels without virtual events

Three of the 498 channels never write an event of the virtual part with the grids we use. Their stored virtual cross-section is zero: the first iteration of the second grid step had no
virtual evaluation, and the code doesn't update the sum after that. The grid files of the process in the pinned image have this zero, and the first grid step of the same channels gives the missing size.

| Channel | Virtual part in the first grid step, absolute, pb |
|---|---|
| gg to ttgg, 61 | 4.39 |
| uu̅ to ttgg, 38 | 0.028 |
| gg to ttuu̅, 5 | 0.0025 |

Together this is 0.04% of the absolute cross-section of 10,467 pb. The mean of the virtual part is also in the events of the other part, through an approximation that the grid step fits. What is missing is the difference
to this approximation, which has both signs. In the largest channel its signed sum was -0.9 ± 0.7 pb, against 1,853 pb in total. We leave it as it is.

## What was not checked

- One measured run. The archive gives the run-to-run spread of the wall time only.
- No peak memory of the node was recorded. The result has the largest single process (0.47 GiB) and nothing on
  the sum over the 256 processes that run at the start.
- The result file records the exact commit of the suite (`git_commit`, 4c94b35). That commit is on `main` and is
  not tagged.
- The run uses the Release 1 environment (MadGraph 3.5.8 on the shared file system, an LCG 107 view), not the
  pinned image. The image ships MadGraph 3.5.9, but the process tarball compiled outside it does not run inside
  it, and compiling this process in the image takes hours. Not attempted.
- The one-off cost of compiling the process and building the integration grids (`madgraph_init`) is left out. It is
  paid once per campaign.
- CPU time comes from the node's counters, so it includes anything else that ran on the node (the sampler itself
  and system daemons). `/usr/bin/time` on the MadGraph process tree gives the same figure within 1%.
- Splitting the HepMC output into files of 1,280 events, which production does after each run, is not included.
- Utilisation is counted against 256 hardware threads. Against the 128 physical cores it is 6.2%.
