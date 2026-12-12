# Verdict — GO WITH CHANGES

Build the recorder. Option A is mathematically sound and worth testing. **The exactness claim needs a correction, the effective-event prediction is optimistic, and five node-hours is too tight.**

I reviewed the GitHub branches and upstream MadGraph sources because the local read-only sandbox failed to start. I verified that `mint_module.f90` is byte-identical between 3.5.9 and 3.5.17. No files changed.

## 1. Today's code

Mostly correct. Four qualifications.

- Non-virtual cells are drawn from the product of `ymax`, exactly as described. There are \(32/\mathrm{ifold}_d\) active intervals per dimension.
- Virtual cells are flat **in grid coordinates**. The scalar bound starts at `ans(5)` and grows towards `f(5)*virtual_fraction`, capped at twice the previous value. Virtual generation evaluates the residual loop contribution and skips real emission.
- Above-bound points are accepted at ordinary weight. **There is no bound adaptation during generation.** `check_upper_bound` increments a counter and overwrites `upper_bound` with its randomised acceptance threshold.
- The driver chooses virtual versus non-virtual **randomly for each event**, with probability `ans(5)/(ans(1)+ans(5))`. The printed counts are approximate. Only the total channel count is fixed.

Sources: [MINT generation, lines 1556–1703](https://github.com/mg5amcnlo/mg5amcnlo/blob/3.5.17/Template/NLO/SubProcesses/mint_module.f90#L1556-L1703), [bound construction](https://github.com/mg5amcnlo/mg5amcnlo/blob/3.5.17/Template/NLO/SubProcesses/mint_module.f90#L719-L745), [driver](https://github.com/mg5amcnlo/mg5amcnlo/blob/3.5.17/Template/NLO/SubProcesses/driver_mintMC.f#L251-L311).

## 2. Exactness

**Correct within each channel and part. Incomplete for the combined sample.**

Define \(F=\texttt{f(1)}\ge0\), \(Z=\int M\), and \(A=\int\min(F,M)\), separately for each channel and part.

- Accepted density is \(\min(F,M)/A\).
- Multiplying by \(w=\max(1,F/M)\) gives \(F/A\).
- Expected trials per event are \(Z/A\), correcting design line 13.

Folding works because `f(1)` sums the absolute values of the grouped contributions after folding. S contributions combine across folds, distinct H contributions remain separate, and the subsequent contribution draw supplies the correct sign. Apply the correction to the **whole accepted point**, preserving that draw and the shower-scale prescription. This establishes exactness relative to the existing folded generator.

For a part selected with probability \(p\), the physical weight needs the factor **\(A/p\)** alongside the sign and \(w\), up to common normalisation. Simply multiplying today's LHE weights by \(w\) distorts the mixture. The [bounds study](https://github.com/murnanedaniel/Geant5/blob/wp3/generation-bounds/docs/benchmarks/generation_bounds.md#the-stored-cross-sections-are-too-low) already finds substantially underestimated virtual cross-sections.

The proposed \(Z\sum w/T\) is consistent but finite-sample biased under stopping after \(n\) accepts. For \(n>1\), use \(Z(n-1)/(T-1)\) to estimate \(A\), or estimate it independently.

Also check [collect_events.f](https://github.com/mg5amcnlo/mg5amcnlo/blob/3.5.17/Template/NLO/SubProcesses/collect_events.f#L424-L451), which can overwrite weight magnitudes.

## 3. Option A

**Yes, convex.** With \(a_{di}=\log y_{di}\) and \(K_d=32/\mathrm{ifold}_d\),

\[
\log Z=\sum_d\left[\log\sum_i e^{a_{di}}-\log K_d\right].
\]

No physical cell-volume factor enters. The VEGAS Jacobian is already in \(F\). Constraints are linear for positive recorded \(F\).

About 400 variables per channel is manageable with sparse constraints and an active-set approach. Fix the redundant dimension offsets, impose positive floors, and regularise towards today's bounds in poorly sampled intervals.

I would fit a **soft convex penalty** targeting the second moment,

\[
\int F(F/M-1)_+,
\]

alongside the envelope cost. This directly penalises damaging overweight tails. A quantile alone misses their magnitude. Separate training, tuning and final validation by seed.

## 4. Other options

- **B:** Valid. Accept against the full summed envelope. The fit generally loses convexity.
- **C:** Worth testing. Fit the absolute virtual residual directly. The average-virtual grid is a signed approximation, unsuitable as a probability density without transformation and a positive floor.
- **D:** There is a missed exact **weighted** method. Continue to the expensive calculation with cheap probability \(r(x)>0\), then accept with \(\min(1,F/(Mr))\) and weight by \(\max(1,F/(Mr))\). This permits an imperfect surrogate. Measure its variance cost. For strictly unit weights, the design's objection stands.

## 5. Prediction, recording and budget

The trial-count prediction is plausible as a hypothesis. The predicted 97–99% efficiency needs evidence, especially given the bounds study's estimate of 88–96% at today's bounds.

Using the design's own ranges and \(C=(107.3+G)/\epsilon\):

| Option | Whole-chain node-ms |
|---|---:|
| A, weighted | 122.5–131.2 |
| A+B, weighted | 118.5–128.1 |

These are relative to unchanged sign power. Measure signed effective events **after merging**, including survival and important bins. A can lose money.

**Change the recorder before step 0.** Keep all accepted points, all above 0.1, exact trial counts, seed, channel, part, folded base cells, original bound before randomisation, \(F\), and accepted sign and S/H identity. Use independent deterministic thinning. Prefer recording all nonzero trials if feasible. The proposed run has about 76 million trials, only a few GB in compact binary.

For replay, correct for both thinning probability \(\pi\) and old proposal density, using \(Z_{\rm old}/(\pi M_{\rm old})\). The 1% sample alone cannot reliably constrain newly exposed tails.

**Budget 6–7 node-hours.** [Job 62992446](https://github.com/murnanedaniel/Geant5/blob/wp3/generation-sampling-design/docs/benchmarks/generation_born.md#24-runs-per-node) implies 1.27 node-hours for step 1 before recording overhead. A full two-node, opposite-order comparison costs 4.1–4.7 node-hours at the predicted A speeds, before fitting.

**Proceed with step 0 after expanding the recorder. Keep the 3 node-ms gate, evaluated on independently validated, correctly normalised, post-merging statistical power.**