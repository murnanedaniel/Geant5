# Grid accuracy and bounds of the event generation

WP3, a study ordered by the project lead on 2026-12-11, with a budget of 25 node-hours in the regular queue. Nothing here changes the production or the official total.
The first look below uses events and logs that we already had. The plan, the prediction and the stop rule were committed before the first new job.

## Questions

1. What is lost when a point lies above its bound, and how much is it?
2. Can we see this loss in the official setup with 23.5 node-ms per event, also in the tails?
3. Can the excess be kept as an event weight, and what does that cost in effective events?
4. Where does the fall from 181 to 73 trial points per event come from?
5. What does an event cost at the same bias, for a few settings including today's?

## What the code does

Every channel has two parts. The virtual part holds the loop contribution minus an approximation from the Born term. The other part holds everything else, with the approximation in it.
The number of events of each part follows from its stored absolute cross-section.

For one event of a part the code draws trial points until one is accepted. Every point has a bound: for the non-virtual part a product of one number per dimension, for the virtual part one number per channel.
A point with value f is accepted with the probability f / bound. A point above its bound is always accepted, gets the normal event weight, and only a counter notes it. So it is written once where it should count f / bound times.

The total doesn't fall, because the number of events is fixed. The excess moves from the regions above the bound to all other regions of the same part. So the loss is a distortion of shape within a part, and the mixture of signs can shift with it.

The second grid step sets the bounds. A point above its bound raises it, by a factor of at most two, shared over all dimensions. More points reach higher peaks, so a longer step gives higher bounds and more trial points.

## First look: how much is above the bound

The accepted events per trial point times the mean bound give the cross-section that the bound lets through. The difference to the cross-section of the grid step is the excess.
The table uses the logs of 48 runs of job 62992446 with 840,000 parton events. All values are absolute cross-sections.

- "Stored" is the value that shares out the events.
- "By points" is our average of the iterations of the same grid step, weighted by their number of points.

| Part | Partons | Stored, pb | By points, pb | Excess above the bound, pb | Excess, % | Events above the bound |
|---|---|---|---|---|---|---|
| Non-virtual | 0 | 1512.8 | 1512.9 ± 3.1 | 0.5 ± 5.1 | 0.0 ± 0.3 | 0.4% |
| Non-virtual | 1 | 3953.4 | 3966.0 ± 7.6 | 41 ± 10 | 1.0 ± 0.3 | 1.1% |
| Non-virtual | 2 | 4766.5 | 4801.7 ± 7.5 | 125 ± 11 | 2.6 ± 0.2 | 2.8% |
| Virtual | 0 | 17.5 | 19.7 ± 0.8 | -0.3 ± 1.0 | -1 ± 5 | 4.8% |
| Virtual | 1 | 124.0 | 139.0 ± 2.8 | 2 ± 3 | 1 ± 2 | 4.9% |
| Virtual | 2 | 92.6 | 156.2 ± 6.2 | 18 ± 7 | 12 ± 4 | 9.0% |
| All | | 10467 | 10596 ± 13 | 187 ± 17 | 1.8 ± 0.2 | 1.9% |

The channels without extra partons have almost no points above the bound, and there the formula gives zero within 0.3%. That supports the normalisation.

Below are some processes, for the non-virtual part only. The file `results/generation-bounds-2026-12-11/first_look.txt` has all 28.

| Process | Cross-section, pb | Excess, pb | Excess, % |
|---|---|---|---|
| gg to tt̅ | 1381 | 1.6 ± 4.9 | 0.1 ± 0.4 |
| gg to tt̅g | 3131 | 22 ± 9 | 0.7 ± 0.3 |
| gg to tt̅gg | 3168 | 68 ± 9 | 2.1 ± 0.3 |
| gu to tt̅ug | 600 | 20 ± 4 | 3.3 ± 0.7 |
| ug to tt̅ug | 599 | 19 ± 4 | 3.2 ± 0.6 |
| gg to tt̅uu̅ | 100 | 4.6 ± 1.3 | 4.6 ± 1.3 |
| u̅g to tt̅u̅g | 108 | 6.0 ± 1.4 | 5.5 ± 1.3 |

The excess is spread out: the 50 channels with the largest excess hold two thirds of it. The logs don't have the sign of the points above the bound, so the split by sign needs a run with more output.

### The stored cross-sections are too low

**Status: confirmed in six of the seven channels where we expected a bias. The two control channels show none. The size for the full sample is still an estimate from logs.**

We integrated four channels again on the login node (2026-12-11), with the grid of the process fixed, two seeds and ten iterations of equal size. Here every point has an explicit virtual. We give the plain average, in pb.

