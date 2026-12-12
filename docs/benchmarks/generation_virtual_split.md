# Generation: where the virtual spends its time

The CPU split after four helicities per call (`generation_cpu_split.md`) gives the virtual 3.2 node-ms per event of the
official generation. This page splits that time by call stack into MadLoop's loop numerator, the Ninja reduction and
the rest, and gives for each part the most a bit-identical change could save. Analysis only, unless one part is at
least 1.5 node-ms per event and has a bit-identical route.

## Method

The profile of `generation_born_repeats.md` (plan `bench/generation/born/born_repeats.plan`, official build, frame
pointers kept). A sample counts as virtual by the rule of `gen_born_split.py` (a frame of `BinothLHA`, `sloopmatrix`,
`ML5_`, `update_wl`, `loop_` or Ninja, or an object of Ninja, OneLOop, CutTools, Collier, IREGI or MadLoop). It is then
split by its frames, first match wins:

| Part | Rule |
|---|---|
| quadruple-precision rescue | a frame whose name starts with `mp_` or contains `_mp_` |
| Ninja reduction | a frame in `libninja` |
| scalar integrals | a frame in OneLOop (`libavh_olo`) |
| loop numerator | a frame `create_loop_coefs`, `coef_construction_*`, `update_wl_*`, `loop_ct_calls_*` or a HELAS routine under `sloopmatrix` |
| the rest | everything else: `sloopmatrix` itself (colour sums, checks), `BinothLHA`, and calls in between |

MadLoop already drops the helicities that its filter found to be zero, and the sampled-helicity entry point
(`sloopmatrixhel_thres`) computes one helicity per call. The ceiling of each route is the time of the part it would
remove, read from the profile.

## Prediction (written before the job)

Committed before job 63090818 started, in 552e43c on branch `wp3/generation-born-repeats`.

| Part | Low | Best guess | High |
|---|---|---|---|
| Ninja reduction and scalar integrals, node-ms per event | 1.0 | 1.5 | 2.0 |
| Loop numerator | 0.7 | 1.1 | 1.5 |
| Quadruple-precision rescue | 0 | 0.1 | 0.5 |
| The rest | 0.3 | 0.5 | 0.9 |

I expect no part with a bit-identical route above 1.5 node-ms: the reduction can't be skipped without changing its
results, and the numerator is already built per helicity. The best guess for the ceiling of any bit-identical route is
under 0.5 node-ms.

## Result

Profile of job 63090818 (`results/generation-born-repeats-2026-12-12/bprof2/`, PR for the Born repeats; 238,124 samples; split in
`results/generation-virtual-split-2026-12-12/virtual_split.json`). The virtual holds 18.0% of the samples, 3.0 node-ms per event of 16.9.

| Part | Share of the virtual | node-ms per event | Prediction (best guess) |
|---|---|---|---|
| Ninja reduction | 48.6% | 1.47 | 1.5 with the scalar integrals |
| scalar integrals (OneLOop) | 4.6% | 0.14 | |
| loop numerator | 36.4% | 1.10 | 1.1 |
| the rest | 10.5% | 0.32 | 0.5 |
| quadruple-precision rescue | 0.0% | 0.00 | 0.1 |

Inside the loop numerator, by frame on the stack (a sample can have more than one):

| Frame | node-ms per event |
|---|---|
| `coef_construction_*` | 1.03 |
| `update_wl_*` | 0.62 |
| `create_loop_coefs` | 0.27 |
| `loop_ct_calls_*` (counterterm vertices) | 0.06 |
| `helas_calls_ampb_*` (tree amplitudes) | 0.01 |

Entry points: the helicity-sampled `sloopmatrixhel_thres` is on the stack of 34% of the virtual samples, the summed
`sloopmatrix_thres` of 12%; the other 53% have no MadLoop frame between `BinothLHA` and Ninja, so their entry point is
unknown.

Ceilings of the bit-identical routes:

- Helicities that MadLoop filters to zero: the filter is on (`HelicityFilterLevel` 2), and `HelFilter.dat` already marks
  the zero helicities of every subprocess (for example 32 of 64 in `P0_gg_ttxuux`); in `P0_gg_ttxg` and `P0_gg_ttxgg`
  no helicity is zero. MadLoop skips the marked ones already, so this route has a ceiling of about 0.
- Reusing tree-level parts across the loop: the tree amplitudes and the counterterm vertices together take 0.07 node-ms
  per event, the ceiling of this route.
- The Ninja reduction, 1.47 node-ms, has no bit-identical route: any change to how it reduces the numerator changes
  its rounding.
- The loop filter of MadLoop (`UseLoopFilter`, off) drops loops that a numerical check finds to be zero. That drops
  terms below a threshold, which need not be exact zeros, so it is not bit-identical.

No part is at least 1.5 node-ms with a bit-identical route, so this stays an analysis. The largest bit-identical
ceiling is 0.07 node-ms. The prediction holds: under 0.5.
