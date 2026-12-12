# Review for the PI

**Page A — ready after changes.** There is a good case for replacing the present acceptance rule. The paired comparison is promising, and the proposed measurement of the official build is worth doing. The statistical rule needs correction before adoption.

**Page B — not ready.** The budget arithmetic works. The proposed allocation of that budget between strata, and much of the claimed reconstruction-level precision, have not been established. The PI would be deciding to give up about 170 million fully simulated events without knowing what that buys for the intended analyses.

I would separate three decisions: whether to change the generation acceptance rule, whether to measure and accept fused multiply-add, and whether to change the scientific product being delivered. None follows automatically from either of the others.

Line numbers below count from the title of each supplied Markdown file, including blank lines. I checked the arithmetic against the supplied scripts and outputs. The underlying run summaries and comparison histograms are not supplied, so I distinguish reproduction of the arithmetic from independent verification of the inputs.

# 1. False or unsupported statements, most serious first

| Priority | Page and lines | Finding |
|---|---|---|
| **Critical** | B 48–62, 138 | The signed marginal fractions are **not upper bounds on event counts**. They are not even necessarily upper bounds on signed unions. The stratum populations, allocation and resulting inclusion probabilities have no established basis in event counts. |
| **Critical** | B 14–16, 70–100 | The precision table projects generator-level bin errors into reconstruction-level results without measuring reconstruction, migrations or the joint strata. Several bins labelled bulk or middle contain events from other strata. |
| **Critical** | A 10–16, 23, 142–143 | The asserted 5% false-rejection rate is not established for either proposed procedure in general. The paired script uses a difference that is not antisymmetric under exchange of the builds. The unpaired calibration comes from a different comparison design. |
| **Critical** | B 20–30, 56–62 | The budget assumes that the deliberately enriched sample costs 97.1 node-ms per event to simulate and reconstruct. There is no measurement supporting that assumption. Busy, hard events are precisely where it warrants testing. |
| **High** | A 47–50, 70–71, 77–78 | The power presented is principally the probability that the affected quantity crosses its own threshold. It is not the power of the complete acceptance rule. The claim that pairing has the highest power for every quantity is false even in the supplied table. |
| **High** | B 89–100 | The 2.0× loss for an inclusive reconstruction mean is a special-case calculation. The tracking-systematics assertion and the blanket 1.8× gains for high-energy objects are unsupported. |
| **High** | B 30 | “The first two rows are measured costs” is false. The 20.7 generation cost is the optimistic endpoint of an extrapolation that Page A explicitly says was never measured. |
| **High** | A 14–20, 74–76, 145 | The new-version rule lacks a way to establish the first accepted reference of a new version. A fixed anchor is subsequently proposed to grow with every accepted build. Those are different reference policies. |
| **High** | B 64–66 | “Selecting one sign more often than the other does not reduce the variance” is false in general. The optimal allocation depends on the observable, its conditional variance and computational cost. |
| **High** | A 8–9 | Identical printed parton records do not by themselves establish identity of downstream generation. The supplied decision 0007 contains no such exemption, and the excerpts do not document the claimed acceptance history for all three builds. |
| **High** | A 96–109 | The folding 211 paired result has 31 pairs, not 30. The table mixes different references and presents sub-48-run comparisons as paired verdicts. The assertion that every rule would reject PR 118 is unsupported. |
| **Medium** | A 33–43, 145 | PR 118 establishes a difference between 3.5.17 and 3.5.9. It does not directly establish the effect on 3.5.8, identify the individual fixes responsible or validate the newer version as physical truth. |
| **Medium** | A 20, 104–105 | Folding changes survival and event production. The supplied evidence does not establish that it changes the physical prediction. The benchmark explicitly leaves that question open. |
| **Medium** | B 53–54, 139 | A larger negative-weight fraction in the tails is asserted and subsequently listed as unchecked. Neither its magnitude nor its effect on the proposed strata is supplied. |
| **Medium** | B 104–111, 125–129 | The card uses exact production counts and a completed selection procedure that do not yet exist. The 41 kB generator-record figure is not supported by the supplied benchmark excerpts. The assertion that the entire generation budget must be spent before simulation starts is a workflow choice. |

There is also a recurring problem with the word **accepted**. Passing a test for detectable disagreement does not establish that a build is sufficiently close for a particular scientific use.

# 2. Page A — generation acceptance rule

## 2.1 The case against decision 0007 is persuasive

