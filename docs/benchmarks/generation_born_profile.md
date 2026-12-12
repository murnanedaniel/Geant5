# Event generation: the Born task group by call stack

After four helicities per call, MadGraph's task timers put 8.8 node-ms per event of the official generation (18.5) in
the tasks that call the Born and colour-linked Born routines (`generation_cpu_split.md`, PR 155). The timers cannot say
how much of that is the Born matrix element itself. This page splits the group with a profile by call stack.

## Method

Plan `bench/generation/born_profile.plan`, one node, regular queue, at most 0.3 node-hours:
1. The official build (`official.plan`: `-O3 -march=znver3 -ffp-contract=off`, Born copies, helicity reuse A, four
   helicities per call) with `-fno-omit-frame-pointer` added and the symbols kept (`#nostrip`).
2. 24 runs of 2,000 events side by side, as in the official layout but shorter, under
   `perf record -e cycles:u -g -c 250000000`. A fixed period makes the samples proportional to cycles, about 10 per
   second per hardware thread. The channel logs are kept, so the task timers of the same runs can be compared with
   the profile.
3. `bench/generation/gen_fold_stacks.py` folds the stacks of `madevent_mintMC` in the window in which all runs
   generate events. `bench/generation/gen_born_split.py` assigns each sample to the innermost routine that holds a
   task timer, and splits the Born task group:

| Part | Rule on the stack |
|---|---|
| Born matrix element: HELAS routines | a frame `SBORN`, `BORN` or `*BORN_HEL*`, and the sampled function is a HELAS routine |
| Born matrix element: `BORN` itself | as above, the sampled function is `BORN` (diagram sums, JAMP, colour sum) |
| Born matrix element: other | as above, any other sampled function |
| Colour-linked Born | a frame `SBORN_SF` or `SB_SF_<k>` |
| Counterterm arithmetic | none of these frames, the sampled function is in `madevent_mintMC` |
| Rest | none of these frames, the sampled function is in a library or unresolved |

Frame pointers cost a register, and the libraries built outside the process (Ninja, LHAPDF, the C and maths libraries)
have none, so a sample inside them can lose its immediate caller. The check is that the task shares of the profile
agree with the task timers of the same runs within a few percent.

## Prediction (written before the job)

The node-ms are shares of the profile times 18.5.

| Part of the Born task group | Low | Best guess | High |
|---|---|---|---|
| Born matrix element, HELAS plus `BORN` itself | 3.2 | 4.0 | 5.0 |
| Born matrix element, other | 0.2 | 0.4 | 0.6 |
| Colour-linked Born | 2.2 | 2.6 | 3.0 |
| Counterterm arithmetic | 0.8 | 1.2 | 2.0 |
| Rest | 0.3 | 0.5 | 1.0 |

- Most of the Born matrix element should sit under `include_multichannel_enhance`, which calls the Born up to four
  times per point (the Nbody_prefactor timer, 4.4 node-ms).
- The colour-linked Born was 2.7 node-ms of CPU time in job 63077993 (`generation_colour_born.md`), on the build
  without four helicities per call; that change does not touch it.
- The next step, a four-lane screen of `BORN`, needs at least 2 node-ms in the HELAS plus `BORN` row. The prediction
  passes that line.

## Result

Job 63082836, one node, 24 minutes, 0.40 node-hours. The build log shows the flags with `-fno-omit-frame-pointer`, the
Born copies, helicity reuse A and four helicities per call applied. All 24 runs completed. 654,036 samples of
`madevent_mintMC` fall in the 317 s in which all runs generate events (`bprof/stacks.tsv.gz`, `bprof/born_split.json`).

The channel logs were not kept: the filter of `#profenv` dropped `PROF_KEEP_LOGS` because of the underscore in its
name (fixed in the job script). The check therefore uses the task timers of the official run, job 63078822, which used
the same build without frame pointers:

