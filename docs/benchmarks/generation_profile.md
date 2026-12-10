# Where the CPU of event generation goes

WP3, measured on 2026-12-10. The process is the golden one, rebuilt with Ninja and compiled at `-O3`
([generation on the whole node](generation_packed.md#compiler-options)). One node holds 16 runs of 16 cores side by side.
The two changes measured here keep the parton events identical as printed, for the seeds we compared. The table of targets also
names changes that need a gate or a ruling.

## Result

- The channel jobs of MadGraph hold 99.3% of the CPU used. By their own timers the loop matrix elements are 10.5% of that. Of the
  samples inside these jobs, 55% are in the routines for helicity amplitudes.
- The flags `-O3 -march=znver3 -ffp-contract=off` switch fused multiply-add off. All parton events we compared with the `-O3`
  build are identical as printed. The node time is 4.6% lower on the one node where both builds completed.
- With 24 runs on the node in place of 16, the same build costs another 2.6% less, as a mean of two nodes. That is
  26.4 node-ms per event.
- One of the six packs lost its shower in all 16 runs. The logs and a reproduction are consistent with a PDF set damaged by two downloads at once. It was a pack of the `-O3`
  reference. The set is now installed once per pack from a checked local file.
- The channel weight computes the same Born matrix element twice for part of the points. Copying the repeated ones is the next
  candidate.

## Correction to the first profile

We first took the share of each program from the number of `perf` samples. That gave 15% for shell tools and 10% for the
container file system. Both are wrong. With a requested frequency `perf` adapts the sampling period for every process, so
short processes get many samples per second of CPU, and we had not recorded the periods. The CPU counters of the runs say
something else:

| Share of the CPU time used on the node, `-O3`, job 62945517 | Node 0 | Node 1 | Node 2 |
|---|---|---|---|
| All processes of the 16 runs | 99.8% | 99.8% | 99.8% |
| Channel jobs of MadGraph (`madevent_mintMC`), by their own timers | 99.3% | 99.3% | 99.3% |
| CPU time used, of the 256 hardware threads | 90% | 89% | 89% |

So scripts, Python and the file system hold less than 1% of the CPU used. The time spent waiting is in the
node-time table below. Within `madevent_mintMC` we still use the samples to rank functions, because its jobs run for minutes.
The shares there are shares of samples. Without the recorded periods we can't say how close they are to shares of CPU.

## Ranked table by task

MadGraph times its own tasks in every channel job. The table has the mean of three nodes of job 62945517, each the sum over
the channel jobs of 16 runs (`bench/generation/gen_task_timers.py`, `task_timers_62945517.json`).

| Task | `-O3` | `-O3 -march=znver3` |
|---|---|---|
| Real emission matrix elements | 37.2% | 35.9% |
| N-body prefactor | 20.7% | 19.4% |
| Counterterms | 15.6% | 14.9% |
| Virtual matrix elements (loops) | 10.5% | 12.7% |
| Integrated counterterms | 7.7% | 7.5% |
| FxFx clustering | 3.7% | 4.6% |
| Shower subtraction | 2.1% | 2.0% |
| All other tasks | 2.5% | 3.0% |

One subprocess, gg to ttbar gg (`P0_gg_ttxgg`), holds 89% of this CPU.

## Ranked table by function

Job 62950091, one full node with `-O3`, user-space samples at a requested 5 Hz per thread. The window is the 3,366 s in which all 16 runs generate
parton events. The table is the distribution of the 4.37 million samples inside `madevent_mintMC`. The rules from symbol to group are
in `bench/generation/gen_profile_groups.py`, and `prof_o3_functions.json` has the 60 largest symbols of every group. Libraries are grouped by file.

| Functions | Share of samples |
|---|---|
| Helicity amplitudes (HELAS routines) | 55.2% |
| Born and colour-linked Born matrix elements, colour sums | 18.0% |
| Real emission matrix elements, diagrams and colour sums | 7.8% |
| Loop reduction (Ninja) | 5.5% |
| Loop coefficients | 3.7% |
| C library, dynamic loader, Fortran runtime | 2.6% |
| Code without a file name in the samples | 2.5% |
| Clustering and scales | 2.3% |
| Mathematical library | 1.6% |
| Other | 0.9% |

The function is unresolved in 6.1% of the samples, spread over the groups of the libraries and the 2.5% above. The samples are flat, so the HELAS routines are not assigned to the Born, the real emission or the loops that call them.
The loop reduction, which held the largest saving before, is now small.

## Node time

From the run logs of the same three nodes (`results/generation-o3-2026-12-10/62945517/split_o3_n*.json`):

| node-ms per event at `-O3`, mean of three nodes | |
|---|---|
| Event generation, all cores of the slot in use | 24.85 |
| Event generation, end of the run with idle cores | 1.40 |
| Slot empty | 0.95 |
| Shower and merging | 0.82 |
| Collection of events, staging, shower set-up, copy | 0.30 |

Useful work goes on in the second phase too, so the 2.4 node-ms of the second and third line are an upper limit for what better packing can save.

## What the N-body prefactor timer contains

The name is misleading. The timer covers `compute_prefactors_nbody` and `include_multichannel_enhance`. The second routine computes
the weight of the integration channel, which is the squared amplitude of one diagram over the sum of all. For that it calls
the Born matrix element again, up to four times per phase-space point:

| Call | For | Scale of the coupling |
|---|---|---|
| 1 | Born-like part | soft |
| 2 | Shower subtraction | real emission |
| 3 | Counterterms | soft |
| 4 | Real emission | real emission |

Before each of them the event loop sets the coupling and marks the stored Born amplitudes as invalid, so all are computed in
full. For the first singular region of a point, the counterterm call repeats the Born-like one, and the real emission call repeats the
one for the shower subtraction. A build that
copies such repeated evaluations is the next change to measure (branch `wp3/generation-born`).

## Build without fused multiply-add

Fused multiply-add changes the last digits of the events, and the build with it did not pass the gate
([compiler options](generation_packed.md#compiler-options)). `-ffp-contract=off` switches it off and keeps the rest of
`-march=znver3`: other instructions, among them wider vectors, and tuning for this processor. We did not measure these parts separately. Plan: `bench/generation/o3vec.plan`.

| Job, node | Build | Events out | node-ms per event | CPU of the channel jobs |
|---|---|---|---|---|
| 62960686, nid200037 | `-O3` | 129,730 | 28.84 | 851,517 s |
| 62960686, nid200037 | `-O3 -march=znver3 -ffp-contract=off` | 129,730 | 27.50 | 807,260 s |
| 62960686, nid200038 | `-O3` | shower failed | no figure | 830,319 s |
| 62960686, nid200038 | `-O3 -march=znver3 -ffp-contract=off` | 129,586 | 26.73 | 785,725 s |
| 62950091, nid200031 | `-O3 -march=znver3 -ffp-contract=off` | 129,820 | 26.53 | |
| 62950091, nid200031 | `-O3 -march=znver3` | 129,958 | 23.35 | |

The node time is 4.6% lower, from the first node alone. The CPU of the channel jobs is lower by 5.2% on the first node and by 5.4% on the second. The ledger row
has both nodes of job 62960686, 27.1 node-ms per event.

A worker of the ledger convention is one generation run. It starts, runs and ends by itself, and the rule of 1,024 events per worker is there to
spread that overhead. The smallest run of the four packs in the ledger rows has 7,992 events after the shower:

| Pack | Runs | Events after the shower, smallest and largest run |
|---|---|---|
| `o3vec_n0` | 16 | 7,992 and 8,204 |
| `o3vec_n1` | 16 | 8,004 and 8,180 |
| `dense_n0` | 24 | 7,992 and 8,204 |
| `dense_n1` | 24 | 8,004 and 8,180 |

### Identity

`bench/generation/gen_identical.py` compares two packs run by run and fails if a run, a record or a summary is missing or different.

| Compared | Parton records identical as printed | `<init>` blocks | Merged events, equal summaries |
|---|---|---|---|
| `-O3` and the new build, nid200037, job 62960686 | 280,000 of 280,000 | 16 of 16 | 129,730 of 129,730 |
| Default `-O` build (nid200069, job 62945517) and the new build (job 62950091) | 280,000 of 280,000 | 16 of 16 | 129,820 of 129,820 |

A record is the text of the event in the LHE file, optional weights included. The summaries hold quantities of the event after shower
and merging, and equal means within a relative 1e-4 (plus 1e-9 near zero), with equal event numbers. The `-O3` build and the default build are accepted under decision 0007. The new
build did not have a gate with the 17 quantities of its own. Its acceptance rests on these two comparisons.

On nid200038 there is no comparison of records, because the events of the `-O3` pack are lost. The logs of its 9,275 channel jobs are equal to those of the new build
once lines with times, paths and the process id are removed. That supports the generation, but it is a weaker check.

### One failed pack

On nid200038 the last pack, with `-O3`, generated its parton events. Then the shower ended after 0.2 s in all 16 runs (`shower_failure/o3_n1_showers.txt`).
The run script deleted the error messages and the events with the node-local directory. We found the cause from the MadGraph logs that were kept and
by reproducing it.

The image has no copy of the PDF set of the shower, `NNPDF23_nlo_as_0119_qed`. So in every container the first run that reaches the shower
downloads it from a server at CERN. The runs of a pack share the container. If a second run gets there during the download, it starts another
installation into the same file, and a set with missing members can remain. MadGraph reports success all the same. Every later
shower in that container then ends at the start with an unknown PDF set.

- In the failed pack the download of run 4 started 3.1 s after that of run 15, which took 6.3 s.
- Of the 52 packs on disk with a recorded outcome, 8 had overlapping downloads. The one failed pack is among them (`shower_failure/pdf_downloads.txt`).
- In the image, with a local server that takes 4 s, we started a second installation at seven offsets, in two sweeps. Each sweep had two damaged sets and five complete ones (`shower_failure/race.txt`, `race_2.txt`).
  With a damaged set the shower ended after 0.2 to 0.3 s, and with a complete one it ran. The offsets that fail differ between the sweeps.

The error message of the failed pack itself is gone, so this cause is inferred. Memory in use on the node was 116 GiB, the same as in the complete
pack `o3vec_n1`, and the node-local files were smaller (`62960686/o3_n1.json`, `o3vec_n1.json`).

Two changes of the run scripts follow. `gen_node.sh` takes the set from a local file, checks its SHA-256 and gives it to the container, and `gen_pack.sh` installs it
before any run starts (`bench/generation/pdfset.env`, `fetch_pdfset.sh`). A pack without a good copy doesn't start, and neither does one whose image holds other files for this set. And a run without
merged events now keeps its shower logs, its parton events and the state of the node, and ends with an error (`gen_run.sh`).

We tested both on a login node, with a wrong checksum, with a damaged set, and with one broken run in a pack of four.

For the image we propose to add the set to the recipe of `sw`. After that the run scripts can drop the extra file:

```
# after the installation of LHAPDF 6.5.5, with the SHA-256 of bench/generation/pdfset.env checked
tar -xzf NNPDF23_nlo_as_0119_qed.tar.gz -C "$(lhapdf-config --datadir)"
```

MadGraph skips the download when the directory of the set exists. It is the set that the shower card selects with `pdfcode = 1`. Other cards may need other sets.

### Against the build with fused multiply-add

Without fused multiply-add the build costs 13.6% more than with it. That is beyond the limit of 8% set in the
[plan for a second measurement](generation_packed.md#plan-for-a-second-measurement-of-marchznver3). This second
measurement, a gate with new runs, has not been made. It is on hold.

## 24 concurrent runs

At the end of a run some cores of its slot are idle, and at the end of a wave whole slots are empty. With 24 runs of 16 cores
up to 384 jobs compete for the hardware threads and fill part of this time.

We first estimated the gain with a model (`bench/generation/gen_packing_model.py`, output in `packing_model.txt`). It replays the recorded CPU of every channel
job of the 48 `-O3` runs and shares the node between the running jobs. Every layout sees each of the 48 runs equally often. The throughput of the node
at 128 and 256 busy threads is an assumption, and so are 20 s of overhead per pack. The range is over four assumptions:

| Runs on the node | Change of node-ms per event against 16 runs |
|---|---|
| 24 | -1.9 to -2.3% |
| 32, with 8 cores each | -2.6 to -2.7% |
| 32, with 16 cores each | -2.9 to -3.4% |

The absolute cost of 16 runs is about 5% too low in the model, so we use only its changes.

The measurement has the build without fused multiply-add:

| Node | 16 runs | 24 runs | Change | CPU used, 16 and 24 runs | Peak RSS, 24 runs |
|---|---|---|---|---|---|
| nid200037 | 27.50 | 26.72 | -2.8% | 89%, 92% | 97.6 GiB |
| nid200038 | 26.73 | 26.11 | -2.3% | 89%, 92% | 97.8 GiB |

The mean of -2.6% is slightly beyond the range of the model. Two nodes don't test the model to a fraction of a point.

On each node the 16 seeds that both layouts share gave 280,000 parton records identical as printed, 560,000 in all. Their 259,316 merged events have equal
summaries (`62960686/identical_24runs.json`). The other 8 runs per node have no counterpart.

A wave takes about 5,100 s in place of 3,500 s. Memory is no obstacle. The peak of 98 GiB is close to the 84 GiB of Geant4 and below the
231 GiB or more of every later stage ([chain after Geant4](chain_repeat.md)). The node has 503 GiB.

## Ranked targets

| Target | Estimate | Source of the estimate | Events | State |
|---|---|---|---|---|
| Fewer negative weights (folding, MC@NLO-Delta) | effective share of the merged events now 10%; gain not measured | [negative weights](generation_packed.md#negative-weights) | change | needs a ruling of the PI |
| Copy repeated Born evaluations | 12 to 16% less CPU in single channel jobs at `-O3` | job 62961166, `born_pairs_62961166.txt`, code in branch `wp3/generation-born` at 88c630a | same event file in 24 pairs of channel jobs | candidate, full-node run in progress |
| Fused multiply-add (`-march=znver3`) | 3.2 node-ms per event against the build without it, one node | table above | change | failed the gate with 16 of 17 quantities, on hold |
| Chunks of 200 events per channel job in place of 50 | 10% less CPU | [open point](generation_packed.md#what-was-not-checked) | change | needs the gate, the reason is unknown |
| Loop matrix elements | 10.5% of the CPU of the channel jobs, all of it an upper limit | task table | depends | no exact idea yet |

The estimates have different units and can't be added.

## Matrix elements compared at fixed points

Fused multiply-add changes more than the printed digits. With the same seeds, only 949 of 280,000 parton records are identical to the build without it. None of the
runs has an equal summary table, and 129,958 events come out in place of 129,820. A rounding difference can flip the acceptance of a point, and the
run then takes another sequence of events. This comparison shows neither a bias nor its absence. The gate result is 16 of 17 quantities
([compiler options](generation_packed.md#compiler-options)), which decision 0007 does not accept.

A comparison of matrix elements at fixed phase-space points would be a further diagnostic. It could resolve differences far below the
0.26% to 1.9% standard errors of the gate. What exists in the process as MadGraph writes it:

- `check_sa.f` in every `V0_*` directory evaluates the Born and the loop matrix element at the points in `PS.input`. It can be used as is.
- For the real emission there is no such driver. `test_soft_col_limits` evaluates it, but only to compare limits.
- Counterterms, unweighting, clustering and the shower are not covered by either.

So the test can show that a build computes the same matrix elements to a given precision. It can't show that
the events are unbiased. Whether it can stand in for the gate is a ruling for the PI. We have not run it.

## What was not checked

- The split by task and the split by function come from different jobs with different seeds.
- The profile holds user-space samples of one node per build, without the sampling periods.
- The node-time gain of the build without fused multiply-add rests on one node with both builds complete. The CPU is from two.
- The order of the packs differs between the nodes, but a drift of a node during the job would still enter each comparison.
- Seven earlier packs had overlapping downloads of the PDF set and completed. We did not check whether their set was complete.
- The in-loop rates of the ledger rows can't be recomputed to the last digit. The pack results hold the loop time rounded to 0.1 s.