The false-rejection calculation supports the central criticism.

| Runs | Correlated normal model | Gate replay, inverse variance | Gate replay, event weights |
|---:|---:|---:|---:|
| 16 | 43.32% | 45.12% | 45.12% |
| 48 | 43.53% | 44.79% | 42.53% |
| 96 | 43.49% | 44.82% | 42.13% |

The correct summary across all supplied results is approximately **42–45%**, or 43–45% if explicitly limiting the statement to the normal model and inverse-variance replay.

The corresponding estimated 5% thresholds range from 2.88 to 3.01. The normal-model estimates are particularly stable, around 2.91.

The page is right that increasing the sample size does not cure the multiplicity problem. It improves sensitivity to fixed physical shifts while the null rejection probability remains approximately constant.

Two qualifications belong near the headline.

- These are model and replay estimates, with the limitations described in the benchmark. They are not observed rejection frequencies across independently repeated good builds.
- Decision 0007 states the two-standard-error rule. The 17 quantities, reference composition and particular weighting procedure come from its implementation.

That is already a strong enough case to reconsider the decision.

## 2.2 Is the paired maximum-\(|t|\) test sound?

**The proposed statistical strategy is sound in principle. The implementation is not yet sound enough for an acceptance rule.**

Pairing by seed at run level is sensible. It exploits the common random input without pretending that showered events remain paired after the first divergence. Flipping all 17 differences of a run together preserves their observed dependence. A maximum statistic directly addresses the family of 17 comparisons.

There is no fundamental obstacle to using 48 independent pairs for 17 correlated quantities. The method does not require fitting or inverting a 17-dimensional covariance matrix.

### The principal defect is the definition of the difference

The script uses

\[
d_i=\frac{B_i}{A_i}-1.
\]

Exchanging the builds gives

\[
d_i'=\frac{A_i}{B_i}-1
    =-\frac{d_i}{1+d_i},
\]

whereas the script generates \(-d_i\).

Those are different operations. Even under exchangeability of the two builds, the relative difference need not be symmetric about zero. The asymmetry can be small for very close builds, but the page supplies no measurement establishing that it is negligible.

Use one of the following, with appropriate checks on denominators.

- The difference \(B_i-A_i\). The studentized statistic is invariant to a common change of units.
- The symmetric relative difference \(2(B_i-A_i)/(A_i+B_i)\).
- A log ratio for strictly positive quantities.
- Explicitly exchange the two records within each pair and recompute the intended statistic.

The last option is particularly useful if the intended quantity is an aggregate cross-section or signed ratio across runs.

The test also requires **joint** sign symmetry of the 17-dimensional difference vector, with independent flips permissible across runs. Symmetry of each marginal alone is insufficient. Equality of physical expectations does not guarantee these conditions. The statement at A 143 that last-digit changes meet the assumption is conjecture.

### Other implementation issues to fix

| Issue | Consequence and correction |
|---|---|
| `se == 0` produces `t = 0` | A constant, nonzero difference can pass as perfect agreement. Handle a zero difference separately and flag a nonzero constant difference. |
| Failed runs are skipped and seeds intersected | A candidate that fails on particular seeds can be judged on its successful subset. Require the planned pairs, report all failures and define the failure policy. |
| No minimum-pair check | The script will return a Boolean verdict below 48 pairs. Enforce the proposed minimum before issuing a verdict. |
| No finite-value checks | Zero signed denominators, missing cross-sections and nonfinite ratios can invalidate a comparison. Treat these as incomplete. |
| Per-run ratios averaged equally | This may estimate a different quantity from the production gate's pooled ratios and inverse-variance cross-section. Define the estimand and show the difference. |
| Shared nodes, grids and run conditions | Check seed independence and whether differences cluster by node or execution order. Forty-eight runs on three nodes do not establish independence of all hardware effects. |

The 200,000 flips are ample for estimating a 5% tail for a specified comparison. Flipping the observed differences without subtracting their mean is appropriate for the proposed symmetry randomization test.

I would report a Monte Carlo randomization \(p\)-value, including the observed statistic in the counting convention, alongside the critical value. Define how ties are handled. The text says “below” while the script accepts equality.

**3.078 is the estimated threshold for this particular set of 48 pairs.** It is not a constant determined by having 48 runs. Recalculate it for each comparison.

### The unpaired test needs its own calibration

A two-sided Bonferroni threshold for 17 normal statistics is approximately 2.974. Thus 2.97 is a reasonable nominal starting point.

