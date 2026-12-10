# Event generation on the whole node

Issue #14. The golden unit is generated as in ColliderML Release 1: MadGraph5_aMC@NLO, ttbar with up to two extra
jets at NLO, FxFx merging, Pythia 8 shower. One production run per node costs 411 node-ms per event, with the node 3%
busy ([generation.md](generation.md)). Here we put many runs on one node, inside the pinned image, and measure by the
ledger convention.

## Result

| | node-ms per event | Events per node-hour | Node busy | Peak RSS, node |
|---|---|---|---|---|
| Release 1, one run per node, outside the image | 411 | 8,759 | 3% | not recorded |
| Release 1 procedure, inside the image | 563 | 6,396 | 3% | 22.2 GiB |
| 16 runs per node, channels split at `nevt_job = 50`, inside the image | **49.6** | 72,639 | 71% | 163.7 GiB |
| the same layout on four nodes at once, one wave of runs each | 51.2 | 70,249 | 71% | 160.4 GiB |
| the same layout, process rebuilt with the Ninja loop library | **30.9** | 116,566 | 90% | 72.6 GiB |
| the present process in the same job, on another node | 47.8 | 75,315 | 75% | 170.1 GiB |
| the Ninja process recompiled at `-O3`, three nodes | **28.3** | 127,116 | 89% | 75.0 GiB |
| the Ninja process in the same job, on the same nodes | 30.9 | 116,477 | 90% | 74.4 GiB |

