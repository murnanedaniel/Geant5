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

The best layout is 11.4 times cheaper than the Release 1 procedure in the image. Against Release 1 outside the
image it is 8.3 times cheaper. It is still above the budget of 36 node-ms for the whole chain.
It is also above the projection of 25 node-ms. That projection was made for the Release 1 process, and the process in
the image costs 35% more CPU per event (section "Levers"). For this layout the cross-section is +0.90% ± 0.59% from Release 1.
The shapes agree within the errors, which do not reach the 0.1% of the handbook. The row is accepted under
decision 0007 (section "Physics check" and the [physics gate](physics_gate.md)).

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
costs the 35%; the cause is unresolved, so 563 is the baseline for the packed rows.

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
at 9.7 thread-seconds per event. A density job with the split (`bench/generation/levers_c.plan`) was queued and did not
start before the CPU partition went down.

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

- One node per lever, one long run each. The spread between nodes is not measured.
- Why the image build costs 35% more CPU per event. A process compiled in `pr-9` itself was not built.
- The ledger row runs a process compiled in `sw:pr-8` in `sw:pr-9`. The case that this is the same code rests on the
  linkage and the Spack hashes. We did not rebuild it.
- Other values of `nevt_job`, and more runs per node with the full run size.
- The cause of the `Too many open files` failure and of the shower-split failure. Neither is reported upstream.
- We do not resolve the 0.1% of the handbook gate on jets and top pT (above).
- The reference files are Release 1 output after its splitting step, in HepMC3. The new samples are read as MadGraph
  writes them, in HepMC2. Both are read with the HepMC3 readers of the image.
- Peak RSS is a sum over processes and counts shared pages more than once. Node memory in use (208 GiB for the best
  layout) includes the work area in memory-backed `/tmp`.
- The busy-thread figure comes from the node counters. It includes the sampler (`ps` and `du` every few seconds) and
  system daemons.
- HepMC splitting into files of 1,280 events is outside the measurement. Output goes to `$PSCRATCH`.