The replay result of 2.97 at 48 runs, however, concerns the existing gate with its reference and weighting. The proposed independent 48-versus-48 comparison has different errors, potentially different correlations and estimated variances on both sides.

Calibrate that procedure directly, including the actual run sizes, cross-section weights and reference reuse. Until then describe it as targeting approximately 5% familywise rejection.

## 2.3 Power arithmetic

The scripts correctly evaluate the stated normal approximation for one affected quantity,

\[
P_{\rm coordinate}(s)
=\Phi(s/e-c)+\Phi(-s/e-c),
\]

where \(e\) is the relative standard error and \(c\) is the threshold.

For the paired cross-section, \(e=0.002030\) and \(c=3.078\).

| Shift | Recalculated probability |
|---:|---:|
| 0.5% | 26.9% |
| 1.0% | 96.8% |

I checked the displayed rows against `power.json` and the formula. They agree to the precision shown, allowing for intermediate rounding. The unpaired \(\sqrt{2}\) calculation is appropriate for two independent samples with equal variance and size.

The interpretation needs four changes.

**First, rename the table.** It gives approximate marginal detection probabilities at the respective thresholds. Full power requires the distribution of the maximum under each alternative, including correlations, variance estimation and, for the paired procedure, recalibration.

The other 16 coordinates can contribute up to approximately five percentage points under additional assumptions about their unchanged joint distribution and calibration. That bound is not demonstrated for the implemented test under alternatives.

**Second, correct the ranking.** The following are direct counterexamples to A 70.

| Quantity and shift | 0007, coordinate alone | Paired |
|---|---:|---:|
| pT 20–50 GeV, 0.5% | 7.7% | 3.9% |
| pT above 50 GeV, 1% | 9.1% | 5.0% |
| Forward particles, 1% | 11.1% | 8.1% |

Pairing has the smallest estimated standard errors in the displayed comparisons. That does not overcome the higher threshold in every case. It performs well against the other two familywise columns.

**Third, avoid presenting 97% as measured performance.** It is a plug-in estimate from one pair of builds. The paired covariance may be substantially different for another compiler change, layout or patch. At 48 pairs, randomness in the standard error also matters.

**Fourth, put detectable differences beside the power.** For this paired sample, the observed threshold times standard error is particularly informative.

| Quantity | Approximate shift needed to reach the observed threshold |
|---|---:|
| Cross-section | 0.625% |
| Merging survival | 0.198% |
| Stable particles | 0.382% |
| pT 20–50 GeV | 1.17% |
| pT above 50 GeV | 2.14% |
| Forward particles | 1.83% |

These are threshold widths, not shifts guaranteeing high power. They make the blind spots apparent.

The sentence “None of the rules finds a 1% shift” should say that all have **low marginal detection probability** for those quantities. Also round very small probabilities as `<0.01` rather than `0.00`.

## 2.4 Are the historical verdicts correct?

The two columns obtained by thresholding the supplied historical gate maxima are correct.

| Historical comparison | Largest \(|z|\) | 0007 | At 2.97 |
|---|---:|---|---|
| Three present-process layouts | 1.15–1.66 | Pass | Pass |
| Ninja first runs and both sizes | 1.42–1.82 | Pass | Pass |
| Incorrect cross-section input | 13.28 | Fail | Fail |
| Ninja default and `-O3` | 1.73 | Pass | Pass |
| Ninja `-O3 -march=znver3` | 2.20 | Fail | Pass |
| Folding 121, 211, 221 | 4.71–8.54 | Fail | Fail |
| Split comparison and Release 1 image reproduction | 1.35, 1.52 | Incomplete | Incomplete |

The historical threshold change reverses exactly one complete result.

The supplied paired results also support the numerical comparisons.

| Comparison | Pairs | Maximum \(|t|\) | Limit | Numerical result |
|---|---:|---:|---:|---|
| `znver3` against default | 48 | 2.021 | 3.078 | Below |
| Folding 121 | 30 | 4.678 | 3.177 | Above |
| Folding 211 | **31** | 5.454 | 3.155 | Above |
| Folding 221 | 30 | 7.893 | 3.166 | Above |

Corrections to the table and discussion:

