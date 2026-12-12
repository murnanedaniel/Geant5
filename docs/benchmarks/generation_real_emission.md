# Faster real-emission matrix elements

WP3, started on 2026-12-11. The question comes from Astra's list of next directions (rank 1), approved by Daniel. Plan and prediction, written before anything is built.

## Question

The real-emission matrix elements are 36% of the CPU of the channel jobs ([task timers](generation_profile.md#ranked-table-by-task)), and one subprocess, gg to ttbar gg (`P0_gg_ttxgg`), holds 89% of the channel CPU.
The copied Born evaluations ([Born page](generation_born.md)) don't touch this part. How much of it can go, first with results identical in every bit, then with a change that needs the gate?

## What MadGraph does today

- MadGraph has helicity recycling only for leading-order code. In 3.5.17 the option exists only in the leading-order exporter and its interfaces. The exporter of NLO processes has no such option, so neither 3.5.9 nor 3.5.17 uses it for our real emission.
- The real-emission routine of `P0_gg_ttxgg` (`matrix_1.f`, the process g g to t t~ g g g) loops over 128 helicity combinations. For each combination it calls the HELAS routines below, then sums over 120 colour flows.

| Calls per helicity combination in `matrix_1.f` | Number |
|---|---|
| External wavefunctions | 7 |
| Internal currents | 384 |
| Amplitudes | 1,890 |

- The only saving in the code is a filter: after the first point it skips helicities that gave zero, and it copies results of helicities found identical at the first point.
- Every internal current is computed again for every helicity, also when the legs it depends on have the same helicities as before.

## Recorded points and replay

`bench/generation/real/record_patch.py` renames the routine that chooses the real-emission matrix element in one subprocess and adds a wrapper. The wrapper writes the first 2,000 calls of a channel job with the FKS configuration, the strong coupling, the momenta and the result.
We recorded the event step of the five most expensive channels, the same five as in the [chunk-size question](generation_packed.md#chunk-size-and-the-fixed-cost-of-a-channel-job), with the 3.5.17 process of the [FxFx study](https://github.com/murnanedaniel/Geant5/blob/wp3/generation-fxfx-fix/docs/benchmarks/generation_fxfx.md), draft PR 118, built with the official flags and the Born copies. That gives 10,000 points.

`replay.f` reads them in their order into a fresh process, sets the coupling and calls the unchanged routine. All 10,000 results are identical to the recorded ones in every bit. One call takes 3.4 ms on a login node.

Profile of the replay of channel 62 (`replay_profile_GF62.txt`):

| Part of the real-emission routine | Share |
|---|---|
| Amplitudes (HELAS routines ending in `_0`) | 56.5% |
| Internal currents | 22.7% |
| Colour sum and the sums of amplitudes into colour flows (`matrix_1`) | 18.4% |
| Other subroutines of the real emission | 2.1% |
| External wavefunctions | 0.3% |

## Bound

`helbound.py` follows every call of the routine and finds which external legs it depends on. With full reuse a call is needed once per distinct helicity setting of its own legs. Today it runs once per helicity combination (`helbound.txt`):

- Currents: 9.8% of today's calls remain in `matrix_1`, between 7.6% and 8.3% in the five smaller routines.
- Amplitudes depend on all legs, so each one stays at once per helicity.
- Splitting an amplitude into one wavefunction times the current of the others makes all but a contraction reusable. The 1,890 amplitudes of `matrix_1` then need 480 distinct currents. The first version of the script gave 389, because it could give two different currents the same name; the review below found this.

In node-ms we assume that the real emission keeps its CPU share of the build before the Born copies, about 9.7 of today's 23.5 node-ms. The colour sum stays as it is in both steps.

| Step | Results | Saving of the real emission, bound | Generation, bound |
|---|---|---|---|
| A. Reuse internal currents across helicities | identical in every bit | 20% | 1.9 node-ms |
| B. A, plus amplitudes as contraction of a reused current | not identical, needs the gate | 60 to 70% | 5.8 to 6.8 node-ms |
| Nothing left of the HELAS calls | | 80% | 7.8 node-ms |

The range of B comes from the cost of a contraction, which we take as 0.1 to 0.3 of an amplitude call.

## Prediction

- A saves 15 to 20% of the real-emission time in the replay. In the official layout that is 1.0 to 1.8 node-ms. Bookkeeping and memory traffic for the stored currents take part of the bound.
- B saves 50 to 65% of the real-emission time in the replay. All 10,000 results differ from today's by less than 1e-12 relative, and the gate passes.
- Generation as a whole goes from 23.5 to between 18 and 20 node-ms with B. The bound for A and B together is 16.7.

## Plan

1. Design of A, reviewed by Astra before it's built: a generator that rewrites the helicity loop of the generated `matrix_n.f`. It keeps each current in a table indexed by the helicities of its own legs and computes it at the first helicity combination that needs it. The change works on the generated code at build time, like the Born copies, and refuses code it doesn't recognise.
2. Replay of the 10,000 points: every result identical in every bit, and the time per call against the unchanged routine, both on one compute node.
3. If A holds: the official layout with and without A, opposite order on two nodes, with the events compared as printed.
4. B only after A, with its own prediction, review and the gate.
5. Vectorising independent points is a third option. It would keep the arithmetic of each point, but needs new HELAS code, so it waits for the numbers of A and B.

The work uses 3.5.17 if the cost study moves the golden unit there, otherwise 3.5.9. The routines of both versions have the same structure. The budget is 10 node-hours for this and the chunk-size question together, regular queue only.

## Review before building

Astra (gpt-6.3-astra) read the plan, the tools and the recorded points (`Geant5_work/reviews/real_emission_design/astra.md`). Its sandbox couldn't run commands, so it read the branch on GitHub and couldn't see the generated code. Verdict: build with changes, starting with `matrix_1.f` alone.

Changes we take over:

- The first point of a process stays untouched. It sets which helicities are kept and which are copied, with a relative tolerance, so one changed bit there would change all later points.
- Every definition of a wavefunction gets its own number, so a slot that is overwritten is never read as its earlier content. Calls whose output slot is also an input are refused.
- The table is marked invalid at the start of every point, with an explicit flag, never by relying on zeroed memory.
- HELAS objects, flags and the order of all sums stay as they are. No link-time optimisation.
- A shadow build computes every reused current again and compares all its components bit for bit, and the final weight. The review also asked for the result per helicity and the kept and copied helicities; the build doesn't compare these separately, see [All six routines](#all-six-routines-of-p0_gg_ttxgg).
- The number of helicities that survive the filter is measured. The bound assumes all 128.

The review also corrected the bound of B (the 480 currents above) and lowered the expectation for A: the 20% bound leaves almost no room for the bookkeeping.

| | Before the review | After the review, before building |
|---|---|---|
| A, real-emission time in the replay | 15 to 20% less | 10 to 15% less |
| A, official layout | 1.0 to 1.8 node-ms | 0.85 to 1.3 node-ms |

The lower node-ms range uses 36% of today's 23.5 node-ms for the real emission. The higher one assumes that the real emission kept its absolute cost when the Born copies made the rest cheaper. B keeps its prediction until A is measured.

## Prototype A on `matrix_1.f`: shadow check

`helreuse.py` rewrites `matrix_1.f` of `P0_gg_ttxgg` with the changes of the review. It gives all 384 internal currents of the routine a table, 4,812 entries or 616 kB (`proto/helreuse_cache.json`). It refuses unknown call forms among the HELAS calls it recognises, a current whose output is also an input, a slot read before it is written, helicities other than -1 and +1, and a file changed already.
The shadow build computes every reused current again, keeps the computed value and compares all 8 components with the table entry bit for bit. The replay builds link it with the unchanged objects of the five other routines.

| Channel | Calls | Reused currents | Differing components | Differing results |
|---|---|---|---|---|
| 62 | 2,000 | 17,397,627 | 0 | 0 |
| 63 | 2,000 | 17,787,528 | 0 | 0 |
| 79 | 2,000 | 17,590,860 | 0 | 0 |
| 80 | 2,000 | 17,459,748 | 0 | 0 |
| 81 | 2,000 | 17,328,636 | 0 | 0 |

The build with the table alone (`cache`) also gives all 10,000 results identical to the recorded ones in every bit.
The number of reused currents is lower than 128 helicities per point would give, so fewer helicities survive the filter. We still have to count them.
The time per call on the login node fell by about 6 to 12%, but the login node was shared, so these numbers aren't a measurement. 
### Paired timing on an idle node

Job 63059538 ran the unchanged replay and the replay with prototype A alternately on one core of an otherwise idle node: six passes over all 10,000 points, the order switched each pass (`proto/time_a.txt`). All 60,000 results of the prototype were identical to the recorded ones.

| Channel | Unchanged, ms per call | Prototype A | Ratio |
|---|---|---|---|
| 62 | 2.984 | 2.680 | 0.898 ± 0.001 |
| 63 | 3.002 | 2.688 | 0.896 ± 0.001 |
| 79 | 2.980 | 2.665 | 0.894 ± 0.001 |
| 80 | 2.961 | 2.652 | 0.896 ± 0.000 |
| 81 | 2.946 | 2.647 | 0.898 ± 0.003 |

- The real emission of these points takes 10.4% less time. Only `matrix_1.f` is changed; 60% of the points use the five other routines.
- This is inside the expectation after the review (10 to 15%) and below the bound (20%).
- With the real emission at 36% of the CPU of generation, this is 3.7% of generation, about 0.9 node-ms. This translation is an estimate: the replay runs one process on an idle core, the official layout fills both hardware threads of each core.

### Surviving helicities

A build that counts the calls of the helicity routine of `matrix_1.f` (one added line in the cache build) gives 64.1 to 65.1 calls on average per point that uses this routine, in all five channels (`proto/helicity_count.txt`). 40% of the 10,000 points use `matrix_1.f`. So about half of the 128 helicity combinations survive the filter of MadGraph, and the bound above, which assumed all 128, is too high for the share of reused currents. The measured saving already includes this.

### All six routines of `P0_gg_ttxgg`

With all six real-emission routines rewritten, the shadow build reused 107,528,863 currents over the 10,000 points, and none differed from a new computation in any component (`proto6/shadow6.txt`). All 10,000 results are identical to the recorded ones, in the shadow build and in the build with the tables alone (`proto6/cache6.txt`). The replay programs are `replay_rep.f` and `replay_rep6.f`, built with `build_proto.sh` and `build_proto6.sh`.

The shadow build compares every component of every reused current and the final weight of every point. It doesn't compare the result per helicity or the kept and copied helicities separately, as the review asked; identical final weights for all points are what we checked. The identity holds for the tested inputs: the rewriter refuses the call forms it knows to be unsafe, but it skips calls it doesn't recognise, for example in lower case, without a check.

`apply_helreuse.py` applies the rewrite to every real-emission file of a process. The script accepts all 138 such files of the 28 subprocesses of the golden process. Only the routines of `P0_gg_ttxgg` were checked with recorded points; the comparison of event files covers the others.

### Event files

Job 63061520 built the 3.5.17 process with A in all its real-emission files, on a compute node in the image. Then it generated 16 runs with the same seeds from the unchanged and the changed process. The executables differ, and all 16 parton-level event files are identical byte for byte (`events/compare.txt`).
The CPU per merged event was 4.7% lower with A in this job. The runs were short, one order only, and the node time was set by the last runs, so this isn't a cost figure.

### Prediction for the official layout

Written before the job of `real_official.plan`: two nodes, 24 runs of 17,500 requested events per pack, 3.5.17 with grids at accuracy 0.003, with and without A, same seeds on a node and opposite order.

- Every pair of packs with the same seeds writes the same number of merged events.
- The node time per merged event of 3.5.17 (6.34 node-ms) falls by 2 to 5%. Best guess: 3.5%. The CPU saving of the short test is 4.7%, and part of it is lost when both hardware threads of a core are busy.
- The two nodes agree on the ratio within 1.5%.

### Official layout

Job 63062404 ran the plan on two nodes (`official/`):

| Pack | Node | Merged events | Wall | node-ms per merged event | CPU s per merged event |
|---|---|---|---|---|---|
| without A, first | nid005409 | 244,128 | 1,561 s | 6.40 | 1.294 |
| with A, second | nid005409 | 244,128 | 1,510 s | 6.18 | 1.239 |
| with A, first | nid005571 | 244,479 | 1,497 s | 6.12 | 1.244 |
| without A, second | nid005571 | 244,479 | 1,547 s | 6.33 | 1.299 |

- Each pair with the same seeds wrote the same number of merged events, as predicted.
- With A the wall time of the pack is 0.9670 and 0.9674 times that without it, a mean saving of 3.3%. With the rounded node-ms of the table it would be 3.4%. We predicted 2 to 5%, best guess 3.5%.
- The two nodes agree within 0.1%.
- These packs use 3.5.17 with grids at accuracy 0.003. Applied to the official 23.5 node-ms the same share would be about 0.8 node-ms, but the official process (3.5.9, production grids) wasn't measured with A.

## The official process

The 3.3% above is for 3.5.17 with grids at accuracy 0.003. The official figure of 23.5 node-ms uses 3.5.9 with the production grids, which need about 2.5 times more trial points per event. Plan `real_official359.plan` measures A there:

- The setup of job 62992446: `ttbar_fxfx_pr9_ninja.tgz`, built in the job with `-O3 -march=znver3 -ffp-contract=off` and the Born copies, 24 runs of 17,500 events per pack. The build with A also runs `apply_helreuse.py` (plan line `#helreuse`) before the compilation.
- The seeds of job 62992446, the same on a node for both builds and the packs in opposite order on the two nodes. So the packs without A should also repeat the events of that job.
- The LHE files of all 48 runs are kept and compared as printed. The plan named `gen_identical.py`, as for job 62992446; the comparison made is `cmp` of the whole decompressed files (see the result).

A build of one subprocess (`P0_gg_ttxgg`) with and without A through the same build step on the login node passed before the submission (`official359/build_test.txt`). One job of channel 62 with 20 events wrote the same events with both builds. Its time for the real emission fell by 15%, and its total time by 8%; this is one expensive channel on a shared login node, so the prediction below stays as written before.

### Prediction

Written before the job.

- All 48 LHE files identical with and without A, and the same number of merged events per seed pair.
- Node time per merged event lower with A, as in the table below. The saving is a little larger than with 3.5.17 because the matrix elements take a larger share of the node time with more trial points per event (86% in job 62992446).
- The two nodes agree within 1.5%.
- The job takes about 2:45 on two nodes, so about 5.5 node-hours. The limit is 3:30.

| | Low | Best guess | High |
|---|---|---|---|
| Node time per merged event, change | -3% | -4% | -6% |
| node-ms per merged event, from 23.5 | 22.8 | 22.6 | 22.1 |
| Saving, node-ms | 0.7 | 0.9 | 1.4 |

### Result

Job 63066675 ran the plan on two nodes in 2:46 (`official359/`).

| Node | Build | Order | Merged events | Wall, s | node-ms per merged event | CPU s per merged event |
|---|---|---|---|---|---|---|
| nid004268 | without A | 1 | 194,919 | 4,668 | 23.95 | 5.341 |
| nid004268 | with A | 2 | 194,919 | 4,448 | 22.82 | 5.066 |
| nid005008 | with A | 1 | 194,478 | 4,316 | 22.19 | 5.143 |
| nid005008 | without A | 2 | 194,478 | 4,548 | 23.39 | 5.398 |

- All 48 LHE files are identical with and without A, and the packs without A repeat the LHE files of job 62992446: `cmp` of the whole decompressed files (`official359/lhe_compare.txt`). The merged events per seed pair are the same, and the same as in job 62992446.
- The wall time with A is 0.953 and 0.949 times that without it, a saving of 4.9%. We predicted 3 to 6%, best guess 4%. The savings of the two nodes differ by about 0.4 percentage points.
- The packs without A took 23.67 node-ms per merged event on average, against 23.51 in job 62992446 on other nodes. The same share of the official figure is 1.15 node-ms, which gives 22.4.
