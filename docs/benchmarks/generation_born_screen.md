# Event generation: four helicity configurations per call in the Born matrix element

The call-stack profile (`generation_born_profile.md`) puts 5.8 node-ms per event of the official generation in the HELAS
routines and the body of `BORN`, 5.2 of them in `P0_gg_ttxgg`. The coordinator approved the four-lane screen of screen A
on `BORN`: bit identity, a gate of at least 1.4x, prediction first.

## Design

`bench/generation/born/bornvec.py`, applied by `apply_bornvec.py` to `P0_gg_ttxgg/born.f` after screen A, whose lane
HELAS routines in `matrix_1.f` it reuses.

- `BORN(P,NHEL,HELL,ANS,BORNS)` evaluates one helicity configuration and, when the FKS parent is a gluon, the same
  configuration with that gluon flipped. Each of the two fills its own slot of `BORNS` from zero.
- `BORN_V` evaluates four configurations side by side: two helicities of the loop in `SBORN_SPLITORDERS` and their
  flips. Per lane, scalar and in the original order: the external wavefunctions and the currents. Then the 159
  amplitudes through the lane routines, or the saved amplitudes when the Born was already computed for these momenta.
  Then the 179 colour-flow statements and the colour sum of `BORNS` in loops over the lanes, as real arithmetic that
  follows GCC's lowering of complex operations (`cexpr.py`).
- `BORN_POST` does the rest of `BORN` for one helicity, scalar and in the original order: the stores into `SAVEAMP`,
  the sums into `AMP2` and `JAMP2`, `ANS(1)` and the colour sum of `ANS(2)`.
- `SBORN_SPLITORDERS` keeps its loop for the first two points of an FKS configuration, for FKS configurations without a
  gluon parent, and in mode `scalar`. Otherwise it lists the helicities its loop would pass to `BORN`, in order, packs
  them two per call of `BORN_V`, and then runs `BORN_POST`, its own sums and the updates of the helicity filter in the
  original order.
- The script refuses `BORN`, `SBORN_SPLITORDERS` or colour sums that differ from the expected form. The same template
  holds in all 28 subprocesses; only `P0_gg_ttxgg` is changed.

## Method

The coordinator accepted a comparison inside the runs instead of replayed points. Plan
`bench/generation/born/born_screen.plan`, one node, the official build with the change, 24 runs of 500 events with the
seeds of job 63082413, three packs set by `G5BV_MODE`:
1. `check`: on every point that reaches the new code, the vector path runs, its outputs are kept aside, the state is
   restored, the scalar path runs and its outputs are kept. `SAVEAMP`, `AMP2`, `JAMP2`, the helicity filter and `ANS`
   are compared bit for bit.
2. `vec`: the vector path only. The 24 LHE files are compared with those of the build without the change from job
   63082413, same seeds.
3. `time`: blocks of 100 points alternate between the two paths in each process, so neither path runs call by call
   between calls of the other. `CPU_TIME` times the helicity loop of `SBORN_SPLITORDERS` for each path.

Counters go to `g5bv_<pid>_log.txt` in each channel directory (kept with the channel logs).

## Prediction (written before the job)

| Prediction | Low | Best guess | High |
|---|---|---|---|
| Points with any output that differs (check) | 0 | 0 | 0 |
| LHE files that differ (vec) | 0 | 0 | 0 |
| Time per point, scalar over vector path (time) | 1.8x | 2.1x | 2.6x |
| Share of the Born matrix element of `P0_gg_ttxgg` that reaches the new code | 70% | 80% | 90% |
| Saving, node-ms per event of 18.5 | 1.5 | 2.1 | 2.8 |

- The ratio should fall below the 2.56x of screen A: the currents run per lane without the cache of helicity reuse A,
  and the stores, the sums into `AMP2` and `JAMP2` and the colour sum of `ANS(2)` stay scalar.
- The saving is 5.2 node-ms x the share that reaches the new code x (1 - 1/ratio). The first two points of each FKS
  configuration and the configurations without a gluon parent stay scalar.
- The gate is 1.4x on the time per point.

## Result

Job 63083843, one node, 38 minutes, 0.63 node-hours, shared with the second Born-cache variant
(`generation_born_cache.md`). The build log shows the change applied (63 current definitions, 159 amplitudes, 179
colour-flow statements). All runs of all packs succeeded. Counters: `results/generation-born-screen-2026-12-12/*.counters.json`
(`born/bv_analyse.py`); LHE comparison: `lhe_compare.txt`.

| Pack | Points that reach the new code | Result |
|---|---|---|
| check | 9,510,300 recorded | 0 recorded points with any output different, in all five outputs |
| vec | 9,510,300 | 24 of 24 LHE files identical to the build without the change (job 63082413) |
| time | 4,781,900 vector, 4,728,400 scalar | 0.311 ms against 0.475 ms per point: 1.53x |

- The vector path gives the same outputs as `BORN`, bit for bit, on every recorded point of the check pack, and the same
  events. The counters were written every 100 points, so up to 99 points at the end of each process are not in the
  count. The code now also writes them at once after a difference, and writes none in the plain vector mode.
