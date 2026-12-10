# Where the CPU of event generation goes

WP3, measured on 2026-12-10. The process is the golden one, rebuilt with Ninja and compiled at `-O3`
([generation on the whole node](generation_packed.md#compiler-options)). One node holds 16 runs of 16 cores side by side.
Only changes that keep every event are measured here. The table of targets also names changes that need a gate or a ruling.

## Result

- The channel jobs of MadGraph hold 99.3% of the CPU. Tree-level matrix elements are most of it, and the loops are 10%.
- Wider vector instructions without fused multiply-add (`-O3 -march=znver3 -ffp-contract=off`) keep every parton event of the
  `-O3` build. They save 4.6% of the node time on the node where both builds completed.
- With half as many runs again on the node, the same build saves another 2.5% on average over two nodes. The cost is then
  26.4 node-ms per event.
- The channel weight computes the same Born matrix element twice for part of the points. Copying the repeated ones is the next
  exact change to measure.

## Correction to the first profile

We first took the share of each program from the number of `perf` samples. That gave 15% for shell tools and 10% for the
container file system. Both are wrong. With a requested frequency `perf` adapts the sampling period for every process, so
short processes get many samples per second of CPU, and we had not recorded the periods. The CPU counters of the runs say
something else:

| Share of the CPU of the node | Three `-O3` packs of job 62945517 |
|---|---|
| All processes of the 16 runs | 99.8% |
| Channel jobs of MadGraph (`madevent_mintMC`), by their own timers | 99.3% |

So no CPU is to be gained in scripts, Python or the file system. Shares between functions of `madevent_mintMC` are not
affected, because its jobs run for minutes with a settled period. Only those are used below.

## Ranked table by task

MadGraph times its own tasks in every channel job. The sums are over all channel jobs of the 16 runs of one node.

| Task | `-O3` | `-O3 -march=znver3` |
|---|---|---|
| Real emission matrix elements | 37.5% | 36.2% |
| N-body prefactor | 20.8% | 19.6% |
| Counterterms | 15.7% | 15.0% |
| Virtual matrix elements (loops) | 9.9% | 12.0% |
| Integrated counterterms | 7.7% | 7.6% |
| FxFx clustering | 3.7% | 4.6% |
| Shower subtraction | 2.1% | 2.0% |
| All other tasks | 2.6% | 3.0% |

One subprocess, gg to ttbar gg, holds 89% of this CPU.

## Ranked table by function

Job 62950091, `perf` at 5 Hz per thread on a full node, share of the samples inside `madevent_mintMC` at `-O3`:

| Functions | Share |
|---|---|
| Helicity amplitudes (HELAS routines) | 55.3% |
| Born and colour-linked Born matrix elements, colour sums | 17.7% |
| Real emission matrix elements, colour sums | 7.8% |
| Loop reduction (Ninja) | 5.4% |
| Loop coefficients | 3.8% |
| No symbol | 2.5% |
| Clustering and scales | 2.0% |
| Mathematical library | 1.6% |
| C library, dynamic loader, Fortran runtime | 2.6% |
| Other | 1.2% |

The time goes into tree-level matrix elements. The loop reduction, which held the largest saving before, is now small.

## Node time

| node-ms per event at `-O3`, mean of three nodes | |
|---|---|
| Event generation, all cores of the slot in use | 24.85 |
| Event generation, end of the run with idle cores | 1.40 |
| Slot empty | 0.95 |
| Shower and merging | 0.82 |
| Collection of events, staging, shower set-up, copy | 0.30 |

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

## Wider vector instructions without fused multiply-add

Fused multiply-add changes the last digits of the events, and the build with it did not pass the gate
([compiler options](generation_packed.md#compiler-options)). `-ffp-contract=off` switches it off and keeps the wider vector
instructions. Plan: `bench/generation/o3vec.plan`.

| Job, node | Build | Events out | node-ms per event | CPU of the channel jobs |
|---|---|---|---|---|
| 62960686, nid200037 | `-O3` | 129,730 | 28.84 | 851,517 s |
| 62960686, nid200037 | `-O3`, wider vectors | 129,730 | 27.50 | 807,260 s |
| 62960686, nid200038 | `-O3` | shower failed | no figure | 830,319 s |
| 62960686, nid200038 | `-O3`, wider vectors | 129,586 | 26.73 | 785,725 s |
| 62950091, nid200031 | wider vectors | 129,820 | 26.53 | |
| 62950091, nid200031 | wider vectors and fused multiply-add | 129,958 | 23.35 | |

The CPU is lower by 5.2% on the first node and by 5.4% on the second. The ledger row is the mean of the two nodes of job
62960686, 27.1 node-ms per event.

### Identity

On nid200037 all 280,000 parton records are identical as printed, optional weights included, and the 16 runs
are equal after merging (summaries at four digits). In job 62950091 another 280,000 records are identical to those of the
default build with the same seeds. The `<init>` blocks with the cross-sections are identical too. So this build needs no gate of its own.

### One failed pack

On nid200038 the last pack, with `-O3`, generated its parton events, and then the shower ended after
0.2 s in all 16 runs. The event files and the error messages were deleted with the node-local directory, so we do not know
the cause. Its 9,275 channel jobs have the same logs as those of the other build, apart from times, so the generation itself was sound. The
`-O3` process of the first node, built by the same script, showered normally. No records of this pack could be compared.

### Against the build with fused multiply-add

Without fused multiply-add the build costs 13.6% more than with it. That is beyond the limit of 8% set in the
[plan for a second measurement](generation_packed.md#plan-for-a-second-measurement-of--marchznver3). This second
measurement has not been made. It is on hold.

## More runs than slots

At the end of a run some cores of its slot are idle, and at the end of a wave whole slots are empty. Together this is 2.4
node-ms per event. More runs than 16 fill these threads, and every run stays exactly the same.

We first estimated the gain with a model (`bench/generation/gen_packing_model.py`). It replays the recorded CPU of every channel job of the 48 `-O3` runs and shares the
node between the running jobs. It finds -2.0% for 24 runs. Even 32 runs give only -2.6%. Other assumptions on the throughput of hardware threads move both by at most 0.4
points. The model puts the cost of 16 runs at 26.5 node-ms, below the measured 28.3, so only its changes are used. The gain is small because
a hardware thread on a full node runs at about 0.43 of its speed on a nearly idle one. So an idle thread costs much less than its share.

The measurement has 24 runs of 16 cores, with the build without fused multiply-add:

| Node | 16 runs | 24 runs | Change | Busy, 16 and 24 runs | Peak RSS, 24 runs |
|---|---|---|---|---|---|
| nid200037 | 27.50 | 26.72 | -2.8% | 89%, 92% | 97.6 GiB |
| nid200038 | 26.73 | 26.11 | -2.3% | 89%, 92% | 97.8 GiB |

This agrees with the model. The 16 seeds that both layouts share gave the same 280,000 parton records on each node, and the same
merged events. A wave takes about 5,100 s in place of 3,500 s.

## Ranked targets

| Target | Expected saving, node-ms per event | Events | State |
|---|---|---|---|
| Fewer negative weights (folding, MC@NLO-Delta) | up to a factor of 3 in events needed | change | needs a ruling of the PI |
| Fused multiply-add (`-march=znver3`) | about 3 | change in the last digits | 16 of 17 gate quantities, on hold |
| Repeated Born evaluations copied | 3 to 4 | same | prototype, identical in tests on single channels |
| Larger chunks of 200 events | up to 10% of the CPU | change | needs the gate, the reason is unknown |
| Loop matrix elements | at most 2.8 | depends | no exact idea yet |

The expected savings are estimates from the tables above.

## Matrix elements compared at fixed points

A gate needs dozens of node-hours of events and can't see shifts below half a percent. A direct comparison of matrix elements at fixed
phase-space points would see relative differences of 1e-12 in seconds. What exists in the process as MadGraph writes it:

- `check_sa.f` in every `V0_*` directory evaluates the Born and the loop matrix element at the points in `PS.input`. It can be used as is.
- For the real emission there is no such driver. `test_soft_col_limits` evaluates it, but only to compare limits.
- Counterterms, unweighting, clustering and the shower are not covered by either.

So the test can show that a build computes the same matrix elements to a given precision. It can't show that
the events are unbiased, because a change in the last digits can flip the acceptance of an event. For fused multiply-add it would
support the statement that only rounding changes. Whether that replaces the gate is a ruling for the PI. We have not run it.

## What was not checked

- The split by task and the split by function come from different jobs with different seeds.
- The profile holds user-space samples of one node per build.
- The model for more slots uses the recorded CPU of the jobs of job 62945517 and one assumption on the throughput of hardware
  threads.
- The gain of the wider vectors in node time rests on one node with both builds complete. The CPU is from two.
- The order of the packs differs between the nodes, but a drift of a node during the job would still enter each comparison.