- The familywise historical column is a **rethresholding of historical comparisons**. It is not a replay of the proposed same-version independent-reference rule.
- Distinguish the Release 1 reference of the supplied folding gate results from the same-job 111 paired reference. The 211 gate and paired calculations have different run counts.
- All folding paired comparisons are below the proposed 48-pair minimum. Label them exploratory. The supplied paired summaries establish the maxima but do not independently identify the maximizing coordinate. Survival is established for the historical gate.
- The Ninja comparison with only two quantities is incomplete. Its two quoted paired estimates and the claim about retrievable scratch files cannot be independently verified from these excerpts.
- The incorrect-input result is a useful check on gross input errors. It is not evidence of sensitivity to a subtle physical regression.
- PR 118's reported cross-section difference is approximately \(0.025/0.004=6.25\) standard errors. It exceeds both numerical unpaired thresholds **if** the statistic and uncertainty are comparable. There is no paired result, the reference differs, and a version change goes to the PI anyway. Delete “Any of the rules would reject it.”

The `znver3` paired cross-section result itself is quoted correctly, at \(+0.0825\%\pm0.2030\%\). The historical gate and paired estimates use different aggregation procedures, which should be disclosed when explaining their different offsets.

## 2.5 Is the fused multiply-add saving derived correctly?

**Yes, as a conditional extrapolation.** The appropriate calculation is multiplicative.

The complete `znver3` change has a time ratio of \(24.5/28.3\). The change retaining `znver3` while disabling contraction has a time ratio of \(27.50/28.84\).

The inferred additional reduction is

\[
1-\frac{24.5/28.3}{27.50/28.84}
=9.21\%.
\]

The direct one-node comparison gives

\[
1-\frac{23.35}{26.53}=11.99\%.
\]

Applying those fractions to 23.5 gives savings of 2.164 and 2.817 node-ms per event.

| Case | Generation | Whole chain | Events in 10,000 node-hours |
|---|---:|---:|---:|
| Today | 23.50 | 120.60 | 298.51 M |
| Inferred 9.21% reduction | 21.34 | 118.44 | 303.96 M |
| Direct comparison's 11.99% reduction | 20.68 | 117.78 | 305.65 M |

The page's 304.1–305.6 million follows from rounding the savings before division. Retaining the original precision gives approximately 304.0–305.6 million, an additional 5.45–7.14 million. The headline **304–306 million** is fine.

Three qualifications matter.

1. Today's ledger already includes `-march=znver3` with contraction disabled. The proposed incremental change is **enabling fused multiply-add**.
2. The 9.21% inference combines different jobs and assumes transferable multiplicative effects. The 11.99% observation comes from one node. Neither supplies an uncertainty interval.
3. The official build has copied Born evaluations and a different packing density. The page correctly acknowledges that its speedup may differ.

I would retain the proposed controlled measurement. Three nodes for 3.5 hours is 10.5 node-hours. The historical job makes this a plausible estimate, though the proposed official layout and timing plan need specification. Run the two official variants with matched seeds, balanced execution order and enough pairs to meet the new rule.

## 2.6 What the acceptance proposal still needs

### Drift and repeated acceptance

The anchor addresses a real problem but merely reporting its result leaves the response unspecified.

A sequence of changes can accumulate a material shift despite every incremental comparison passing. Repeated testing also changes the operational false-rejection rate. For illustration, ten independent comparisons each at 5% give a 40.1% chance of at least one false rejection. Shared references make the actual probability dependent.

Specify:

- Whether 5% applies per proposed build, per release or per optimization campaign.
- A policy for retries, changing seeds, adding runs and trying several compiler variants.
- A fixed final validation on independent seeds after selecting a winner.
- A mandatory review or hold when the cumulative anchor discrepancy exceeds its threshold.

Repeated attempts until a build passes create a separate risk of accepting a real regression.

### Anchor choice

The default Ninja sample is a sensible reproducible historical baseline. It is also a small sample selected from the same development campaign, with a cross-section already 0.91% above Release 1 and a possible Ninja offset discussed in the benchmark.

Keep two distinct references.

- A frozen, versioned anchor for cumulative regression checks.
- A larger independent reference for estimating same-version differences precisely.

Do not grow the frozen anchor by pooling successive accepted candidates. That can absorb the drift it is meant to detect. If its precision needs improving, generate additional independent runs of the frozen build under a specified protocol.

For candidates sharing the anchor's seeds, use paired errors. Applying an independent-sample threshold to correlated samples is inappropriate.

### Version changes and physical tolerances

The first build of a new MadGraph version needs a PI-approved baseline. Cross-version comparisons should document changed predictions, using the relevant jet, HT and other distributions alongside the existing 17 quantities.

