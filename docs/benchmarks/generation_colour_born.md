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