The process rebuilt with Ninja costs 35% less than the present process in the same job, on another node (section "The process
rebuilt with Ninja"). It is accepted under decision 0007: all 17 gate quantities are within two standard errors of the
Release 1 reference.

At `-O3` the Ninja process costs 8.4% less on the same nodes and gives the same events (section "Compiler options"). It is
accepted under decision 0007. With `-march=znver3` added it costs 24.5 node-ms and is not accepted, because the
cross-section is beyond two standard errors.

With the present process the best layout is 11.4 times cheaper than the Release 1 procedure in the image. Against
Release 1 outside the image it is 8.3 times cheaper. Four nodes at once give 51.2, with 46.8 to 60.4 between nodes.
For this layout the cross-section is +0.90% ± 0.59% from Release 1. The shapes agree within the errors, which do not
reach the 0.1% of the handbook. This row too is accepted under decision 0007 (section "Physics check" and the
[physics gate](physics_gate.md)).

## Setup

Image: everything runs in `ghcr.io/opendatadetector/sw:pr-9` (digest in `stack/image.env`), with MadGraph5_aMC@NLO
3.5.9, Pythia 8.313 and FastJet 3.5.0.

Process: the Release 1 process tarball was compiled outside the image and does not run in it. Building this process
in the image took about seven hours on one node in an earlier ColliderML campaign (`drift_beamspot/ttbar/v1`, image
`sw:pr-8`, Slurm job 55867363). We reuse that build. Its process definition is the one of Release 1: the same 28
subprocess directories, the same proton and jet content with b quarks, the same `loop_sm-no_b_mass` model. Its cards
are those of Release 1 apart from `req_acc_FO`, which only fixed-order runs use. Its integration grids are its own.
The integrated cross-section of the image build is 1863 ± 8 pb. Release 1 has 1855 ± 8 pb.

Is a `pr-8` build valid in `pr-9`? The compiled code links FastJet as its only non-system library. FastJet, Pythia 8
and the compilers (GCC 13.3) have the same Spack hashes in both images. The paths in the process configuration are
set to the `pr-9` installs for every run. The process is compiled once and never per run.

Per run: `bench/generation/gen_run.sh` copies the process from node-local memory (`/tmp`). It sets the Release 1
cards (`nevents`, `iseed`, `event_norm = sum`, `ptj = 20`, `Qcut = 40`, `time_shower_me_corrections = F`), the number
of cores and, for the split lever, `nevt_job`. Then it calls `bin/generate_events -oxf`, the production command. The
HepMC output and the log go to `$PSCRATCH`.

Per node: `bench/generation/gen_pack.sh` unpacks the process once to `/tmp` and runs a number of slots. Each slot
starts runs one after the other, each with its own seed and work directory, until a launch window closes. A run that
has started is always finished. `bench/generation/gen_node.sh` starts the clock before the container starts and stops
it after the container exits. So the headline contains the container start-up, the unpacking, every run and the wait
for the last run. This is the one timing convention of this page, computed by `bench/generation/gen_summary.py`.
Splitting the HepMC output into files of 1,280 events is outside, as in [generation.md](generation.md). A sampler
reads the CPU counters of the node, the summed resident memory of all processes and the size of the work area every
5 to 7 s.

Events per worker: a worker here is a run slot. In the ledger layouts every slot produced at least 8,000 showered
events, above the 1,024 of the ledger rule.

## Jobs

| Job | QOS, nodes | Content |
|---|---|---|
| 62882327 | debug, 1 | smoke test: the process runs in `pr-9`; two runs of 1,000 events |
| 62883241 | interactive, 4 | the levers, one per node, three to four hours each |

In job 62883241 two plan lines first went to one node (`srun -r` placement). The channel split at `nevt_job = 10` also
failed (below). We stopped those two nodes after about 11 minutes and restarted them with `bench/generation/levers_b.plan`.
Their clocks start at their own container start. The job script now names each node.

## Levers

One lever per node, each on top of the previous one where marked. Wall: container start to exit. Busy threads: mean
over the whole measurement, of 256. Peak RSS: the largest sample of the summed resident memory of all processes on
the node.

The launch windows differ. The Release 1 procedure and the unsplit 16 runs had 2 h (`levers.plan`). The split and the
4,375-event layouts had 2.5 h (`levers_b.plan`). A longer window spreads the wait for the last run over more events, so
part of the gain of the split over the unsplit layout can come from the window. HepMC splitting is excluded from both
baselines and from every layout here.

| Node | Runs | Events out | Wall | node-ms per event | Events per node-hour | In-loop | Busy threads | Peak RSS |
|---|---|---|---|---|---|---|---|---|
| Release 1 procedure in the image: one run of 17,500 at a time, 256 cores | 2 | 16,341 | 9,198 s | 563 | 6,396 | 6,406 | 7.7 | 22.2 GiB |
| 16 runs side by side, 16 cores each, 17,500 events per run | 26 | 211,113 | 13,669 s | 64.8 | 55,599 | 55,662 | 105 | 193.8 GiB |
| the same, channels split at `nevt_job = 50` | 32 | 259,268 | 12,849 s | 49.6 | 72,639 | 72,730 | 183 | 163.7 GiB |
| 16 runs side by side, 4,375 events per run, no split | 95 | 192,513 | 11,264 s | 58.5 | 61,526 | 61,580 | 94 | 125.8 GiB |

| Node | CPU per event (thread-s) | Run wall, median | Run wall, longest |
|---|---|---|---|
| Release 1 procedure in the image | 4.3 | 4,595 s | 5,498 s |
| 16 runs | 6.8 | 6,128 s | 11,962 s |
| 16 runs, `nevt_job = 50` | 9.0 | 5,294 s | 6,673 s |
| 16 runs, 4,375 events | 5.5 | 1,512 s | 4,401 s |

The image itself costs more. The Release 1 procedure gives 563 node-ms per event in the image and 411 outside it. Its
CPU per event is 4.3 thread-seconds, against 3.2 in Release 1. The two builds differ in their integration grids, in
their Fortran options (`-mcmodel=medium` in the image build) and in the environment. We did not test which of these
costs the 35%. A later comparison places the extra CPU in the loop amplitudes: the image process reduces them
with CutTools, the Release 1 process with Ninja (section "Follow-ups"). 563 stays the baseline for the packed rows.

Many runs side by side give a factor 8.7 against the same procedure in the image. The node is still 59% idle. Each run
spends its last channel jobs, the event collection and the shower on one or a few cores. One run took twice the median,
and the node waits for it at the end.

Splitting the channels on top of packing gives another 23%. With `nevt_job = 50` a run has about 580 channel jobs
instead of about 320. The node is busier (183 threads against 105) and the longest run is shorter. The CPU per event
rises, because a busier node runs each hardware thread slower. With `nevt_job = 10` (about 1,900 jobs per run) every
run failed with `OSError: [Errno 24] Too many open files` in the MadGraph job controller after about 550 jobs. The
open-file limit was 600,000. We did not find the cause.

Smaller runs (4,375 events instead of 17,500) give 10% against packing alone. The node is busy at the start and waits
for the slowest run at the end. Survival after merging and cross-section are unchanged (next section).

The shower in parallel (`nsplit_jobs = 4` in the shower card) does not work in MadGraph 3.5.9. The showers ran, and
then MadGraph stopped with `FileNotFoundError` for `MCatNLO/RUN_PYTHIA8_1/mcatnlo_run.log` (smoke job 62882327). We
did not pursue it. The shower is 2% of the wall time of a run in the Release 1 procedure, and in a packed node other
runs fill the cores it leaves free.

Compile once: every run copies one compiled process from `/tmp`, in about a second. MadGraph still compiles its small
Pythia 8 driver in every run, 6 to 11 s on one core in the logs. That is under 0.1% of the CPU of a run, and we left it.

## Packing density: a probe without a ledger row

At the end of job 62883241 a free node ran 40 runs side by side, in one wave. Each run had 4,375 events and 8 cores. The allocation ended
with 37 of 40 runs finished (files in `results/generation-2026-12-08/62883241/probe_dense40x8_ev4375/`). Counted to the
end of the 37th run it gave 54 node-ms per event. From the node CPU counters over that time, 180 threads were busy and
the CPU per event was 9.7 thread-seconds. Peak summed RSS was 208 GiB, and the node had 279 GiB in use.

We posit a floor near 38 node-ms per event for this process on this node, however well it is packed: 256 threads
at 9.7 thread-seconds per event. A density job ran the next day (section "Follow-ups").

## Follow-ups: the cost of the image process, node-to-node spread, packing density

The smoke test is job 62908295 (debug, one node). The measurement is job 62910565 (interactive, four nodes,
3 h 28 min). Plan:
`bench/generation/followups.plan`, run by `bench/jobs/generation_followup_job.sh`. Files:
`results/generation-followups-2026-12-09/`. Together they used 14.2 node-hours.

### Why the image process costs more CPU

The image process computes its loop amplitudes with CutTools, the Release 1 process with Ninja. Nearly all of the
extra CPU is in the loop amplitudes. We did not isolate the library as the cause: that needs the image process
rebuilt with Ninja.

What the two builds contain (`results/generation-followups-2026-12-09/build_comparison/`):

| | Release 1 process | Image process |
|---|---|---|
| MadGraph5_aMC@NLO | 3.5.8 | 3.5.9 |
| Compiler | GCC 11.3 | GCC 13.3 |
| Fortran options | `-O` | `-O -mcmodel=medium` |
| Process, model, PDF, cards | same definition and cards (section "Setup") | |
| Pythia 8 for the shower | 8.313 | 8.313 |
| Loop reduction libraries linked | CutTools, IREGI, Ninja, OneLOop, COLLIER | CutTools, IREGI |
| Reduction used per loop point (channel logs) | Ninja, COLLIER as the fallback | CutTools, quadruple precision as the fallback |

The reason is one line of the MadGraph configuration in the image: `output_dependencies = internal`. With that
setting MadGraph leaves out every reduction library it cannot copy into the process, and says so when it writes the
process. Ninja and COLLIER are installed in the image and their paths are configured. We wrote a small NLO process
(g g > t t~) in `sw:pr-9` twice: with the image default the link line is `-lcts -liregi`, and with
`set output_dependencies external` it also has `-lninja -lavh_olo -lgolem -lcollier`
(`make_opts_pr9_default.txt`, `make_opts_pr9_external.txt`).

Time per task, summed over the channel logs by `bench/generation/gen_mint_times.py`. First the two grid steps
that each build ran once, on the same random numbers. Then one run of 7,000 requested events of each build on the
same node, by `bench/generation/gen_timing.sh`. The Release 1 process runs in the Release 1 environment, then the
image process in the image, with the same cards and seed and all threads of the node offered:

| | Release 1 | Image | Ratio |
|---|---|---|---|
| Grid step 1, all tasks (CPU s) | 669,335 | 942,303 | 1.41 |
| Grid step 1, loop amplitudes | 116,719 | 440,075 | 3.77 |
| Grid step 2, all tasks | 611,666 | 711,629 | 1.16 |
| Grid step 2, loop amplitudes | 20,519 | 101,324 | 4.94 |
| Event generation, 7,000 events, all tasks | 9,365 | 14,299 | 1.53 |
| Event generation, loop amplitudes | 858 | 5,529 | 6.44 |
| Event generation, every other task | 8,507 | 8,770 | 1.03 |
| Loop points in event generation | 17,943 | 17,714 | |
| of those redone in quadruple precision | 0 | 79 | |
| CPU of the whole run per event out (`/usr/bin/time`) | 2.90 s | 4.44 s | 1.53 |

In the timing pair the image run needs 4,934 more CPU seconds in its channel jobs. Loop amplitudes are 4,671 of
them, 95%. Every other task together is 3% slower. The two builds also differ in MadGraph version, compiler,
options, environment and grids, and any of these can act on the loop amplitudes too. The two runs are not the same
workload point by point: they have 270 and 269 channel jobs and 1% apart in loop points. The ratio of the whole run is 1.53 in this pair and was 1.35 between the two 17,500-event runs
of section "Levers", which had other seeds and other nodes. We did not find out why the two ratios differ.

Suppose the loop amplitudes of the image process cost what they cost in Release 1. The run of the table would then
need 9,628 CPU seconds in its channel jobs, a third less. The process has since been rebuilt with Ninja, and needs
9,634 (section "The process rebuilt with Ninja").
The fix belongs in the image recipe (`output_dependencies = external` in the MadGraph configuration) or in the
process card (`set output_dependencies external`), followed by a new build of the process and its grids.

### Node-to-node spread

The ledger layout (16 runs side by side, 16 cores each, 17,500 requested events per run, `nevt_job = 50`) on four
nodes at once, each with its own seeds. One wave of 16 runs per node, where the ledger row refilled its slots for
2.5 h. Every run produced at least 7,964 events.

| Node | Events out | Wall | node-ms per event | Busy | CPU per event | Run wall, mean | Run wall, longest | Peak RSS |
|---|---|---|---|---|---|---|---|---|
| nid200005 | 129,322 | 6,155 s | 47.6 | 76% | 9.23 s | 5,390 s | 6,131 s | 154.9 GiB |
| nid200006 | 130,295 | 6,536 s | 50.2 | 72% | 9.19 s | 5,362 s | 6,502 s | 154.6 GiB |
| nid200007 | 129,505 | 7,825 s | 60.4 | 60% | 9.29 s | 5,541 s | 7,797 s | 156.9 GiB |
| nid200008 | 129,414 | 6,058 s | 46.8 | 79% | 9.43 s | 5,426 s | 6,023 s | 160.4 GiB |
| all four | 518,536 | 26,573 s | **51.2** | 71% | | | | |

The four nodes together give 51.2 node-ms per event (70,249 events per node-hour), against 49.6 for the one node
of the ledger row. The spread is 46.8 to 60.4. CPU per event differs by 2.6% between the nodes and the mean run
wall by 3%, so we see no sign of a difference between the nodes or of a limit from the shared file systems: each run works in node memory and
starts 8 s after the container. The spread follows the wait for the slowest run. On nid200007 one run of 16
finished 1,600 s after the next slowest. Each node had its own seeds, so we cannot tell a slow seed from a slow
node in that one run.

Where the wait comes from: a run has about 580 channel jobs. In every run the last three jobs or fewer are still
running long after the others, for a median of 6 to 8 minutes and up to 48 minutes (the run above). While all
runs are in their parallel phase the node has 240 to 247 threads busy. From the end of the first run to the end
of the median run 17 to 30 threads are busy, and from there to the end of the last run 2 to 4. We did not
identify which channel jobs these are.

### Packing density

One wave per node, 7,000 requested events per run (17,500 did not fit the rest of the job), `nevt_job = 50` unless
marked. Every run produced at least 3,129 events. These rows compare layouts at this run size and are not ledger
rows.

| Layout | Events out | Wall | node-ms per event | Busy | Busy threads while all runs are active | CPU per event | Peak RSS | Node memory in use |
|---|---|---|---|---|---|---|---|---|
| 16 runs of 16 cores (the ledger layout at this run size) | 52,056 | 4,086 s | 78.5 | 45% | 219 | 9.00 s | 138.1 GiB | 177 GiB |
| 16 runs of 16 cores, no split | 51,972 | 3,755 s | 72.3 | 43% | 172 | 7.88 s | 152.8 GiB | 192 GiB |
| 24 runs of 16 cores | 78,254 | 4,868 s | 62.2 | 56% | 241 | 8.97 s | 187.7 GiB | 238 GiB |
| 32 runs of 8 cores | 103,471 | 6,259 s | **60.5** | 61% | 253 | 9.44 s | 153.8 GiB | 213 GiB |

More runs per node help at equal run size. The layout with 32 runs costs 23% less per event than the ledger
layout at this run size. Its peak RSS is 11% higher and its node memory in use 20% higher. No layout reached 90% busy over the whole measurement. The two denser layouts have the node full while all runs
are active (241 and 253 threads). In every layout the last run ends 1,500 to 2,700 s after the first. On the
four nodes with full runs that interval was 1,000 to 3,000 s, so it did not shrink with the run size here, and it
weighs more on the short runs of this table. The ledger layout with full runs costs no more than the best layout here.

The floor of 38 node-ms per event is not reached. On the four nodes with the ledger layout the CPU per event,
spread over all threads of the node, is 36 to 37 node-ms. What remains above that is mostly the end-of-run wait.
One untested way to reduce it is more slots than the cores can serve, refilled over a long window, so that the
cores left idle by runs in their last jobs are used by other runs. The faster loop library also shortens the last
jobs (section "The process rebuilt with Ninja").

### Can two generator samples be paired? (issue 39)

By inspection of MadGraph and of the events kept in job 62910565 (`bench/generation/gen_lhe_match.py`,
`pair_match/` in the results). The matching key is the particle records of an event: identities, status, mothers,
colour lines and momenta. Weights are not in the key.

- Release 1 process against image process, same seed (the 7,000-event pair above). The number of events per
  channel is drawn in Python from the seed and the channel cross-sections, and the grids of the two builds agree
  to five to eight digits in the channels we read. No parton-level event is identical. Of the 7,000 events, 4,501 agree to
  three significant digits in all momenta. At four digits 3,726 agree, at five 2,332. So about two thirds of the
  events are the same event up to numerical differences, and the rest differ. Events can be matched at parton level, with a
  tolerance. They are not exact pairs.
- The same parton-level events through both showers. Both environments have Pythia 8.313 and the same shower
  card, and the shower reads the events in file order with one seed. Showering one LHE file in both environments
  gives both showers the same input. If the two shower builds behave the same, everything after it is paired
  event by event. We did not run it.
- Release 1 grids in the image process. The grid files are data and both builds have the same 498 channels, so
  the copy is possible. With CutTools in one build and Ninja in the other the loop amplitudes still differ in the
  last digits, so we expect matched events as in the first point and no identical ones. Not tried.
- Split against unsplit in the same image, same seeds (next section): on average 2,149 of 7,000 parton-level
  events are identical per run, 31%, with their weights. Over the 16 seeds the count is 2,027 to 2,266. From the
  MadGraph code we expect the shared events to come from channels with too few events to be split. The matching
  does not record the channel, so this is not checked.
- After the shower we expect little pairing in these cases unless the event lists are identical: the shower
  uses one random sequence for the file, so events after the first differing one get other random numbers. Not
  measured.

### Split against unsplit (issue 39)

The earlier cross-section of the split layout was above Release 1 and above the unsplit layout, each time by
about 1.5 standard errors (section "Physics check"). Two new samples:

| Comparison | Sample | FxFx cross-section | Events after merging |
|---|---|---|---|
| Split, 64 new runs of 17,500 (the four nodes above), against Release 1 (199 runs) | unpaired | -0.22% ± 0.55% | -0.01% ± 0.11% |
| Split, all 96 runs, against Release 1 | unpaired | +0.16% ± 0.45% | -0.01% ± 0.10% |
| Split, all 96 runs, against unsplit (26 runs) | unpaired | +0.62% ± 0.83% | |
| Split against unsplit, 16 runs of 7,000 each, the same 16 seeds | paired by seed | -1.84% ± 1.17% | +0.16% ± 0.34% |

The sign is not reproduced. The new split runs are 0.4 standard errors below Release 1. In the paired
sample the split layout is 1.6 standard errors below the unsplit one. With all split runs together the layout
is 0.4 standard errors from Release 1.

We also ran the gate tool on the paired samples (`bench/gate/physics_gate.py --weighted --mode generation`, unsplit
as the reference, about 52,000 events on each side). The 15 per-event quantities are all within two standard
errors. The largest is in the lowest pT bin of the particle count, at -1.07% ± 0.79%. The tool treats
the samples as unpaired. The standard errors are 0.5% to 2.7% (`pair_match/gate_split_vs_unsplit.json`).

## The process rebuilt with Ninja

The build is jobs 62917694 and 62918896. The measurement is job 62941020 on four nodes. The plan is
`bench/generation/ninja.plan`, the files are in `results/generation-ninja-2026-12-09/`.

### The build

`bench/generation/gen_build_process.sh` writes the process in `sw:pr-9` from the process card of the present build with
`set output_dependencies external` added. The run, shower, parameter, FKS and MadLoop cards are copied from the present
build and are byte-identical.

| Stage | Wall | Use of the node |
|---|---|---|
| MadGraph writes the process | 51 min | one thread |
| Compilation, 28 subprocess directories | 6 min | parallel |
| Grid step 1, 498 channels | 3.0 h | 63 threads on average |
| Grid step 2, 498 channels | 8.4 h | 49 threads on average at first, 5 in the last hours |

The second grid step ends with five channels of `P0_gg_ttxgg`, one thread each. So the build does not fit a 4 h
interactive job, and more cores do not help. MadGraph has no way to resume a grid step with the missing channels only.
`bench/generation/gen_resume_grids.py` adds one. In a test on the present process it gave back a removed channel with
identical grids. It was not needed for this build.

The image has no compiled IREGI. MadGraph then compiles it into the container's own file system, and the link fails in
the next container. The build script copies CutTools and IREGI into the process instead.

| | Ninja build | Present build |
|---|---|---|
| Cross-section from the grids | 1853 ± 8 pb | 1863 ± 8 pb |
| Grid step 1, CPU of all tasks | 679,231 s | 942,303 s |
| Grid step 1, CPU of the loop amplitudes | 112,860 s | 440,075 s |
| Grid step 1, points in quadruple precision | 2 of 1,783,193 | 7,197 of 1,781,911 |

Change for the image recipe, for the next image: `output_dependencies = external` in
`input/mg5_configuration.txt` of MadGraph, and IREGI compiled in the MadGraph installation.

### Cost

All rows are from job 62941020, one wave of 16 runs of 16 cores with `nevt_job = 50`. After the runs of 17,500
requested events the two processes changed nodes. In each pair the seeds are the same.

| Process | Requested per run | Node | Events out | node-ms per event | CPU per event | Busy | Peak RSS |
|---|---|---|---|---|---|---|---|
| Ninja | 17,500 | nid200037 | 129,850 | **30.9** | 7.15 s | 90% | 72.6 GiB |
| present | 17,500 | nid200038 | 129,800 | 47.8 | 9.19 s | 75% | 170.1 GiB |
| Ninja | 7,000 | nid200038 | 51,804 | 38.7 | 6.88 s | 69% | 61.1 GiB |
| present | 7,000 | nid200037 | 51,930 | 74.8 | 8.81 s | 46% | 127.7 GiB |

CPU per event is lower by 22% on average over the paired seeds of the first two rows. Single seeds range from 18% to
28%. The rest of the gain is a shorter wait at the end. Peak RSS is a sum over processes.

`bench/generation/gen_node_split.py` splits the node time by what each of the 16 slots does, from the time stamps of
the run logs:

| node-ms per event | Ninja | Present |
|---|---|---|
| Event generation, all cores of the slot in use | 27.4 | 34.4 |
| Event generation, end of the run with idle cores | 1.6 | 5.4 |
| Shower and merging | 0.8 | 0.8 |
| Collection of events, staging, shower set-up, copy | 0.3 | 0.3 |
| Slot empty | 0.8 | 6.9 |

The shower runs on one core while its slot holds 16. We made the same split for the four
nodes of job 62910565 (files in `node_split/`). The first row is nearly constant there, at 34.6 to 35.3 node-ms. The
empty slots vary far more. So the spread between those nodes is the
wait for the last runs.

One run with all cores of nid200040 for each process, 7,000 requested events, the seed of the earlier pair:

| CPU seconds in the channel jobs | Ninja | Present |
|---|---|---|
| All tasks | 9,634 | 14,295 |
| Loop amplitudes | 797 | 5,532 |
| Every other task | 8,837 | 8,763 |
| Loop points | 16,831 | 17,714 |
| of those in quadruple precision | 0 | 79 |

The two builds have the same cards, compiler options and code version, and differ in the libraries, the image they were
compiled in and the grids. The whole difference is in the loop amplitudes, the only task in which the reduction library
runs. This is strong evidence that the library is the cause of the extra CPU. It is not a test of the library alone,
because the grids changed too. No screen of the threshold for quadruple precision was run: with Ninja no loop point of
this run needed it.

COLLIER as the first library in place of Ninja (`MLReductionLib = 7|6|1`) gives the same 7,000 parton-level events, as
printed, at the same CPU (3.01 s per event in both).

### Physics gate

The sample is the 129,850 events of the 16 runs of the ledger row. The reference is the 102,400 Release 1 events of
the [physics gate](physics_gate.md). All 17 quantities are within two standard errors, so the process is accepted
under decision 0007 (`gate_gen_ninja16x16_nevt50_rule0007.json`).

| Quantity | Difference | Standard error |
|---|---|---|
| Particles with pT of 20 to 50 GeV, the largest in standard errors (1.8) | -2.00% | 1.10% |
| Central particles | -0.01% | 0.48% |
| Cross-section per run | +0.28% | 0.80% |
| Merging survival per run | +0.16% | 0.26% |

The standard errors of the 17 quantities are 0.26% to 1.9%. Differences below that are not resolved.

The gate was called three times:

| Call | Test sample | Cross-section per run | Other 16 quantities | Verdict |
|---|---|---|---|---|
| 1, wrong input | 32 runs of both sizes, 181,654 events | +10.35% ± 0.78% | within | not accepted |
| 2 | 16 runs of 17,500 requested events, 129,850 events | +0.28% ± 0.80% | within | accepted |
| 3 | the 32 runs of call 1 | +0.36% ± 0.68% | within | accepted |

In the first call we had averaged the printed cross-sections of runs of two sizes. MadGraph's normalisation goes as one
over the number of requested events, so the smaller runs print a value 2.5 times larger. `bench/gate/gen_per_run.py` now
scales them. The present process shows the same scaling. The second call uses only the runs of the ledger row, where the
scale factor is one. All three results are in the results directory. The reference values of the two per-run quantities come
from the 199 runs of the Release 1 production.

### Chunk size and the fixed cost of a channel job

Present process, 16 runs of 6,000 requested events with the same 16 seeds, three values of `nevt_job` one after the other
on nid200039:

| `nevt_job` | Channel jobs per run | CPU per run | Longest channel job, mean over runs |
|---|---|---|---|
| 25 | 428 | 25,142 s | 1,352 s |
| 50 | 329 | 25,029 s | 1,556 s |
| 200 | 268 | 22,388 s | 2,331 s |

- Fixed cost. From the middle to the smallest chunk the CPU grows by 1.2 ± 3.5 s per extra job. This is consistent with
  zero, and it also allows several seconds. A probe of single one-event jobs on a login node gave 0.1 to 0.4 s outside the
  physics tasks, without a loop amplitude in them. The larger value would be about 0.3% of the CPU of a full run. We
  did not measure what a process that stays alive between chunks would save.
- Larger chunks. At 200 the CPU is 10% lower than at 50. Five channels of `P0_gg_ttxgg` hold 85% of that difference (time per
  channel in `chunk_fit.json`). The number of jobs does not explain it, and we do not know the reason.
- Same events. In the one seed compared, about half of the events are shared between neighbouring chunk sizes, and 26%
  between the smallest and the largest (`match/`). A change of chunk size therefore needs the gate.
- End of the run. The longest jobs are those same `P0_gg_ttxgg` channels. Halving the chunk from 50 to 25 shortens
  the longest job by 13%. Ninja shortens it from 2,631 s to 1,226 s at 17,500 events. A time limit per channel would drop
  events of chosen channels and bias the sample.

Per-run set-up: the run card reweights for the scales (`reweight_scale = True`, nine variations), not for the PDF
(`reweight_PDF = False`), and stores no reweighting information. The reweighting step takes about 30 s of a run of more
than an hour.

### Negative weights

| Sample | Events | Negative weights | Effective share of the events |
|---|---|---|---|
| Parton level before merging, Ninja, one run | 7,000 | 40.8% | 3.4% |
| After shower and merging, Ninja | 129,850 | 33.9% | 10.3% |
| After shower and merging, Release 1 reference | 102,400 | 34.2% | 10.0% |

All weights of a sample have the same absolute value (checked event by event in the two merged samples), so the
effective share is (1 - 2f)² for a negative fraction f. For the total rate, a billion generated events have the statistical
power of about 100 million events of one sign. Per effective event the generation costs about 300 node-ms. For another
quantity the factor depends on the share of negative weights in the selected events. The later stages process every
event, so the same factor applies to their cost.

MadGraph has two settings against this. We ran neither.

- MC@NLO-Delta (`mcatnlo_delta`, Pythia 8 only) is a modified matching prescription
  ([arXiv:2002.12716](https://arxiv.org/abs/2002.12716)). Its authors find predictions consistent with MC@NLO within the
  typical matching systematics. So it changes the physics definition of the sample and needs a ruling by the PI. We did not check whether it can be combined with FxFx merging.
- Folding (`folding`, now 1, 1, 1) averages several points of the radiation variables in one event. To our
  understanding the prediction stays the same and only the distribution of the weights changes, at more CPU per event. It
  needs new grids, and we have not verified that statement. It should have a ruling too, as the events differ.

POWHEG hvq is another generator with another definition of the sample. It is noted here only as an option for the PI.

## Compiler options

Job 62945517, three nodes, 3 h 19 min. The plan is `bench/generation/o3.plan`, the files are in
`results/generation-o3-2026-12-10/`.

MadGraph compiles a process with `-O`. We recompiled the Ninja process with two other sets of options for its Fortran and C++
code. The grids, the cards and the libraries from outside the process (Ninja, CutTools, LHAPDF, Pythia) are unchanged.
Every node ran the three builds one after the other with the same 16 seeds, in another order on each node. So each
comparison is made on one node.

| Build | node-ms per event, mean | node 1 | node 2 | node 3 | Against the default, same node | CPU per event | Gate |
|---|---|---|---|---|---|---|---|
| `-O` (default) | 30.9 | 30.3 | 31.0 | 31.5 | | 7.09 s | accepted |
| `-O3` | **28.3** | 27.8 | 28.4 | 28.8 | -8.4% | 6.49 s | accepted |
| `-O3 -march=znver3` | 24.5 | 23.4 | 24.7 | 25.5 | -20.8% | 5.37 s | **not accepted** |

### Same events

| Against the default build, 48 runs | `-O3` | `-O3 -march=znver3` |
|---|---|---|
| Parton events | 840,000 | 840,000 |
| whole event record identical as printed, optional weights included | 840,000 | 2,781 |
| shared at five digits | 840,000 | 839,972 |
| Events after merging (default build 389,546) | 389,546 | 389,446 |
| Runs with equal events after merging, summaries at four digits | 48 | 2 |

`-O3` keeps every parton event. After merging we compared the summaries only, because the HepMC files are not kept. `-march=znver3` allows fused multiply-add and wider vector instructions, and the last digits change.
The shower uses one random sequence per run. After the first event with another shower history, the rest of the run
is showered with other random numbers. So we cannot count which events change their acceptance, only the net change of -100.

### Physics gate

The test samples are the 48 runs of each build, the reference is the 102,400 Release 1 events.

| Build | Test events | Quantities within | Cross-section per run | Verdict |
|---|---|---|---|---|
| `-O` | 389,546 | 17 of 17 | +0.91% ± 0.53% | accepted |
| `-O3` | 389,546 | 17 of 17 | +0.91% ± 0.53% | accepted |
| `-O3 -march=znver3` | 389,446 | 16 of 17 | +1.16% ± 0.53% | not accepted |

The cross-section of the znver3 build is 2.2 standard errors from Release 1. Here the three nodes are averaged with their
inverse variances. Weighted by events the value is +1.09% ± 0.53%, also beyond. Run by run, the znver3 build
differs from the default build by +0.08% ± 0.20%. So most of the offset is already in the default build with these
seeds. The verdict stands.

### The cross-section of the image builds

All runs in the image with at least 4,375 requested events, each seed counted once per build
(`bench/gate/gen_pooled_xs.py`), against 199 runs of Release 1:

| Runs | Number | Requested events | Difference from Release 1 | In standard errors |
|---|---|---|---|---|
| Present build (CutTools) | 312 | 3,252,125 | +0.14% ± 0.36% | 0.4 |
| Ninja build, `-O` and `-O3` | 81 | 1,239,000 | +0.82% ± 0.45% | 1.8 |
| Both builds | 393 | 4,491,125 | +0.32% ± 0.33% | 1.0 |

The errors contain 0.24% from Release 1. The two builds differ directly by 0.68% ± 0.44%, with the seeds they share treated as
one. So no offset is established, neither for the image builds together nor for the Ninja build. The pooled value does not
stay near +1%. An offset of the Ninja build alone remains possible: it was +0.28% ± 0.80% in the first 16 runs. The integral of
the absolute weights, which sets the weight of every event, is known to 0.09% in each build and differs by 0.07% between
them, so it cannot explain 0.8%. The cross-sections of the grid step go the other way: 1853 pb for Ninja and 1863 pb for the
present build, each ± 8 pb. More runs of the Ninja build would decide it.

### How often the rule rejects a good build

Decision 0007 compares 17 quantities at two standard errors each. We computed how often a build with exactly the reference
physics has at least one quantity beyond, with the correlations between the quantities taken from the runs
(`bench/gate/gen_false_rejection.py`):

| Test runs | Normal distribution with the correlations | Gate replayed on drawn runs, inverse-variance weights | The same, weights by events |
|---|---|---|---|
| 16 | 43% | 45% | 45% |
| 48 | 44% | 45% | 43% |
| 96 | 43% | 45% | 42% |

These are estimates. The first takes the correlations within one run and leaves out the small overlap between the Release 1 runs
behind the per-run values and those behind the other 15. The second replays the gate, with its errors, on runs drawn with replacement.
More events do not lower the rate, because the standard errors shrink along with the limit. A limit of about 2.9 to 3.0
standard errors would reject 5% of the good builds. The price is that a real shift must be larger to be found.
The rule is the PI's, and all verdicts on this page use it as it stands. This concerns the rejections only.

### Plan for a second measurement of `-march=znver3`

State on 2026-12-10: the first step is done, the second measurement is on hold and has no runs
([result](generation_profile.md#wider-vector-instructions-without-fused-multiply-add)).

Written on 2026-12-10, before any of its runs. First we measure `-march=znver3` without fused multiply-add
(`-ffp-contract=off`). If its events are identical to the default build, it needs no gate. The second measurement is made
only if that build loses most of the gain. We set this at more than 8% above the cost of `-march=znver3` on the same node,
which is half of the gain over `-O3`. The terms are:

- 48 new runs with `-O3 -march=znver3` in the layout of `bench/generation/o3.plan`. The first seed is 91000003 on the first node.
  Each further node adds one million. The seeds are checked against this list, and the runs get their own numbers
  (`G5_ID_OFFSET=10` for `gen_summarise.sh`).
- All 17 quantities, two standard errors, the same reference.
- The verdict is taken on all 96 runs together. The new runs alone are shown but do not decide, because judging only a new
  sample after a failure would favour a pass. The failure of the first 48 runs stays on the page.
- The per-run quantities are averaged with the requested events as weights (`gen_per_run.py --combine events`).
- No third sample. The result is reported as a measurement, and whether the build counts as accepted is the decision of the PI.

## Physics check

`bench/generation/gen_observables.cc` (HepMC3 and FastJet from the image) computes per event: the number of anti-kt
R = 0.4 jets from all stable particles except neutrinos, in two definitions; the pT of the top and of the antitop
(last copy in the record); the pT of the ttbar system. `bench/generation/gen_compare.py` compares the normalised
distributions with signed NLO weights by a chi2 over all bins with at least 100 events in both samples. It also
compares the weighted means with their errors.

The reference is 102,400 Release 1 events. They are 80 of the Release 1 HepMC files left on disk (list in
`results/generation-2026-12-08/physics/`). The FxFx cross-section that MadGraph prints after the shower is compared
run by run with the 199 runs of the Release 1 production job 43808127, and so is the fraction of events that survive
the merging. The printed cross-section scales with 1/(events requested), so runs of 4,375 events are rescaled.

Each layout is compared with Release 1 on its own. Pooled layouts would share seeds: with the seed stride used in
job 62883241, 16 seeds recur between the split and the unsplit layout, so their samples are not independent. The seed
scheme is now the first seed plus the run index, with first seeds 1,000,000 apart.

| Quantity | Release 1 | Ledger row: 16 runs, `nevt_job = 50` (32 runs, 259,268 events) | 16 runs, unsplit (26 runs, 211,113 events) | 16 runs, 4,375 per run (95 runs, 192,513 events) |
|---|---|---|---|---|
| FxFx cross-section as printed, per 17,500 requested, mean over runs | 0.08883 ± 0.00022 (199 runs) | 0.08963 ± 0.00048, +0.90% ± 0.59%, p = 0.13 | 0.08842 ± 0.00066, -0.46% ± 0.78%, p = 0.56 | 0.08906 ± 0.00063, +0.26% ± 0.75%, p = 0.72 |
| Events after merging, fraction of requested | 0.46302 ± 0.00025 (199 runs) | 0.46298 ± 0.00073, -0.01% ± 0.17%, p = 0.96 | 0.46398 ± 0.00083, +0.21% ± 0.19%, p = 0.27 | 0.46319 ± 0.00079, +0.04% ± 0.18%, p = 0.84 |
| Jets, pT > 25 GeV, \|eta\| < 2.5: chi2 / ndf of the distribution | | 5.3 / 10, p = 0.87 | 6.2 / 10, p = 0.80 | 14.7 / 10, p = 0.14 |
| Mean number of those jets | 5.081 ± 0.017 | 5.065 ± 0.010 (-0.31% ± 0.39%) | 5.063 ± 0.012 (-0.34% ± 0.40%) | 5.050 ± 0.012 (-0.60% ± 0.41%) |
| Jets, pT > 30 GeV, \|eta\| < 4.5: chi2 / ndf | | 10.7 / 10, p = 0.38 | 6.2 / 10, p = 0.80 | 9.4 / 10, p = 0.49 |
| Top pT: chi2 / ndf; mean | 130.6 ± 1.0 GeV | 6.5 / 13, p = 0.93; 129.9 ± 0.6 GeV (-0.51% ± 0.89%) | 6.8 / 13, p = 0.91; 129.5 ± 0.7 GeV (-0.85% ± 0.92%) | 6.1 / 13, p = 0.94; 129.5 ± 0.7 GeV (-0.85% ± 0.93%) |
| Antitop pT: chi2 / ndf | | 9.2 / 13, p = 0.76 | 13.0 / 13, p = 0.45 | 6.2 / 13, p = 0.94 |
| ttbar pT: chi2 / ndf; mean | 94.3 ± 0.9 GeV | 10.6 / 11, p = 0.48; 94.7 ± 0.6 GeV (+0.50% ± 1.14%) | 5.5 / 11, p = 0.90; 95.2 ± 0.6 GeV (+0.98% ± 1.18%) | 9.3 / 11, p = 0.59; 94.6 ± 0.7 GeV (+0.39% ± 1.20%) |

For the ledger layout the cross-section is 1.5 standard deviations above Release 1. Against the unsplit layout it is
+1.37% ± 0.92%, so the split itself is not resolved from zero at this size.
The shape tests give p from 0.38 to 0.93. The largest shifts are 1.5 standard deviations, in the cross-section of the ledger layout and in the jet mean of the
4,375-event layout. The ledger row
is accepted under decision 0007: all 17 gate quantities are within two standard errors of the reference. At 0.1% it is unresolved (below).
Files: `results/generation-2026-12-08/physics/compare_pack16x16_nevt50.json`, `compare_pack16x16.json`,
`compare_ev4375.json`.

Statistical power: the reference sample sets it. The mean jet multiplicity is resolved to about 0.4%, the mean top
pT to about 0.9%. For the ledger layout the cross-section is resolved to 0.6% and the merging survival to 0.17%. The 0.1% of the handbook
gate is not reached for the jet and top observables, and the Release 1 HepMC files left on disk cannot reach it.
Signed NLO weights make the errors larger than the event counts suggest.

## What was not checked

- The ledger row is one node. Four nodes at once give 51.2 node-ms per event with a spread of 46.8 to 60.4, one
  wave each (section "Follow-ups").
- Whether the Ninja build has a cross-section offset of its own (section "Compiler options"). It is +0.82% ± 0.45% now.
- Which part of the gain of `-march=znver3` comes from fused multiply-add and which from the vector instructions.
- Other compiler options in the libraries outside the process.
- The script changes made after review (failure status of the steps, the paired step in the plan) were checked on
  the stored outputs and for syntax, and were not run in a new job.
- Why the extra CPU of the image process is 53% in the timing pair and 35% in the full runs of section "Levers".
- More slots than cores with a long refill window, and the denser layouts at 17,500 events per run.
- The exact pairings of issue 39 (one LHE file through both showers, Release 1 grids in the image process).
- The ledger row runs a process compiled in `sw:pr-8` in `sw:pr-9`. The case that this is the same code rests on the
  linkage and the Spack hashes. We did not rebuild it.
- Other values of `nevt_job` with the rebuilt process. With the present process three values were compared, without
  a gate test between them.
- Why 200 events per channel job cost 10% less CPU than 50.
- The cause of the `Too many open files` failure and of the shower-split failure. Neither is reported upstream.
- We do not resolve the 0.1% of the handbook gate on jets and top pT (above).
- The reference files are Release 1 output after its splitting step, in HepMC3. The new samples are read as MadGraph
  writes them, in HepMC2. Both are read with the HepMC3 readers of the image.
- Peak RSS is a sum over processes and counts shared pages more than once. Node memory in use (208 GiB for the best
  layout) includes the work area in memory-backed `/tmp`.
- The busy-thread figure comes from the node counters. It includes the sampler (`ps` and `du` every few seconds) and
  system daemons.
- HepMC splitting into files of 1,280 events is outside the measurement. Output goes to `$PSCRATCH`.
