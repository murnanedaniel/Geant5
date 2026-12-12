# Fewer trial points per event: a design (stopped after step 2)

WP3, 2026-12-11. Design only, nothing is built. It follows Astra's check-in, which ranks the sampling of MadGraph first, at 8 to 14 node-ms. The design holds for 3.5.9 and 3.5.17 alike and is separate from the choice of version. All measurements below use today's official process.

## What the code does today

The facts come from `mint_module.f90` (identical in 3.5.9 and 3.5.17) and from the [bounds study](generation_bounds.md#what-the-code-does).

- Event generation draws trial points until one is accepted. Each trial point costs a full evaluation of the integrand: Born, real emission, counterterms and, for the virtual part, the loop. Most of the time of a trial point is spent before the accept test.
- For the non-virtual part the bound of a point is a product of one number per dimension, `ymax(interval, dimension)`, with 32 intervals per dimension of the integration grid. The cells are drawn with probability proportional to these numbers, so the bound is also the proposal. A point with value f is accepted with probability f / bound.
- For the virtual part the bound is one number per channel, and the cells are drawn flat in grid coordinates. The virtual part evaluates the loop and skips the real emission.
- The part of each event is drawn at random, virtual with probability ans(5) / (ans(1) + ans(5)). Only the number of events of the channel is fixed.
- The second grid step sets the bounds. A point above its bound raises the bound of its cell by min(2, f / bound) to the power 1/ndim in every dimension. This raises the bound of every cell that shares one of these intervals. The bounds don't change during event generation.
- The number of trial points per event is the integral of the bound divided by the integral of min(|f|, bound). Production needs 181 per event, the pilot grids of the folding study 73. Both use the same integration grid, so the difference comes only from the bounds.
- A point above its bound is accepted with the normal event weight. This moves cross-section from the regions above the bound to the rest of the same part: 1.6% of the absolute cross-section today, mostly in the channels with two partons. With the pilot grids the share of events above their bound about doubles, in the non-virtual and in the virtual part ([folding page](generation_folding.md#the-accuracy-of-the-grids-matters-for-the-cost)).

So the 73 trial points of the pilot aren't free: they come with more bias of the kind we already have.

## When the output stays exact

With bound M(x) ≥ |f(x)| everywhere, rejection sampling gives events distributed as |f| with their sign. That holds for any M, so a better M changes cost only.
Where f > M, there are two choices:

1. As today: weight 1. The result is biased, by the excess above the bound.
2. Weight w = f / M for such events, 1 for the others. The accepted density times the weight is then proportional to |f| in every cell, so the sample is exact within a channel and part. With the folding this holds for the whole accepted point: the sign and the S or H event are drawn after the accept test, as today.

For the mixture of parts and channels each event also needs the factor A / p, with A the integral of min(|f|, M) of its part and p the probability with which the part was drawn. Today's event weights times w alone would distort the mixture. With n accepted events from T trial points, Z (n - 1) / (T - 1) estimates A without the bias from stopping after n accepts, with Z the integral of M. We also have to check that `collect_events.f` keeps the new weights.

Choice 2 costs effective events: N_eff = (sum of w)² / (sum of w²). Every event goes through the whole chain, so a loss of effective events costs the whole chain and not only generation: with today's 130.8 node-ms per event, 1% fewer effective events cost about 1.3 node-ms. This sets how far M can go down.

A sample with weights other than ±1 is a new event format for the releases. That is for Daniel to decide, as written on the bounds page.

## Options

| | Change | Exact? | Code change |
|---|---|---|---|
| A | Fit the same product form of the bound by convex optimisation from recorded points, in place of the greedy raise | as exact as today with weight 1, exact with weights | none: only the numbers in `mint_grids` change |
| B | Bound as a sum of a few product forms, drawn as a mixture | exact with weights | the cell draw and bound in `mint_module.f90` |
| C | Virtual part drawn from cells weighted by its own bound, in place of flat cells | exact with weights | the virtual cell draw |
| D | Exact early rejection | see below | |

A. In logarithms, the bound of a point is a sum of one number per dimension, and every recorded point gives a linear constraint: the sum must be at least log f. The integral of the bound is a product over dimensions of the sum of the bounds of the intervals, whose logarithm is convex in these numbers. So the fit is a convex problem with 32 times ndim unknowns, about 400 for the channels with two partons. The greedy raise of today puts every raise into all dimensions equally; the fit can put it into the dimension that needs it. No volume factor of the cells enters, because the Jacobian of the grid is already in f. The fit fixes the free offsets between dimensions, keeps a floor on every bound and stays near today's bounds in intervals with few points. In place of a hard constraint per point we penalise the integral of |f| (|f| / M - 1) over the regions above the bound, which weighs the large weights that cost effective events. Fit, choice of the penalty and the final check use points from separate seeds.

B. A sum of product forms is still easy to draw from: first a term with probability proportional to its integral, then the cells of that term. It can follow peaks that a single product can't, for example a collinear region that is narrow in two dimensions at once.

C. The virtual part needs a loop evaluation per trial point. In one channel job of the 3.5.17 process the few events of the virtual part took 243 loop points and 14% of the CPU. A bound fitted to the absolute virtual, as in A, could serve as its proposal. The grid of the average virtual has a sign and would need a positive floor first.

D. Early rejection without the full integrand is exact only with a bound that holds for certain. To draw the uniform number first and reject when it lies above a tighter bound known before the evaluation is the same as using that tighter bound, so it is A or B. A bound from a cheap part of the integrand (for example the Born term) doesn't hold for certain, because the real emission and the counterterms cancel against each other. For events of weight one we don't propose it.

There is an exact method with weights (Astra): evaluate the full integrand only with probability r(x) > 0 from a cheap estimate, accept with min(1, |f| / (M r)) and give the weight max(1, |f| / (M r)). An imperfect estimate then costs effective events and no bias. Its cost in effective events has to be measured.

## Design read

Astra (gpt-6.3-astra) read the design before anything was built and gave GO WITH CHANGES (`results/generation-sampling-design-2026-12-12/astra.md`). The changes above follow it: the part is drawn per event, trial points per event, the factor A / p, the soft penalty in the fit, the weighted early rejection, the larger recording and the budget.

## Prediction

Before any measurement. The fit of A against the greedy raise is the largest unknown.

| | Trial points per event | Generation, node-ms | Effective events | Whole chain, node-ms per effective event |
|---|---|---|---|---|
| Today | 181 | 23.5 | biased, 1.6% excess | 130.8 |
| A, same excess as today, weight 1 | 90 to 140 | 13 to 19 | biased, as today | 120 to 126 |
| A, exact weights, excess chosen for the lowest chain cost | 100 to 150 | 14 to 20 | 97 to 99% | 122.5 to 131 |
| A and B, exact weights | 70 to 120 | 10 to 17 | 97 to 99% | 118.5 to 128 |

- Saving of A with weight 1: 4.5 to 10.5 node-ms. With exact weights the range runs from a small loss to 8 node-ms, because the lost effective events cost the whole chain. The effective events in the table are a guess. With today's bounds the bounds page expects 88 to 96%. So A with weights can cost more than it saves, and the signed effective events after the merging decide.
- C adds up to 2 node-ms, from the share of loop points.
- The 8 to 14 node-ms of the check-in needs both a fit near 73 trial points and no cost for effective events. We expect less.

## Steps and node-hours

| Step | What | Node-hours |
|---|---|---|
| 0 | Patch that writes, per trial point, the seed, channel, part, folded cell in every dimension, f, the bound before the random threshold, and for accepted points the sign and S or H. All accepted points, all points above a tenth of their bound, and a thinned sample of the others with independent deterministic thinning and its probability. Exact trial counts per channel and part. All nonzero trial points if the size allows: about 76 million in step 1, a few GB in binary. Identity test of the events on single channels, login node | 0 |
| 1 | Today's official process with the seeds of job 62992446, one node, 24 runs. The events have to be identical to those of that job. This is also step 1 of the bounds study | 1.5 to 2 |
| 2 | Fit A per channel on half of the points, excess and trial points on the other half, for a range of target excess; the same for B with two to four terms. Login node or one node | 0.5 |
| 3 | If step 2 predicts at least 3 node-ms for the whole chain, with signed effective events after the merging and on seeds not used in the fit: new `mint_grids` for A, paired official layout on two nodes in opposite order, physics gate against the weighted reference of the bounds study | 4 to 4.5 |
| 4 | B and C, each with its own prediction and review, only after 3 | 4 to 6 |

The first four steps cost 6 to 7 node-hours. Step 2 decides whether A is worth building, from recorded points and without new events.

## Steps 0 to 2: result

### Recording

- Step 0: one job of channel 62 wrote the same events with and without the recorder (`step0.txt`).
- Step 1 (job 63066679) ran today's official process on one node with the seeds of node 0 of the reference job. All 24 LHE files are identical to those of job 62992446 (`step1/lhe_vs_62992446.txt`), with 194,919 merged events in both. The recording holds 76.1 million trial points, 181 per parton event.
- The time of every channel comes from the kept logs of the pack without A of job 63066675, which has the same seeds (`step2/channel_seconds.json`). The virtual part takes 12.5% of the time and gives 2.2% of the events.

### Fit

Job 63072659 fitted 338 of the 445 channels with events. The other channels had too few points and keep today's bounds; they hold 0.1% of the parton events. The runs are split by seed into three sets:

| Use | Runs |
|---|---|
| Fit | 0, 1, 10 to 19 |
| Choice of the penalty per channel | 2, 3, 20 to 23 |
| Check, the table below | 4 to 9 |

The old bounds, the virtual part and the event counts use all runs. Generation in node-ms per merged event, whole chain in node-ms per effective event (`step2/gate.json`).

| Setting | Generation | Effective events | Whole chain |
|---|---|---|---|
| Today, weight 1 (official, with its bias) | 23.5 | 100% | 130.8 |
| Today's bounds, exact weights | 23.5 | 91.2% | 143.4 |
| Fitted bounds, weight 1, excess per channel at most today's | 22.7 | 100% | 130.0 |
| Fitted bounds, exact weights, penalty per channel | 12.9 | 90.1% | 133.4 |

- With the same kind of bias as today, the fitted bounds save 0.8 node-ms at a similar total excess (1.66% against 1.67% in the non-virtual part). The limit on the excess holds on the tuning runs only: on the check runs 20 of the 40 changed channels have more excess than today.
- With exact weights the fitted bounds halve the generation, but the weights cost about 10% of the effective events. Most of that loss is already there with today's bounds: a few channels have points 30 to 50 times above their bound, for example `P0_gu_ttxug` channel 29. On the tuning runs the same loss is 16.1%. Most of it comes from one point in `P0_gg_ttxgg` channel 56, 157 times above its bound. So the 8.8% of the check runs has a large uncertainty.
- Against the official 130.8 neither setting saves 3 node-ms. Against today's bounds with exact weights the fitted bounds save 10 node-ms; that is a statement about the cost of an unbiased sample, and the official figure doesn't include it.
- The effective events assume that the sign of an event doesn't depend on its weight within a channel, and they are counted before the merging. With 6 runs for the check, channels with a few large weights are uncertain; the tuning runs give 133.1 for the last row. Choosing the penalties on the check runs themselves gives about 130.7, still short of the gate (Astra's read, `step2/astra_result.md`).

### Decision

Option A doesn't pass the gate of 3 node-ms for the whole chain on held-out runs, so step 3 doesn't run. The virtual part is a candidate for option C, but its 12.5% of the generation time is at most about 2.7 node-ms, also below the gate. The loss of effective events with exact weights at today's bounds, 8.8% on the check runs and 16.1% on the tuning runs before the merging, is an input for the bias question of the [bounds study](generation_bounds.md).

### Today's sample above its bound

From all trial points of step 1 (`bench/generation/sampling/above_bound.py`, `step2/above_bound.json`), channels combined by their number of events:

| Part | Events above their bound | Cross-section in points above the bound | Excess |
|---|---|---|---|
| Non-virtual | 1.8% | 3.5% | 1.8% |
| Virtual | 6.3% | 11.6% | 6.2% |
| All | 1.9% | 3.7% | 1.9% |

The excess agrees with the first look of the bounds study (1.8 ± 0.2%). The events above the bound agree with the folding page, which has 1.8% for the non-virtual part and 6.7% for the virtual part.

The idea stops here: step 3 and the options B to D are not planned.