| Task | Share of samples, this profile | Share of node CPU, timers of job 63078822 |
|---|---|---|
| Nbody_prefactor | 25.5% | 23.9% |
| Real emission | 23.7% | 23.2% |
| Virtual | 15.8% | 17.1% |
| Integrated_CT | 11.3% | 11.1% |
| Counter_terms | 9.4% | 9.1% |
| FxFx clustering | 6.6% | 6.7% |
| MCsubtraction | 3.4% | 3.2% |

The shares agree within 1.6 points. The Born task group is 49.9% of the samples against 47.7% in the timers.

| Part of the Born task group | Share of samples | node-ms of 18.5 | Prediction, best (range) |
|---|---|---|---|
| Born matrix element, HELAS routines | 24.6% | 4.6 | |
| Born matrix element, `BORN` itself | 6.9% | 1.3 | |
| Born matrix element, HELAS plus `BORN` | 31.5% | 5.8 | 4.0 (3.2 to 5.0) |
| Born matrix element, other | 0.6% | 0.1 | 0.4 (0.2 to 0.6) |
| Colour-linked Born | 17.2% | 3.2 | 2.6 (2.2 to 3.0) |
| Counterterm arithmetic | 0.3% | 0.06 | 1.2 (0.8 to 2.0) |
| Rest | 0.2% | 0.04 | 0.5 (0.3 to 1.0) |

- The Born matrix element and the colour-linked Born hold nearly all of the group. Both are above the predicted range,
  and the counterterm arithmetic is far below it: the counterterm tasks are mostly calls of these two routines.
- Most of the Born matrix element runs under `Nbody_prefactor`, the multichannel weights:

| Task calling the Born matrix element | Share of samples |
|---|---|
| Nbody_prefactor | 25.4% |
| MCsubtraction | 3.2% |
| Integrated_CT | 1.8% |
| Counter_terms | 1.4% |
| Born | 0.3% |

- The colour-linked Born is 3.2 node-ms here against 2.7 of CPU time in job 63077993. That job timed every call with
  `CPU_TIME`, on the build without four helicities per call and in runs of 500 events; this window is the middle of
  runs of 2,000.
- The HELAS plus `BORN` part, 5.8 node-ms, is above the 2 node-ms the coordinator set for a four-lane screen of `BORN`.

## The Born calls of the multichannel weights (analysis, no job)

25.4% of the samples, 4.7 node-ms per event, are the Born matrix element under `include_multichannel_enhance`. That
routine (`fks_singular.f`) calls `SBORN` on the Born momenta. Of the result it uses only the squared amplitudes of
the single diagrams: the weight of the integration channel is `AMP2(channel) / sum of AMP2` over the Born diagrams.
`driver_mintMC.f` calls it once for the n-body point (mode 1) and then, for each FKS configuration in the loop, before the
MC subtraction terms (mode 4), the counterterms (mode 3) and the real emission (mode 2). Each call follows its own
`set_alphaS`, with the scale of the counterterm momenta or of the real-emission momenta.

The Born cache (`gen_born_cache.py`) keeps two entries, keyed on the momenta, the strong coupling and the FKS
configuration. A call with another FKS configuration misses even when the momenta and the coupling are the same, and
recomputes the whole Born.

Whether these calls are needed:
- For this Born, every diagram has the same power of the strong coupling, so the ratio does not depend on the scale.
  In exact arithmetic it does not depend on the FKS configuration either, since `BORN` sums over the same helicities
  for every configuration. One evaluation per Born phase-space point would then be enough.
- In floating point the order of the sums over helicities depends on the FKS configuration (which gluon is flipped in
  `BORN`), and the couplings round differently at each scale. So reusing one evaluation would change the last bits of
  the channel weight, and through it the event weights. That breaks bit identity, and would need the physics gate.
- A bit-identical saving is still possible where the inputs really repeat. A cache keyed on everything that `BORN` reads
  (momenta, couplings, helicity filter, the FKS parent) would replace the key on the FKS configuration. The calls and
  hits per caller have not been counted. That count is a small job (a few counters in `SBORN_SPLITORDERS`, under 0.1
  node-hours) and comes before any design.