PR 118 is evidence for including those observables. A gate dominated by inclusive particle summaries can miss changes directly relevant to the proposed tail sample.

Finally, ask the PI to specify which discrepancies would be scientifically unacceptable. If the goal is to demonstrate agreement within tolerances, use confidence bounds or equivalence criteria and an **inconclusive** outcome when the data cannot resolve them. A null rejection rule alone cannot provide that assurance.

# 3. Page B — chosen sample

## 3.1 Event-count arithmetic

The conversion is correct.

\[
10{,}000\ {\rm node\ hours}=3.6\times10^{10}\ {\rm node\ ms}.
\]

For generated count \(N\), generation cost \(G\), and subsequent cost \(S\),

\[
N_{\rm full}=\min\left(N,\frac{3.6\times10^{10}-NG}{S}\right),
\]

provided generation itself fits the budget.

The minimum is missing from the general expression in the script, although it does not affect the displayed cases.

| Case | Uniform fully simulated | Fully simulated from 1 billion | Generation node-hours |
|---|---:|---:|---:|
| 23.5 + 97.1 | 298.51 M | 128.73 M | 6,527.8 |
| 20.7 + 97.1 | 305.60 M | 157.57 M | 5,750.0 |
| 15 + 80 | 378.95 M | 262.50 M | 4,166.7 |
| 15 + 60 | 480.00 M | 350.00 M | 4,166.7 |

The displayed 262 M is Python's rounding of 262.5 M. I would print 262.5 M.

The alternatives also check out.

| Generated | Fully simulated at today's assumed costs |
|---:|---:|
| 298.51 M | 298.51 M |
| 300 M | 298.15 M |
| 500 M | 249.74 M |
| 1,000 M | 128.73 M |

Generating 300 million is close to the uniform optimum but is not literally the uniform sample. Approximately 1.85 million generated events are left without simulation.

The unmeasured FMA scenario should give a range of approximately **151–158 million** fully simulated events.

### The large missing cost assumption

The correct production budget is closer to

\[
NG+C_{\rm selection}+C_{\rm additional\ I/O}
+\sum_h Nq_hp_hS_h \leq B,
\]

where \(q_h\) is the true event-count fraction and \(S_h\) is the conditional mean simulation and reconstruction cost.

The 97.1 figure is the sum of separate ledger measurements, with the downstream stages measured on files without the current limit and window. Its transfer to the chosen mixture is unverified.

The sensitivity is substantial.

- One additional node-ms per generated event costs **10.3 million** fully simulated events at the assumed downstream cost.
- A 10% increase in the selected sample's average downstream cost reduces 128.7 million to **117.0 million**.
- The card's 128.7 million count leaves approximately **0.9 node-hours** of the nominal budget unallocated.

There is effectively no allowance for additional work, uncertainty or failures.

## 3.2 The stratum shares are not valid population estimates

This is the largest defect in Page B.

For positive unweighted event counts,

\[
P(A\cup B)\leq P(A)+P(B).
\]

For signed weights,

\[
W(A\cup B)=W(A)+W(B)-W(A\cap B).
\]

If the overlap has negative signed weight, subtracting it can increase the union above the sum of the individual signed fractions. More importantly, neither signed fraction gives the number of events that Geant4 must process.

For equal absolute weights, let \(f\) be the overall negative fraction and \(f_h\) the fraction in a stratum. Its signed share \(s_h\) and raw event-count share \(q_h\) obey

\[
s_h=q_h\frac{1-2f_h}{1-2f}.
\]

For illustration, with \(f=0.34\), a signed share of 4% would correspond to an event-count share of 6.4% if \(f_h=0.40\). The supplied material does not establish either the joint tail share or its negative fraction.

The page calls the numbers approximate and acknowledges the two effects. That disclosure is useful, but **“at most 4.0%,” “at most 15.0%” and “at least 81%” must all be removed.**

### What the script actually calculates

It assumes disjoint event-count shares of approximately

\[
(q_{\rm tail},q_{\rm middle},q_{\rm bulk})
=(0.0404,0.1496,0.8100).
\]

Given those assumptions, its allocation is internally consistent.

\[
p_{\rm bulk}
=\frac{0.128733-0.0404-0.25(0.1496)}{0.81}
\approx0.06288.
\]

That produces the stated 40.4, 37.4 and 50.9 million selected events.