| Channel | Stored value | By points, old logs | New integration |
|---|---|---|---|
| gg to tt, 2 | 5.56 | 7.27 ± 0.56 | 7.76 ± 0.04 |
| gg to tt, 3 (no effect expected) | 7.88 | 8.02 ± 0.50 | 7.87 ± 0.05 |
| gu to ttu, 3 | 2.70 | 4.99 ± 0.43 | 6.10 ± 0.14 |
| gg to ttg, 11 | 11.12 | 14.13 ± 0.71 | 16.3 ± 1.1 |

Five channels with two partons followed on the same day, with eight seeds each:

| Channel | Stored value | By points, old logs | New integration |
|---|---|---|---|
| gg to ttgg, 63 (smallest effect expected) | 5.96 | 6.46 ± 0.58 | 5.99 ± 0.18 |
| gg to ttgg, 79 | 3.29 | 6.25 ± 0.82 | 5.18 ± 0.25 |
| gg to ttgg, 81 | 4.32 | 6.77 ± 0.78 | 6.34 ± 0.39 |
| gu to ttug, 22 | 2.58 | 6.03 ± 1.58 | 4.31 ± 0.07 |
| ug to ttug, 12 | 3.85 | 9.06 ± 4.63 | 4.10 ± 0.09 |

So the stored value is clearly too low in three of them. In ug to ttug the old logs suggested a large gap, and nearly all of it is gone. In all four channels that we picked for a large gap, the new value is below the one from the old logs.
This is expected from such a choice, because it favours upward fluctuations. The sum over all channels has no such choice, but a few rare large weights dominate it, so its error may be too small.

For channel 2 of gg to tt we also repeated the normal grid step with six new seeds. The code gives 6.89 ± 0.19 pb on average. The same iterations weighted by points give 7.80 ± 0.16 pb.

