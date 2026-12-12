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
| multiple-precision code | a frame whose name starts with `mp_` or contains `_mp_` |
| Ninja reduction | a frame in `libninja`, or the wrapper `ninja_*` that MadLoop calls (rule added after the review, see below) |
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

Profile of job 63090818 (`results/generation-born-repeats-2026-12-12/bprof2/`, PR for the Born repeats; 238,124 samples;
split in `results/generation-virtual-split-2026-12-12/virtual_split.json`). The virtual holds 18.0% of the samples, 3.0
node-ms per event of 16.9.

| Part | Share of the virtual | node-ms per event | Prediction (best guess) |
|---|---|---|---|
| Ninja reduction | 50.4% | 1.53 | 1.5 with the scalar integrals |
| scalar integrals (OneLOop) | 4.6% | 0.14 | |
| loop numerator | 34.6% | 1.05 | 1.1 |
| the rest | 10.4% | 0.32 | 0.5 |
| multiple-precision code | 0.0% | 0.00 | 0.1 (as "rescue") |

The first version of the split put the calls of the MadLoop wrapper `ninja_*` from `loop_ct_calls_*` into the loop
numerator; they are calls of the reduction, so the rule now counts them there. That moved 0.06 node-ms and puts the
Ninja reduction at 1.53, above 1.5. The prediction named the `mp_` part a rescue; the eight samples in it are code that
MadLoop also runs in ordinary evaluations (precision improvement of the phase-space point), so the part is renamed.

Frames on the stack of the virtual samples (a sample can have more than one), outside the Ninja reduction:

| Frame | node-ms per event |
|---|---|
| `coef_construction_*` | 1.03 |
| `update_wl_*` | 0.62 |
| `create_loop_coefs` | 0.27 |
| `loop_ct_calls_*` (counterterm vertices; 0.06 with the Ninja calls under it) | 0.01 |
| `helas_calls_ampb_*` (tree amplitudes) | 0.01 |

Entry points: the helicity-sampled `sloopmatrixhel_thres` is on the stack of 34% of the virtual samples, the summed
`sloopmatrix_thres` of 12%. The other 53% are Ninja or OneLOop stacks without the caller chain, so their entry point is
unknown.

Ceilings of the routes named by the lead, from this profile:

- Helicities that MadLoop filters to zero: the filter is on (`HelicityFilterLevel` 2), and `HelFilter.dat` marks
  helicities with -10000 (zero) or with references to equivalent helicities. Examples: 32 of 64 marked zero in
  `P0_gg_ttxuux`, none in `P0_gg_ttxg` and `P0_gg_ttxgg`. MadLoop skips the marked ones already, so extra savings
  here are about 0.
- Reusing tree-level parts across the loop: the tree amplitudes and the counterterm vertices outside the reduction take
  0.02 node-ms per event. This is the time of those frames in this profile, the most that removing them could save.
- The Ninja reduction, 1.53 node-ms, is the one part above 1.5. This work identified no bit-identical route inside it;
  the profile cannot rule one out. One candidate that keeps the arithmetic is the compiler and its flags for
  `libninja` in the image, if they differ from those of the process; whether a rebuild gives the same bits would need a
  replay check, and its saving is not measured.
- The loop filter of MadLoop (`UseLoopFilter`, off) drops loops that a numerical check finds below a threshold. That
  gives no guarantee of the same bits.

So no route with a known bit-identical result is worth 1.5 node-ms; the largest measured ceiling of such a route is
0.02 node-ms. The prediction (no part above 1.5 with a bit-identical route, ceiling under 0.5) holds, with the Ninja
part slightly above its best guess.
