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

## Result

Job 63077378 used one node for 0.16 node-hours. It built both replays in the image with the compiler and flags of the
official build and ran them on core 2 of an otherwise idle node
(`results/generation-helicity-simd-2026-12-12/`).

Identity: in all five channels the 2,000 results of the new build are identical in every bit to the recorded ones,
and the result files of the two builds are identical (`identity.txt`).

Timing, six passes, the order of the builds alternating (`timing.txt`):

| Channel | With A, ms per point | Four helicities per call, ms per point | Speed-up |
|---|---|---|---|
| GF62 | 2.59 | 1.04 | 2.50 |
| GF63 | 2.60 | 1.00 | 2.60 |
| GF79 | 2.60 | 1.00 | 2.60 |
| GF80 | 2.56 | 0.99 | 2.60 |
| GF81 | 2.55 | 0.98 | 2.59 |
| All | | | 2.58 |

The six passes give between 2.568 and 2.587. The gate asks for 1.4, so it passes.

The speed-up is above the high end of the prediction (1.9), so I checked the obvious ways it could be wrong:

1. The new build skips work. The results are the full results, identical to the recorded ones, which come from the
   scalar build without A.
2. The timing is unfair. Both builds ran on the same core in alternating order, with the same flags and compiler.
3. The compiler did not use AVX2. `matrix_1_vec.o` has 43,744 instructions on 256-bit registers, `matrix_1_cache.o`
   6,368 (`build.txt`).

A likely reason, which I have not checked: the scalar colour sum adds one long chain per helicity, and each addition waits for the
one before. Four lanes give four independent chains in the same instructions, so the sum is no longer limited by
the latency of the addition. A profile of both builds would test this.

## What it means for the official figure

This is a replay of one process on one idle core. The official layout runs a process on each of the two hardware
threads of every core, and the two threads share the units that execute AVX2 instructions. Scalar code that waits on
latency leaves room for the other thread, so part of the speed-up can be lost there.

| Generation, node-ms per event saved | Low | Middle | High |
|---|---|---|---|
| Replay speed-up carried over in full (`P0_gg_ttxgg` 6.5 to 7.6 node-ms) | 4.0 | 4.3 | 4.7 |

The table is an upper estimate. A run of the official layout with and without the change, with
the event files compared, would give the number for the ledger. That needs the change applied to the 3.5.9 build
(`gen_build_process.sh`), which is not done.

## Correction after the review: signed zeros

The review pointed out that `cexpr.py` dropped parts it took for zero, such as the real part of `CI` or the imaginary
part of a real factor, and that GCC keeps them because it honours signed zeros. A small test confirms this: GCC gives
(NaN, Inf) for (1, 0) times (1, Inf), so it computes the full product. The generators now write every product in full,
as GCC does (`cexpr.py`, and the colour sum in `helvec.py`).

A test of the five lane amplitude routines against the scalar ones covers random inputs with zeros of both signs,
infinities and subnormal numbers, 400,000 calls each:

| Lane routines | Calls with a differing bit |
|---|---|
| First version, parts dropped | 16,499 |
| Corrected version | 0 |

The replay result above comes from the first version. Its 10,000 results were still identical, because those inputs
are finite and the dropped terms only change the sign of a zero.

Job 63078150 repeated the replay with the corrected version (`results/generation-helicity-simd-2026-12-12/v2/`):

| Corrected version | Result |
|---|---|
| Results different from the recorded ones, all five channels | 0 of 10,000 |
| Result files of the two builds | identical |
| Speed-up against A, all channels | 2.56 |
| Speed-up, the six passes | 2.548 to 2.573 |

The job also applied A and this change to the official 3.5.9 process and compiled `P0_gg_ttxgg` through its own
makefile in the image, with no error (`official_build_check.txt`). Slurm marks the job as failed: my check of
`identity.txt` also matched the summary lines and reported a failure that isn't there. The pattern is fixed, and run
again on the same file it passes.

## Official layout: prediction (written before the run)

Plan `bench/generation/helvec_official.plan`, the design of job 63066675:
- two nodes, 24 runs of 10,000 events per pack;
- the official build with A (`hr`) and with this change on top (`hv`), the same seeds for both on a node;
- the packs in opposite order on the two nodes;
- all LHE files compared with `cmp`;
- the mean core clock and the node's power counters sampled every 30 s (`#power`).

The build step `G5_HELVEC=1` (plan directive `#helvec`) applies `real/apply_helvec.py` to `P0_gg_ttxgg` after A.

Two processes share each core in the official layout. The scalar code waits on the latency of its additions, so a
second thread on the same core can fill the gaps; the lane code keeps the AVX2 units busier and gains less from the
second thread. I assume the replay speed-up of about 2.5 shrinks to about 1.8 for this subprocess in the official
layout. The range I allow is 1.4 to 2.5. I also assume that the real emission of `P0_gg_ttxgg` is about 7 of the 22.4
node-ms per event. That share comes from the CPU of all channel jobs (`gen_task_timers.py`), not from a
real-emission timer.

| Prediction | Low | Best guess | High |
|---|---|---|---|
| Node time per merged event, `hv` over `hr` | 0.91 | 0.86 | 0.81 |
| Generation, node-ms per event saved | 2.0 | 3.1 | 4.2 |
| Generation, from 22.4 node-ms per event | 20.4 | 19.3 | 18.2 |

All 48 LHE files should be identical between `hr` and `hv`. The core clock may be a few percent lower in the `hv` packs.

## Official layout: result

Job 63078822 used 3.39 node-hours on two nodes (`results/generation-helicity-simd-2026-12-12/official/`).

| Node | Build | Order | Merged events | Wall, s | node-ms per merged event | CPU s per merged event |
|---|---|---|---|---|---|---|
| 0 | A (`hr`) | first | 111,233 | 2,505 | 22.52 | 5.026 |
| 0 | A and four helicities per call (`hv`) | second | 111,233 | 2,078 | 18.68 | 4.053 |
| 1 | A and four helicities per call (`hv`) | first | 111,029 | 2,308 | 20.79 | 4.130 |
| 1 | A (`hr`) | second | 111,029 | 2,800 | 25.22 | 5.157 |

- With the change the wall time of the pack is 0.830 and 0.824 times that without it, a mean saving of 17.3%. The
  prediction was 0.86, with a range of 0.81 to 0.91.
- All 48 LHE files are identical as printed between the two builds (`lhe_compare.txt`).
- Node 1 is slower for both builds; the two nodes agree on the ratio within 0.6 percentage points.
- Applied to the official 22.4 node-ms per event, generation becomes 18.5, a saving of 3.9 node-ms. The whole chain
  goes from 118.3 to 114.4.

Clock and power, sampled every 30 s without the first and last 2 minutes of each pack (`power_summary.txt`):

| Node | Build | Mean core clock, MHz | Node power, W | Node energy of the pack, kJ |
|---|---|---|---|---|
| 0 | `hr` | 2,607 | 710 | 1,747 |
| 0 | `hv` | 2,542 | 713 | 1,445 |
| 1 | `hv` | 2,525 | 669 | 1,513 |
| 1 | `hr` | 2,582 | 664 | 1,821 |

With the change the core clock is about 2.4% lower on both nodes. The node power is a few watts higher, so it is
about the same, and the energy per pack falls with the wall time. The energies are approximate: the 30 s samples at the pack
boundaries include parts of the steps before and after. The clock is read from `/proc/cpuinfo` and the power from `/sys/cray/pm_counters`.