The sensitivity to the unmeasured tail population is severe. Holding the middle share fixed solely to illustrate the dependence:

| Actual tail share | Tail simulated | Middle simulated | Budget remaining for bulk |
|---:|---:|---:|---:|
| 4.04% | 40.4 M | 37.4 M | 50.9 M |
| 8% | 80.0 M | 37.4 M | 11.3 M |
| 10% | 100.0 M | 37.4 M | **−8.7 M** |

At 10%, the proposed design is infeasible even before accounting for conditional simulation costs. These are sensitivity cases, not predictions of actual tail populations.

The script also needs to verify whether the top histogram counts events or individual top entries, define either-top versus specific-top selection, and check bin boundaries and overflow handling. The precision loop uses `e.index(lo)` and never checks `hi`. It cannot establish from the code alone that the selected bin covers the stated interval.

Define exclusive strata with explicit priority, for example tail first, middle among the remainder, then bulk. Count the resulting event IDs directly, split by sign, on the intended production generator.

## 3.3 Are the precision projections correct for signed NLO weights?

### Scaling within a comparable population

The usual \(1/\sqrt N\) scaling is reasonable for sufficiently independent events with stable weight and observable distributions and a suitable variance estimator.

For equal absolute weights and a negative fraction \(f\), the familiar effective-count ratio is

\[
\frac{N_{\rm eff}}{N}
=\frac{(\sum w)^2}{N\sum w^2}
=(1-2f)^2.
\]

The benchmark's 33.9% and 34.2% negative fractions yield approximately 10.4% and 10.0%. Thus the billion-to-100-million statement is reasonable as an effective-count description of total signed weight.

It is not a universal conversion for every observable or for the generator's reported cross-section integration uncertainty. Equal absolute weights were checked in two benchmark samples, not independently established here for every future production sample.

Using an already measured signed bin error as the starting point is appropriate in principle. There is no need to apply a second factor for negative weights. The underlying error calculation, run-level independence and histogram contents cannot be checked from `chosen_sample.txt` alone.

### The stratum scaling is conditional

The script uses

\[
r_{\rm chosen}=r_0\sqrt{\frac{259268}{10^9p_h}}.
\]

The \(10^9p_h\) denominator is defensible as an equivalent exposure for a bin wholly within stratum \(h\), under the assumed simple scaling. The measured bin error already incorporates the rarity of that bin. Multiplying by the stratum share again would double-count rarity.

The implied ratios relative to the uniform sample are correct under those assumptions.

| Stratum | Inclusion probability | Chosen standard error relative to uniform |
|---|---:|---:|
| Tail | 1 | 0.546× |
| Middle | 0.25 | 1.093× |
| Bulk | 0.06288 | 2.179× |

But the assignment of the bins is not generally correct.

- A top with pT 75–100 GeV can occur in an event with nine jets.
- An eight-jet event can have a top above 400 GeV.
- A five-jet event can have large ttbar pT.
- A reconstructed nine-jet event can originate from a generator event in any of the three strata.

The generator-level tail bins that directly imply tail membership are the best-supported examples. Even there, normalized distributions can carry denominator uncertainty and covariance from other strata.

The numerical precision table is consistent with its script. **It should be labelled an illustrative generator-level projection under single-stratum assumptions.** It currently reads as evidence about the fully reconstructed dataset.

## 3.4 Is the 2.0× inclusive error factor right?

The script computes

\[
R=\sqrt{\frac{N_u}{N}
\left(\frac{q_{\rm bulk}}{p_{\rm bulk}}
+\frac{q_{\rm middle}}{p_{\rm middle}}
+\frac{q_{\rm tail}}{p_{\rm tail}}\right)}
=2.009.
\]

The arithmetic is correct.

This is a weight-dispersion approximation with effectively equal relevant second moments across strata. It is not the variance ratio of an arbitrary signed reconstruction-level mean.

For a signed mean \(\mu\), the event contribution driving its first-order variance is proportional to

\[
X_i=w_i(Y_i-\mu).
\]

With independent Bernoulli selection and independent generated events, an illustrative variance ratio is

\[
R^2 \simeq \frac{N_u}{N}
\frac{\sum_h q_h E[X^2\mid h]/p_h}
     {\sum_h q_h E[X^2\mid h]}.
\]

The script's result follows when those conditional second moments are equal. For the proposed fixed-count sampling by stratum and sign, the variance calculation must also account for sampling without replacement and the fixed counts. Conditional variances and between-stratum variation enter differently.

