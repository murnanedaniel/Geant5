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

| Part | Low | Best guess | High |
|---|---|---|---|
| Ninja reduction and scalar integrals, node-ms per event | 1.0 | 1.5 | 2.0 |
| Loop numerator | 0.7 | 1.1 | 1.5 |
| Quadruple-precision rescue | 0 | 0.1 | 0.5 |
| The rest | 0.3 | 0.5 | 0.9 |

I expect no part with a bit-identical route above 1.5 node-ms: the reduction can't be skipped without changing its
results, and the numerator is already built per helicity. The best guess for the ceiling of any bit-identical route is
under 0.5 node-ms.