The MadGraph authors have found the same cause. [MadGraph7 #555](https://github.com/MadGraphTeam/MadGraph7/pull/555), merged on 2026-11-27, weights the iterations of this step by their number of points. They report a shift of 1 to 1.5% for another process.
The release notes of the 3.5 series don't mention this change up to 3.5.17.

The average virtual times Born goes into the non-virtual part. The explicit virtual events carry only the rest, so the average doesn't make up for missing ones.

The code weights the iterations of the grid step by the inverse of their own errors. An iteration that misses the peaks has a small value and also a small error, so it gets a large weight.
This would pull the stored absolute cross-section down. The non-virtual part loses 0.5 ± 0.1%. The virtual part loses 26 ± 2%. For the virtual part with two partons it is 41 ± 4%.

The counters of the generation point the same way. The bound can only lower what passes, and the events of the virtual part still let through 289 ± 3 pb, against a stored value of 234 pb.

With this, virtual events are written too rarely, by about a quarter. They are 2% of all events and have both signs. Their signed sum is 40 ± 7 pb, so a quarter of it is about 0.5% of the total signed rate.
The share of events with two partons is too low by about 0.8%. A correction costs no computing time, because the sums can be replaced before the generation.

## First look: is it visible today?

### Signed rate per multiplicity

The samples are 211 independent runs with 3.3 million parton events, from all productions that kept them. All have grids of production accuracy. We compare with the second grid steps we have.

| Signed cross-section, pb | 0 partons | 1 parton | 2 partons |
|---|---|---|---|
| Events | 853.3 ± 2.2 | 551.6 ± 3.6 | 472.8 ± 3.9 |
| Production grid step, by points | 857.5 ± 2.4 | 547.7 ± 7.4 | 435.4 ± 9.1 |
| Pilot grid step, 111 | 857.7 ± 5.2 | 534 ± 13 | 458 ± 12 |
| Pilot grid step, 211 | 862.4 ± 4.5 | 535 ± 13 | 475 ± 11 |
| Pilot grid step, 121 | 859.1 ± 4.1 | 541 ± 12 | 446 ± 10 |
| Pilot grid step, 221 | 855.8 ± 3.7 | 539 ± 11 | 460 ± 11 |

- With 0 and 1 partons the events agree with the grid steps within two standard errors.
- With 2 partons the events are higher, by 3 ± 1% against the mean of the pilot steps. Against the production step it is 9 ± 2%.
- This would fit with points above the bound that are more often negative than positive. The grid steps can share random numbers, so their errors aren't independent, and we take it as a hint and no more.

### After shower and merging

We can compare two sets of grids with a different excess. In the non-virtual part it is 1.6% in production and 3.6% with the pilot grids of the [folding study](generation_folding.md).
The samples are the pilot without folding (105,043 events) and the production (389,397 events).

| Quantity | Pilot against production |
|---|---|
| 15 event quantities of decision 0007 | all within two standard errors, with errors of 0.3% to 1.5% |
| Merging survival | +1.16 ± 0.28% |
| Merged cross-section | +1.8 ± 1.1% |

So the accuracy of the grids shifts the survival, at four standard errors. If the shift grows in proportion to the excess, today's survival is too high by about 1%. This extrapolates from a single difference.

### Tails

We can't answer this from the existing samples. The summaries of the production have no jets or top momenta, and the pilot sample is too small.
It has about 2,300 events with a top pT above 400 GeV. Their power is 0.03, so the error of that bin is near 12%. Most of the excess is in the channels with two partons, so we expect the largest effect at high HT and many jets.

## Where 181 and 73 trial points come from

The second grid step doesn't change the integration grid. We compared the files, and all 498 channels have the same integration grid in production and in the pilot. The mean bound is 2.5 times lower in the pilot, and the trial points fall by the same factor.

So the whole fall from 181 to 73 comes from the bounds. A longer second step doesn't give better grids, it only raises the bounds. Better grids need a longer first step, which took 189 CPU hours.

## Plan

A small patch of the generation code writes the ratio f / bound and the part into the info line of every event, in fields that are zero now. It also prints a histogram of the ratio for all trial points, per channel, part and sign. Random numbers and events stay the same.

| Step | What | Node-hours |
|---|---|---|
| 0 | Patch and identity test on single channels, login node | 0 |
| 1 | Patched build with today's grids and the seeds of job 62992446, 2 nodes with 24 runs of 17,500 events each. The events have to be identical to the existing ones | 3 |
| 2 | Patched build with the pilot grids and other seeds, 1 node | 1 |
| 3 | First grid step with four times the points, then the second step at 0.003, for 20 expensive channels whose first step took less than 45 minutes | 3 |
| 4 | Three settings with 24 runs of 17,500 events on 2 nodes each, with the copied system files | 8 |
| | Reserve | 10 |

How each question gets its answer:

- Excess by channel, process and sign, from the histograms of step 1. They also give the excess and the trial points for any other common factor on the bounds of a channel, without another run.
- Bias today, also in the tails. Every event of step 1 gets the weight w = max(1, f / bound), and each part is normalised by its trial points. The bias is the difference between the same events with and without the weights, so its error comes only from the few events with w above 1.
  We look at top pT, HT, the number of jets and m(tt̅), with bins far into the tails.
- Excess as a weight: the number of events with w above 1, the distribution of w, and the effective events (sum of w)² / (sum of w²), before and after the merging. The weights add the excess to a fixed number of events, so the sum has to be normalised per part.
  We only measure this. A sample with such weights has another definition, and that is for the PI to decide.
- Closure: the weighted samples of steps 1 and 2 have different bounds and have to agree. Without weights the survival differs by 1.2%.
- Grid quality against bound: trial points at the same excess, for today's first grid step and the longer one.

The settings of step 4 are chosen from the histograms:

1. Today's bounds with corrected stored cross-sections.
2. A chosen excess per channel: higher bounds in the cheap channels with 0 and 1 partons, and bounds for a fixed excess in the channels with 2 partons.
3. The better grids of step 3, if they save trial points.

Today's setting has been measured already (job 62992446).

### Acceptance

We use decision [0007](../decisions/0007-generation-acceptance.md), with the signed survival next to the unsigned one. The reference is the weighted sample of step 1, because today's sample has the bias that we want to measure. Today's setting is tested against it in the same way.

For the tails we state the power before looking. In a bin with 2% of the events, we expect an error of about 2% for the bias from the weights. A comparison of two independent samples of this size has an error of about 9%.

The goal is a setting with less bias than today's and a lower cost.

### Prediction

The two measured points of the excess give a power law in the bound. The script is `prediction.py` in the results folder.

| Bounds, against today | Trial points | Excess | Generation, node-ms | Effective events with weights |
|---|---|---|---|---|
| 0.2 | 36 | 6.6% | 5 | 53% to 70% |
| 0.4 | 72 | 3.6% | 10 | 71% to 85% |
| 1 | 181 | 1.6% | 23.5 | 88% to 96% |
| 2 | 362 | 0.9% | 47 | 95% to 99% |
| 3.9 | 706 | 0.5% | 91 | 98% to 100% |
| 25 | 4525 | 0.1% | 580 | 100% |

- The excess falls slowly with the bound. With a common factor on all bounds, 0.5% or 0.1% is too expensive.
- The range in the last column is for a largest ratio of 10 or 100. We expect a few events with large weights. Then the weights cost more effective events than lower bounds save in time.
- We expect that points above the bound are negative more often than the others, and that today's signed rate with two partons is too high by 3% to 8%.
- We expect that the corrected sums remove the loss in the virtual part, and that a choice per channel halves the excess for at most 20% more generation time. Both are guesses.

### Stop rule

- If the events of step 1 differ from the existing ones, we stop and look for the cause.
- If the weighted samples of steps 1 and 2 disagree by more than two standard errors in the survival or the cross-section, we stop. Then the weights don't describe the loss.
- If the histograms show no setting with less excess than today's at a chain cost within 5% of today's, step 4 runs only the corrected sums.
- At 20 node-hours we report before going on. Going beyond 25 needs a new decision.