- The ratio passes the gate of 1.4x and falls below the predicted range.
- The scalar helicity loop takes 23.9% of the node CPU, 4.4 node-ms per event, against 5.2 for the Born matrix element of
  `P0_gg_ttxgg` in the profile. The prediction of the share that reaches the new code, 70% to 90%, holds at 85%.
- Saving: the difference of the times per point over all points of a pack is 1,561 s of CPU. Against the node CPU of
  the pack with the vector path plus that saving, it is 8.3% of the node CPU, 1.53 node-ms per event of 18.5. Against
  the node CPU of the build without the change in job 63082413, on another node, it is 8.0%, 1.48 node-ms.

| Prediction | Low | Best guess | High | Measured |
|---|---|---|---|---|
| Points with an output different (check) | 0 | 0 | 0 | 0 |
| LHE files different (vec) | 0 | 0 | 0 | 0 |
| Time per point, scalar over vector | 1.8x | 2.1x | 2.6x | 1.53x |
| Share that reaches the new code | 70% | 80% | 90% | 85% |
| Saving, node-ms per event | 1.5 | 2.1 | 2.8 | 1.48 to 1.53 |

The ratio is lower than predicted. The likely reasons, which the job did not measure separately: the currents run per lane without a
cache, and the stores into `SAVEAMP`, the sums into `AMP2` and `JAMP2` and the colour sum of `ANS(2)` stay scalar. The
next steps, if wanted, are the colour sum of `ANS(2)` in lanes (it starts from zero in each call of `BORN`) and a cache
of the currents as in helicity reuse A.

## Official layout: design and prediction (written before the job)

Plan `bench/generation/born/born_official.plan`, the design of job 63078822 (`generation_helicity_simd.md`):
- two nodes, 24 runs of 10,000 events per pack;
- the official build with A and four helicities per call in the real emission (`hv`), and with this change on top in
  vector mode (`bv`), the same seeds for both on a node;
- the packs in opposite order on the two nodes;
- all LHE files compared with `cmp`;
- the mean core clock and the node's power counters sampled every 30 s (`#power`).

The vector mode writes no counters. The cache of colour-linked Born calls would have joined only if its third variant
passed its gate; it did not (`generation_born_cache.md`), so the plan has two builds.

The screen measured a saving of 1.48 to 1.53 node-ms per event in CPU time, on one node with short runs. In the
official layout two processes share each core, and the lane code may gain less from the second thread, as it did for
the real emission: job 63078822 saved 17.3% of the wall time against about 19.6% of the CPU time per event. The clock
may also fall by
1% to 2% with the lane code.

| Prediction | Low | Best guess | High |
|---|---|---|---|
| Node time per merged event, `bv` over `hv` | 0.96 | 0.92 | 0.89 |
| Generation, node-ms per event saved | 0.7 | 1.5 | 2.0 |
| Generation, from 18.5 node-ms per event | 17.8 | 17.0 | 16.5 |

All 48 LHE files should be identical between `hv` and `bv`. Expected cost about 2.8 node-hours of the 4 allowed.

## Official layout: result

Job 63085604 used 3.10 node-hours on two nodes (`results/generation-born-screen-2026-12-12/official/`). All 96 runs
succeeded.

| Node | Build | Order | Merged events | Wall, s | node-ms per merged event | CPU s per merged event |
|---|---|---|---|---|---|---|
| 0 | A and four helicities per call (`hv`) | first | 111,233 | 2,146 | 19.29 | 4.049 |
| 0 | `hv` and the Born screen (`bv`) | second | 111,233 | 2,002 | 17.99 | 3.752 |
| 1 | `hv` and the Born screen (`bv`) | first | 111,029 | 2,093 | 18.85 | 3.878 |
| 1 | A and four helicities per call (`hv`) | second | 111,029 | 2,349 | 21.15 | 4.172 |

- With the change the wall time of the pack is 0.933 and 0.891 times that without it, a mean of 0.912. The prediction
  was 0.92, with a range of 0.89 to 0.96.
- The two nodes differ by 4.2 percentage points, more than the 0.6 of job 63078822. On each node the build that ran
  second has the less favourable ratio, which fits a penalty on the second pack; two nodes cannot show that the order
  is the cause. The mean over both orders is the figure used. The CPU time per event agrees better: 0.927 and 0.930.
- All 48 LHE files are identical between the two builds (`lhe_compare.txt`).
- Applied to the official 18.5 node-ms per event, generation becomes 16.9, a saving of 1.6 node-ms, inside the
  predicted range. The whole chain goes from 114.4 to 112.8.

Clock and power, sampled every 30 s without the first and last 2 minutes of each pack (`power_summary.txt`):

| Node | Build | Mean core clock, MHz | Node power, W | Node energy of the pack, kJ |
|---|---|---|---|---|
| 0 | `hv` | 2,531 | 726 | 1,540 |
| 0 | `bv` | 2,490 | 722 | 1,414 |
| 1 | `bv` | 2,467 | 718 | 1,495 |
| 1 | `hv` | 2,501 | 702 | 1,640 |

With the change the core clock is 1.4% to 1.6% lower; the node power is about the same, and the energy per pack falls
with the wall time. The energy is the difference of the node energy counter over the pack, scaled to its wall time.
The run JSONs carry the commit with `-dirty`, because the job writes its results into the work tree.