A mean dominated by tail fluctuations can improve. One dominated by bulk fluctuations can approach the bulk loss. An observable predictable from generator information can do better with a properly constructed two-phase estimator.

The proposed generator-based correction is a good idea. It deserves a measured example because it could materially change the decision.

## 3.5 Is 1.83 a genuine cap?

For a direct event-count comparison of the same target bin, with the same event distribution and per-event information, yes.

\[
\sqrt{\frac{10^9}{298.507\times10^6}}=1.8303.
\]

A stratum cannot have inclusion probability above one. Fully retaining its events gives at most 3.35 times the expected count and therefore a factor 1.83 in statistics-limited precision under the stated scaling.

Call this an **exposure-based ceiling** for that comparison. It does not bound every possible estimator, the benefit of variance reduction using auxiliary information, or the precision of arbitrary reconstructed observables.

It also requires the budget to support full inclusion of the relevant tail. That is currently unknown.

## 3.6 Sign allocation and variance

Fixed counts of positive and negative events within exclusive strata can be beneficial. With identical absolute weights and equal inclusion fractions, they preserve sign composition up to integer rounding. Proper inverse-probability weighting can recover the generated signed stratum total exactly when the sign counts are known and the realized fractions are used.

The raw signed sum of the selected sample is generally smaller than the generated sum. The statement at B 65 should specify the weighted estimate or signed fraction.

Equal probabilities for the two signs are a reasonable simple design choice. They are not universally optimal. For a particular target and positive and negative subgroups, an allocation minimizing sampling variance at fixed cost typically depends on quantities of the form

\[
n_h\propto \frac{N_h\sigma_h}{\sqrt{c_h}},
\]

subject to inclusion limits. Here \(\sigma_h\) measures the relevant contribution's conditional spread and \(c_h\) the cost.

The signs may have different distributions of observables and different costs. Measure both before making an optimality claim.

Likewise, B 123–124 overstates the effect of unequal inclusion weights. They can increase variance, but deliberate oversampling can reduce variance for observables dominated by the oversampled strata.

## 3.7 Missing risks and scientific uses

The page identifies several important risks, especially ignored weights, migrations and generator-version changes. I would add the following.

| Missing issue | Why the PI needs it |
|---|---|
| **Scientific objective** | Which analyses justify trading 170 million fully simulated events for additional generator records and hard events? |
| **Conditional cost and job imbalance** | Enrichment may increase transport, reconstruction, memory, output size and long-running jobs. |
| **Rare detector failures and nonclosure** | Large reconstructed tails can originate from ordinary generator events. Cracks, fake jets, mismeasurement and unusual reconstruction failures may remain bulk-limited. |
| **Signed-weight ML use** | Negative physical weights and inverse inclusion factors complicate training losses, calibration and evaluation. A standard positive-weight loader is insufficient. |
| **Normalized quantities and correlations** | Efficiencies, resolutions, normalized histograms, ratios and unfolded quantities need uncertainty propagation and covariance estimates appropriate to the sampling design. |
| **Failure-dependent selection** | If simulated events fail disproportionately in particular strata, nominal inclusion probabilities no longer describe the delivered sample. |
| **Production flexibility** | A staged design could validate the generator, costs and performance before committing the entire budget. |
| **Alternative allocations** | A representative uniform core plus targeted enrichment may serve general-purpose users better. Compare it at the same budget. |
| **Storage and delivery** | Measure the selected sample's output size, generator format, indexing, data movement and long-term access cost. |

There are also positive uses worth stating more clearly. The billion-event generator record could support generator studies, truth-level rare-event searches, response modelling, generator-assisted estimators, and development of future simulation methods. These are distinct scientific benefits even when inclusive reconstruction precision gets worse.

The tracking claim at B 96–98 should be removed until supported by a particular efficiency, target precision, object correlations and systematic uncertainty. Counting millions of events alone cannot establish the systematic floor.

## 3.8 Dataset card

The core instruction to weight simulated events by \(w_i/p_i\) is right for estimating generated-population totals. The warning about raw histograms is important.

The card still needs to specify:

- Actual generator and shower versions, cards, sample definition and normalization.
- Actual generated and successfully reconstructed counts.
- Exclusive stratum definitions, construction order and sample counts by sign.
- Whether sampling was independent or fixed-count without replacement.
- Realized inclusion probabilities, seed convention and event identifiers.
- Treatment of failures, replacements and missing records.
- Procedures for signed totals, means, normalized distributions and uncertainty estimation.
- Separate flags distinguishing generated-only records from simulated records.

