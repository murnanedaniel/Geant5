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
