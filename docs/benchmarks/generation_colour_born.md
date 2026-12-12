# Event generation: colour-linked Born calls (screen B)

Screen B of the check-in of 12 December (`Geant5_work/reviews/checkin/2026-12-12b_answer.txt`, section 1B): fuse the
colour-linked Born routines `B_SF_kkk` of one Born point into one kernel. This page measures how much of their work
such a kernel could remove. The rule from the check-in: stop if the removable work is below 2 node-ms per event.

## What the routines do

`fks_singular.f` calls `SBORN_SF(p_born, m, n, wgt)` in three places (`sbornsoft`, `bornsoftvirtual`, `getpoles`), each
inside a loop over the colour partners `m`, `n`. `SBORN_SF` selects one routine `SB_SF_kkk` per pair. That routine checks
the momenta against the last Born call and loops over the good helicities. For each it calls `B_SF_kkk`, which:

1. copies the saved Born amplitudes `SAVEAMP` (159 complex numbers in `P0_gg_ttxgg`),
2. builds the colour amplitudes `JAMP1` (Born colour flows) and `JAMP2` (colour-linked flows) through `TMP_JAMP`
   sums,
3. contracts `JAMP2` with its colour matrix `CF` and with `JAMP1`.

The colour matrix differs between routines, so step 3 is not shared. `JAMP1` is the same expression in all 17 routines
of `P0_gg_ttxgg`, and part of `TMP_JAMP` is too.

## Prediction (written before the job)

Three inputs, then the prediction.

1. Upper limit from the profile. In job 62950091 the symbols `b_sf_*` hold 10.9% of the samples in `madevent_mintMC`
   (477,722 samples, `results/generation-profile-2026-12-10/62950091/prof_o3_functions.json`). Event generation was then
   24.85 node-ms per event (`generation_profile.md`). All colour-linked Born work is therefore at most about 2.7 node-ms.
   Neither the Born copies nor helicity reuse A change these routines.
2. Shared arithmetic, from the generated code. `bench/generation/bsf/static_ops.py` counts the complex operations per
   helicity and numbers expressions by value. Suppose one kernel computed every distinct colour-amplitude expression of
   a directory once and copied `SAVEAMP` once. In `P0_gg_ttxgg` it would remove 29% of the operations. In the other
   directories with three or more final-state partons it would remove 28% to 35%
   (`results/generation-colour-born-2026-12-12/static_ops.txt`). The contraction keeps the rest.
3. Repeated calls. A routine called again with the same momenta repeats all of its work. `bornsoftvirtual` and
   `getpoles` can both run at one Born point, so some calls may repeat. I have no estimate of how many.

| Prediction, node-ms per event | Range | Best guess |
|---|---|---|
| Colour-linked Born, all work | 2.0 to 3.0 | 2.5 |
| Removable by one kernel per Born point | 0.6 to 1.4 | 0.9 |
| Whole chain, now 118.3 (`docs/hill_climb.md`) | | 117.4 |

The best guess is below 2, so I expect the screen to stop.

## Measurement

`bench/generation/bsf/count_patch.py` wraps every `CALL SB_SF_kkk` in `sborn_sf.f` with a counter and a timer
(`SYSTEM_CLOCK`). Per routine it records the calls, the calls with the same momenta as the last call of the same
routine, and the time. It writes them with the CPU time of the process to `g5bsf_<pid>_log.txt` after every 500
calls. The build is the official one (`bench/generation/official.plan`) plus the counters, and the job runs 24 runs of
2,000 events on one node (`bench/generation/bsf/bsf_count.plan`).

## Result

Job 63076939 used one node for 0.33 node-hours and merged 22,284 events. The counter files cover
97,901 s of CPU in `madevent_mintMC`, 96% of the CPU of the node (`results/generation-colour-born-2026-12-12/dynamic.txt`,
`dynamic.json`, from `bench/generation/bsf/analyse.py`).

| Colour-linked Born | Share of the CPU of the processes | node-ms per event, of 22.4 |
|---|---|---|
| All calls | 17.3% | 3.7 |
| Repeated calls: same routine, same momenta as its last call | 7.9% | 1.7 |
| Shared arithmetic of the other calls (static share times their time) | 2.8% | 0.6 |
| Removable, both rows above | 10.6% | 2.3 |

The node-ms column applies the shares, scaled by the 96%, to the official 22.4 node-ms per event. These runs are shorter
than the official ones, so the mix of channels can differ.

Per subprocess, the largest five:

| Subprocess | Share of all CPU | Share in its own processes | Calls that repeat | Routines per Born point |
|---|---|---|---|---|
| `P0_gg_ttxgg` | 16.1% | 18.3% | 45.5% | 17.00 of 17 |
| `P0_gu_ttxug` | 0.37% | 13.6% | 45.9% | 16.99 of 17 |
| `P0_ug_ttxug` | 0.36% | 13.5% | 45.8% | 16.99 of 17 |
| `P0_gg_ttxg` | 0.34% | 6.2% | 44.1% | 12.00 of 12 |
| `P0_gux_ttxuxg` | 0.03% | 11.3% | 46.0% | 16.96 of 17 |

What this shows:

- The removable work, 2.3 node-ms per event, is above the 2 node-ms rule, so by the rule the screen does not stop.
  Both parts are estimates, see the review section below.
- Most of it is not the fusion of section 1B. 45% of all calls repeat the last call of the same routine with the same
  momenta. The 4.3 million Born points made 119 million calls, about 27 per point. A point needs 15.0 routines
  on average over all subprocesses, and 17 in `P0_gg_ttxgg`. Fusing the shared colour-flow arithmetic of the other
  calls removes about 0.6 node-ms. That alone would stop the screen.