A more accurate proposed card would read:

> This release contains generator-level records for \(N\) ttbar events. A stratified sample of \(n\) events received the full Geant4 simulation and reconstruction chain. Selection used generator-level information and the sampling procedure documented below.
>
> Each record contains its signed generator weight, stratum, inclusion probability and simulation status. For a total over the generated population, sum the simulated contributions using the generator weight divided by the inclusion probability. For a signed mean, use the corresponding signed normalization, which is available from the complete generator sample.
>
> Raw counts of simulated events reflect the selection design. Use the supplied weighting and uncertainty procedures for physical distributions. Generator-only records contain no detector response.

Fill in counts and exact production definitions after validation. The statement about no fast or learned calorimeter simulation is consistent with the proposed chain.

The storage arithmetic itself is reasonable. At 1.76 MB per event, the two fully simulated samples occupy about 227 and 525 TB in decimal units. An additional 41 TB follows if the 41 kB generator-record assumption holds. Under that assumption the chosen product is about 268 TB before additional overheads. Include the ledger's lossless compact-copy option in any serious storage comparison.

# 4. What I would change so the PI can decide quickly

## Page A

Reduce the main page to one decision table, one proposed rule and one measurement request.

| Decision-relevant fact | Evidence |
|---|---|
| Present rule rejects good builds frequently | Approximately 42–45% in the supplied models and replays |
| Proposed paired method | Targets 5% per comparison, subject to corrected implementation and calibration |
| Historical candidate | `znver3` fails Release 1 at 2.20 SE, paired maximum 2.021 against estimated limit 3.078 |
| Estimated cross-section sensitivity | 27% for a 0.5% shift, 97% for 1%, marginal plug-in estimates |
| Important blind spot | About 5% marginal detection probability for a 1% shift in particles above 50 GeV |
| Potential production benefit | Approximately 5.5–7.1 million additional full events if the timing improvement transfers |
| Proposed research expense | Approximately 10.5 node-hours |

Move the complete historical table, power table, derivations and commands to an appendix. Remove the unfinished standalone “A” at line 41.

End with separate requests for a ruling on the statistical policy and authorization of the official-build measurement. Keep the MadGraph version decision separate.

## Page B

Lead with the scientific trade, including a middle option.

| Generated | Fully simulated | Maximum direct tail precision gain | Fully simulated events lost against uniform |
|---:|---:|---:|---:|
| 298.5 M | 298.5 M | 1.00× | — |
| 500 M | 249.7 M | 1.29× | 48.8 M |
| 1,000 M | 128.7 M | 1.83× | 169.8 M |

These are conditional budget estimates at today's average costs. The ceiling assumes complete inclusion of the relevant tail.

Remove the speculative future hardware rows from the main decision page. Move the detailed bin projections and draft card to an appendix.

Before asking for a production decision, obtain four results:

1. **Population.** Exclusive raw stratum counts, joint overlaps and signed composition on the production generator.
2. **Cost.** Measured generation, selection, storage, simulation and reconstruction cost by stratum.
3. **Scientific return.** Compare variance at fixed budget for named inclusive, tail, tracking, migration and ML uses. Use a fully simulated pilot with repeated retrospective selection and compare against its uniform results.
4. **Allocation.** Compare uniform production, 500 million generated, one billion generated, and a uniform core with enrichment under the same measured cost model.

The page should ask the PI which scientific objectives deserve priority. Choosing one billion generated events is itself a design decision that the current evidence does not justify.

# 5. Final verdicts

| Page | Verdict | Changes required |
|---|---|---|
| **A — generation gate** | **Ready after changes** | Correct the paired statistic and failure handling. Qualify and validate the 5% calibration. Relabel power and historical verdicts. Define anchor, drift, repeated testing and version-transition policies. Keep the FMA saving explicitly conditional on the official measurement. |
| **B — chosen sample** | **Not ready** | Obtain actual joint event counts and signed composition, measure conditional downstream costs, validate reconstruction-level precision and sampling uncertainties, compare alternative allocations, and revise the dataset card. |

**My recommendation to the PI:** retain the current production verdicts while commissioning the corrected paired analysis and the official FMA measurement. Keep uniform full simulation as the budget baseline. Treat the chosen-sample proposal as a research study until it demonstrates a scientific return for the loss of fully simulated events.
