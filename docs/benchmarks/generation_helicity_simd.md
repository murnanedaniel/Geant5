# Event generation: four helicities at once in the real emission (screen A)

Screen A of the check-in of 12 December (`Geant5_work/reviews/checkin/2026-12-12b_answer.txt`, section 1A). Within one
phase-space point, the real emission of `P0_gg_ttxgg` evaluates each surviving helicity combination one after the other.
Each combination runs the same sequence of HELAS calls, colour flows and colour sum on different numbers. This screen
runs four combinations side by side, one per lane of an AVX2 register, and keeps every result bit for bit.

## Design

The starting point is the build with helicity reuse A (`bench/generation/real/apply_helreuse.py`). A script writes a
second routine `MATRIX_<n>V` next to each `MATRIX_<n>` of the six real-emission files:

1. The helicity loop of `SMATRIX<n>_SPLITORDERS` first lists the combinations that need a call: `GOODHEL` set and no
   copy from an identical combination (`T_IDENT`). It hands them to `MATRIX_<n>V` in groups of four. A last group with
   fewer than four repeats its last combination in the free lanes. A second pass over the combinations in the original
   order copies the identical ones and adds the results to `ANS` in the original order.
2. The first point (`NTRY = 1`, where the filter is set) keeps the scalar routine.
3. In `MATRIX_<n>V`, the external wavefunctions and the currents run per lane, one lane after the other, with the
   current table of A. Their results are copied into an array with the lane as first index ("packing").
4. The amplitudes (HELAS routines ending in `_0`), the colour flows and the colour sum run on all four lanes. Each lane
   evaluates the same Fortran expression as the scalar code, in the same order. The lane routines of HELAS are the
   generated ones with a loop over the lane around the body.
5. The flags stay those of the official build: `-O3 -march=znver3 -ffp-contract=off`, so no fused multiply-add and no
   reassociation. Whether the compiler puts the lane loops into AVX2 registers is checked in the assembly.

Gate, from the coordinator: all 10,000 recorded points of the replay bit-identical, and at least 1.4 times faster on the
full real-emission replay, packing included, against the build with A.

## Prediction (written before the build)

The replay profile (`generation_real_emission.md`) gives the shares of the real-emission routine before A: amplitudes
56.5%, currents 22.7%, colour flows and colour sum 18.4%. With A fewer currents are computed. The parts of step 4 cover about
three quarters of the time after A. If those parts run 2 to 2.5 times faster and packing costs a few percent, the whole
replay runs 1.3 to 1.9 times faster, best guess 1.55. The gate at 1.4 is inside this range, so it may fail.

For node-ms, the real emission is 36% of the CPU of generation before A, and `P0_gg_ttxgg` holds 89% of it. That gives
about 7 node-ms in this subprocess after A, of 22.4 for all of generation.

| Prediction | Low | Best guess | High |
|---|---|---|---|
| Replay, speed-up against A | 1.3 | 1.55 | 1.9 |
| Generation, node-ms per event saved | 1.6 | 2.5 | 3.3 |
| Whole chain, from 118.3 (`docs/hill_climb.md`) | 116.7 | 115.8 | 115.0 |

This assumes the replay ratio carries over to the official layout. With A it did better there: the replay predicted
3.7% of generation and the official layout measured 4.9%.