- Equal momenta don't prove equal results. A call also reads the saved Born amplitudes, which carry the strong
  coupling of the scale of the last Born call, and the helicity filter of the current FKS configuration. Whether the
  repeated calls give the same numbers has to be checked by computing them and comparing, before anything is built.
- All colour-linked Born calls take 17.3% of the CPU here, against 10.9% of the samples of job 62950091. Since that
  profile, the Born copies, helicity reuse A and the `-march=znver3` build made other parts cheaper. I have not
  checked that this explains all of the difference. Both predicted ranges in the table above were too low. The main
  reason is that the prediction had no estimate of repeated calls.

The counters add two calls of a few tens of nanoseconds to calls of 142 microseconds on average.

## Review of the measurement

One review round (`Geant5_work/reviews/pr152_bsf/astra.md`) raised two problems:

1. The timer measures elapsed time around each call (`SYSTEM_CLOCK`) and divides by the CPU time of the process.
   The node ran 24 runs of 16 jobs on 256 hardware threads, so a call can lose the processor while the clock runs,
   and the share comes out too high. A correction of 13% would put the removable work below 2 node-ms.
2. The time of the repeated calls is the mean time per call of the routine times the number of repeats, and the
   shared arithmetic is an operation count turned into time. Neither is a strict upper limit. Applied to all calls
   instead of the calls left after removing repeats, the fusion alone gives 1.1 node-ms.

The check of the repeated calls (next section) also measures the CPU time of every call and of every repeated call
with `CPU_TIME`, the CPU time of the process, so both problems are answered from the same run.

## Check of the repeated calls

Job 63077993 used one node for 0.2 node-hours. It ran the official build with `bench/generation/bsf/shadow_patch.py`
(plan `bsf/bsf_shadow.plan`), with 500 events per run. Every call is made. For each repeated call (same routine, same momenta
as its last call) the wrapper compares the following with that last call, bit for bit:
- the result and the split-order array `AMP_SPLIT_CNT`, the two outputs;
- the strong coupling `G` and `NFKSPROCESS`.

Results are in `results/generation-colour-born-2026-12-12/shadow/` (`shadow.txt`, `shadow.json`, from `shadow_analyse.py`).

| Repeated calls, all subprocesses | Count |
|---|---|
| All repeated calls | 13,152,551 |
| Result `WGT_COL` different | 4,901 |
| `AMP_SPLIT_CNT` different (counted separately) | 4,901 |
| `G` different | 4,901 |
| `G` different but the result the same | 0 |
| `NFKSPROCESS` different | 10,275,838 |

- The counters are separate, so the table supports less than a joint count would. The result `WGT_COL` was
  different exactly when `G` was different: no call had a different `G` and the same result, and both counts are
  4,901. `AMP_SPLIT_CNT` was also different in 4,901 calls, but the job did not record which ones, so they may not
  be the same calls.
- The counters do not show how the 10,275,838 calls with a different `NFKSPROCESS` overlap with the 4,901 different
  outputs. `NFKSPROCESS` selects the helicity filter `GOODHEL` and the factor `IDEN`, which the job did not compare.
  With another FKS configuration, at least 10,270,937 calls gave the same result. Since the two counts of different
  outputs may not overlap, at least 10,266,036 calls are known to have given both outputs the same.

The same run measured CPU time with `CPU_TIME`. The counter files cover 90% of the CPU of the node.

| Colour-linked Born, CPU time | Share of the CPU of the processes | node-ms per event, of 22.4 |
|---|---|---|
| All calls | 13.5% | 2.7 |
| Repeated calls | 6.0% | 1.2 |
| Shared arithmetic of the other calls (static share per subprocess) | | 0.4 |
| Removable, both rows above | | 1.7 |

With CPU time in place of elapsed time the share of all calls falls from 17.3% to 13.5%, close to the 13% the review
named. The removable work is 1.7 node-ms per event, below the rule of 2, so the screen stops. The runs here have 500
events each against 2,000 in job 63076939, so the mix of channels differs a little between the two tables.

## A cache of repeated calls

This was the design at the time of the screen. The coordinator has since approved a build, on the branch
`wp3/generation-bsf-cache` (`docs/benchmarks/generation_born_cache.md`). That build keys on the inputs of the routine
directly, the saved amplitudes `SAVEAMP` included, rather than on `G`, and it adds the split-order filter
`KEEP_ORDER_CNT`, which the routine also reads (as the second review noted). The cache would sit in `SBORN_SF`:

1. One entry per routine `SB_SF_kkk`. The key holds the Born momenta, `G`, `IDEN` and the helicity filter
   `GOODHEL(:,NFKSPROCESS)`, all compared bit for bit. The key uses the filter itself, not `NFKSPROCESS`, because 78%
   of the repeats come from another FKS configuration.
2. The stored values are the result `WGT_COL` and `AMP_SPLIT_CNT`. A hit copies both back and skips the call.
3. The saved Born amplitudes `SAVEAMP` are the remaining input. They depend on the momenta and the couplings, and the
   couplings follow `G`. A build would first run in a shadow mode that calls the routine on every hit and compares
   the outputs, as in this check, on the official layout.
4. The first point of each process (`NTRY = 1`) would run without the cache, as helicity reuse A does.

Comparing the key costs about 25 numbers and the helicity filter per call, against calls of about 100 microseconds.
