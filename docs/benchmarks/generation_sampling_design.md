# Fewer trial points per event: a design

WP3, 2026-12-11. Design only, nothing is built. It follows Astra's check-in, which ranks the sampling of MadGraph first, at 8 to 14 node-ms. The design holds for 3.5.9 and 3.5.17 alike and is separate from the choice of version. All measurements below use today's official process.

## What the code does today

The facts come from `mint_module.f90` (identical in 3.5.9 and 3.5.17) and from the [bounds study](generation_bounds.md#what-the-code-does).

- Event generation draws trial points until one is accepted. Each trial point costs a full evaluation of the integrand: Born, real emission, counterterms and, for the virtual part, the loop. Most of the time of a trial point is spent before the accept test.
- For the non-virtual part the bound of a point is a product of one number per dimension, `ymax(interval, dimension)`, with 32 intervals per dimension of the integration grid. The cells are drawn with probability proportional to these numbers, so the bound is also the proposal. A point with value f is accepted with probability f / bound.
- For the virtual part the bound is one number per channel, and the cells are drawn flat.
- The second grid step sets the bounds. A point above its bound raises the bound of its cell by min(2, f / bound) to the power 1/ndim in every dimension. This raises the bound of every cell that shares one of these intervals.
- The number of trial points per event is the integral of the bound divided by the integral of |f|. Production needs 181 per event, the pilot grids of the folding study 73. Both use the same integration grid, so the difference comes only from the bounds.
- A point above its bound is accepted with the normal event weight. This moves cross-section from the regions above the bound to the rest of the same part: 1.6% of the absolute cross-section today, mostly in the channels with two partons. With the pilot grids the share of events above their bound about doubles, in the non-virtual and in the virtual part ([folding page](generation_folding.md#the-accuracy-of-the-grids-matters-for-the-cost)).

So the 73 trial points of the pilot aren't free: they come with more bias of the kind we already have.

## When the output stays exact

With bound M(x) ≥ |f(x)| everywhere, rejection sampling gives events distributed as |f| with their sign. That holds for any M, so a better M changes cost only.
Where f > M, there are two choices:

1. As today: weight 1. The result is biased, by the excess above the bound.
2. Weight w = f / M for such events, 1 for the others. The accepted density times the weight is then proportional to f in every cell, so the sample is exact. The sum of weights per part, times the integral of M over the number of trial points, estimates the cross-section of the part.

Choice 2 costs effective events: N_eff = (sum of w)² / (sum of w²). Every event goes through the whole chain, so a loss of effective events costs the whole chain and not only generation: with today's 130.8 node-ms per event, 1% fewer effective events cost about 1.3 node-ms. This sets how far M can go down.

A sample with weights other than ±1 is a new event format for the releases. That is for Daniel to decide, as written on the bounds page.

## Options

| | Change | Exact? | Code change |
|---|---|---|---|
| A | Fit the same product form of the bound by convex optimisation from recorded points, in place of the greedy raise | as exact as today with weight 1, exact with weights | none: only the numbers in `mint_grids` change |
| B | Bound as a sum of a few product forms, drawn as a mixture | exact with weights | the cell draw and bound in `mint_module.f90` |
| C | Virtual part drawn from cells weighted by its own bound, in place of flat cells | exact with weights | the virtual cell draw |
| D | Exact early rejection | see below | |

A. In logarithms, the bound of a point is a sum of one number per dimension, and every recorded point gives a linear constraint: the sum must be at least log f. The integral of the bound is a product over dimensions of the sum of the bounds of the intervals, whose logarithm is convex in these numbers. So the fit is a convex problem with 32 times ndim unknowns, about 400 for the channels with two partons. The greedy raise of today puts every raise into all dimensions equally; the fit can put it into the dimension that needs it. The excess comes from points outside the fitted sample. We measure it on a separate half of the points.

B. A sum of product forms is still easy to draw from: first a term with probability proportional to its integral, then the cells of that term. It can follow peaks that a single product can't, for example a collinear region that is narrow in two dimensions at once.

C. The virtual part needs a loop evaluation per trial point. In one channel job of the 3.5.17 process the few events of the virtual part took 243 loop points and 14% of the CPU. The non-virtual bound, or the grid of the average virtual, could serve as its proposal.

D. Early rejection without the full integrand is exact only with a bound that holds for certain. To draw the uniform number first and reject when it lies above a tighter bound known before the evaluation is the same as using that tighter bound, so it is A or B. A bound from a cheap part of the integrand (for example the Born term) doesn't hold for certain, because the real emission and the counterterms cancel against each other. We don't propose it.

## Prediction

Before any measurement. The fit of A against the greedy raise is the largest unknown.

| | Trial points per event | Generation, node-ms | Effective events | Whole chain, node-ms per effective event |
|---|---|---|---|---|
| Today | 181 | 23.5 | biased, 1.6% excess | 130.8 |
| A, same excess as today, weight 1 | 90 to 140 | 13 to 19 | biased, as today | 120 to 126 |
| A, exact weights, excess chosen for the lowest chain cost | 100 to 150 | 14 to 20 | 97 to 99% | 122 to 129 |
| A and B, exact weights | 70 to 120 | 10 to 17 | 97 to 99% | 119 to 127 |

- Saving of A with weight 1: 4.5 to 10.5 node-ms. With exact weights the saving is smaller, 2 to 9 node-ms, because the lost effective events cost the whole chain.
- C adds up to 2 node-ms, from the share of loop points.
- The 8 to 14 node-ms of the check-in needs both a fit near 73 trial points and no cost for effective events. We expect less.

## Steps and node-hours

| Step | What | Node-hours |
|---|---|---|
| 0 | Patch that writes, per trial point, the channel, the cell in every dimension, the part, f and the bound. All points above a tenth of their bound, and one in a hundred of the others with its sampling weight. Identity test of the events on single channels, login node | 0 |
| 1 | Today's official process with the seeds of job 62992446, one node, 24 runs. The events have to be identical to those of that job. This is also step 1 of the bounds study | 1.5 |
| 2 | Fit A per channel on half of the points, excess and trial points on the other half, for a range of target excess; the same for B with two to four terms. Login node or one node | 0.5 |
| 3 | If step 2 predicts at least 3 node-ms for the whole chain: new `mint_grids` for A, paired official layout on two nodes in opposite order, physics gate against the weighted reference of the bounds study | 3 |
| 4 | B and C, each with its own prediction and review, only after 3 | 4 to 6 |

Steps 0 to 3 cost 5 node-hours. Step 2 decides whether A is worth building, from recorded points and without new events.
