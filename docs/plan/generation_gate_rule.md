# Proposal: generation acceptance with a 5% false-rejection rate

Status: proposal for the PI, 2026-12-11. Nothing changes until a decision record replaces
[decision 0007](../decisions/0007-generation-acceptance.md). All verdicts elsewhere keep the rule as it stands.

## For the decision

| | Evidence |
|---|---|
| Decision 0007 rejects good builds often | A build with exactly the physics of the reference is rejected in 42 to 45% of cases, from a model and from a replay of the gate on drawn runs |
| A paired test against the accepted build | A nominal 5% per comparison, which assumes that the run differences are symmetric when the physics is the same and that the pairs are independent |
| The one build on which the rules differ | `-march=znver3`: 2.20 standard errors from Release 1 in the cross-section; paired against the default build of the same job, largest \|t\| 1.96, limit 3.08 |
| Cross-section, paired | Smallest shift at the limit 0.62%; detected in about 27% of cases at 0.5% and 97% at 1% (plug-in estimates from one pair of builds) |
| A blind spot of every rule at 48 runs | Particles above 50 GeV: a shift of 2.15% reaches the limit of the paired test, 3.14%, 4.66% and 3.19% that of 0007, the familywise and the unpaired test; forward particles 1.84% to 3.89% |
| What fused multiply-add would bring | An estimated 5.5 to 7.1 million more events in the budget; the official build was not measured |
| Cost of the measurement | One job, three nodes, about 3.5 hours: about 10.5 node-hours of research budget |

Two rulings are asked for: the statistical policy below, and the measurement of the official build with fused multiply-add.
A change of MadGraph version is a separate decision.

## Proposed rule

1. Identity. A build whose parton records are identical as printed to an accepted build, and whose merged events have equal
   summaries, needs no statistical test. This is how the `-O3` build, the build without fused multiply-add and the copied Born
   evaluations entered the official figure (their ledger rows say "no gate of its own" and give the identity checks). The rule
   would write this practice down.
2. Same grids and seeds. A build that keeps the grids and the seeds (compiler options, patches of generated code, layouts) is
   compared with the accepted build in the same job, on the same planned seeds, with at least 48 pairs. The planned seeds are
   given as a manifest, and both builds are checked against it before any statistics. For each of the 17
   quantities of decision 0007 the difference of a pair is log(new / accepted). The statistic is the largest |t| of the 17. Its
   p-value comes from random sign flips of whole runs, recomputed for every comparison. The build is accepted if p is above 0.05.
   The 5% is a nominal target per comparison: it assumes that the run differences are symmetric about zero when the physics
   is the same, and that the pairs are independent. A comparison with fewer pairs, a planned seed that is missing or failed in
   either build, a seed outside the plan, an input that is not finite or not positive, or a constant nonzero difference is
   incomplete and decides nothing.
3. New grids, a new process. The new build is compared with a sample of the accepted build of the same MadGraph version with
   independent seeds. The nominal limit is the familywise value that the gate prints (2.97 for 17 quantities at 5%). This limit
   is not yet calibrated for two samples of this kind.
4. Anchor. Each MadGraph version has one frozen anchor sample, fixed when the PI approves the baseline of that version (item 6).
   For 3.5.9 we suggest the 389,546 events of the default `-O` Ninja build of job 62945517. Every accepted build is also
   compared with the anchor of its version, and the result is reported: paired as in item 2 where the planned seeds overlap,
   unpaired as in item 3 otherwise. The anchor is never pooled with later builds. If more precision is needed, more runs of the
   frozen build are made. When the anchor comparison goes beyond its limit, production holds until the PI rules.
5. Repeated tests. The 5% applies per build. A build that fails is not tested again on new seeds without a ruling. When several
   variants are tried and the best is chosen, the chosen one is tested once more on new seeds before it is accepted.
6. Versions and definitions. The first build of a new MadGraph version, and changes of the physics definition (folding,
   MC@NLO-Delta), go to the PI. A new version needs a baseline approved by the PI, and its comparison would add the jet, HT
   and top observables of the [physics check](../benchmarks/generation_packed.md#physics-check) to the 17 quantities.
7. Comparisons with Release 1 stay on the benchmark pages as information.

A test that finds no difference does not show that two builds are close enough for a given use. If the PI wants that, the rule
needs tolerances per quantity and an outcome "unresolved" when the data can't settle them.

## Why decision 0007 rejects good builds

Decision 0007 rejects a build if any of 17 quantities is beyond two standard errors. The rate for a build with the physics of
the reference was estimated in two ways
([how often the rule rejects a good build](../benchmarks/generation_packed.md#how-often-the-rule-rejects-a-good-build),
`results/generation-o3-2026-12-10/false_rejection.json`):

| Test runs | Model with the correlations | Replay, inverse-variance weights | Replay, weights by events |
|---|---|---|---|
| 16 | 43.3% | 45.1% | 45.1% |
| 48 | 43.5% | 44.8% | 42.5% |
| 96 | 43.5% | 44.8% | 42.1% |

These are estimates. Nobody has counted repeated good builds. More events don't lower the rate, because the limit shrinks with the
error. For 5% the limit would be 2.9 to 3.0.

The second problem is the reference. Release 1 was made with MadGraph 3.5.8. The draft
[PR 118](https://github.com/murnanedaniel/Geant5/pull/118) compares 3.5.17 with 3.5.9 on the same cards:

| Quantity, 3.5.17 over 3.5.9 | Ratio |
|---|---|
| Merged cross-section | 0.975 ± 0.004 |
| Events with HT above 1200 GeV | 0.68 ± 0.04 |

This shows that the versions differ. It doesn't measure 3.5.8, and it doesn't say which version describes nature better. It
does mean that a comparison with Release 1 tests agreement with one particular older version.

## Detection of a shift

Marginal detection probability: the chance that one quantity alone crosses the limit when only that quantity is shifted by
0.5% or 1%. Normal approximation, with the standard errors of the samples below and the limit of each rule
(`bench/gate/gen_rule_power.py`, `results/plan-2026-12-11/power.json`). It is a plug-in estimate from one sample of each kind.
Nobody has measured the power.

| Column | Comparison | Limit |
|---|---|---|
| 0007 | Release 1, 48 test runs; this quantity alone, while the rule rejects 42 to 45% of good builds anyway | 2 |
| Familywise | Release 1, the same samples | 2.97 |
| Unpaired | Two samples of 48 runs of one version with independent seeds; errors from the spread of the 48 runs of the default build | 2.97 |
| Paired | The default build against the `-march=znver3` build on the same 48 seeds | 3.08 |

| Quantity | Standard error: Release 1 / unpaired / paired | Detection at 0.5%: 0007 / familywise / unpaired / paired | At 1% | Shift at the limit: 0007 / familywise / unpaired / paired |
|---|---|---|---|---|
| Cross-section per run | 0.53% / 0.67% / 0.20% | 0.15 / 0.02 / 0.01 / 0.27 | 0.46 / 0.14 / 0.07 / 0.97 | 1.05% / 1.57% / 1.98% / 0.62% |
| Merging survival per run | 0.11% / 0.16% / 0.06% | 0.99 / 0.93 / 0.57 / 1.00 | 1.00 / 1.00 / 1.00 / 1.00 | 0.22% / 0.33% / 0.47% / 0.20% |
| Stable particles | 0.28% / 0.17% / 0.12% | 0.41 / 0.12 / 0.51 / 0.83 | 0.94 / 0.72 / 1.00 / 1.00 | 0.56% / 0.83% / 0.50% / 0.38% |
| Central particles | 0.40% / 0.26% / 0.15% | 0.23 / 0.04 / 0.15 / 0.60 | 0.69 / 0.31 / 0.82 / 1.00 | 0.80% / 1.20% / 0.77% / 0.46% |
| Particles with pT of 5 to 10 GeV | 0.54% / 0.37% / 0.18% | 0.14 / 0.02 / 0.05 / 0.36 | 0.44 / 0.13 / 0.40 / 0.99 | 1.08% / 1.60% / 1.09% / 0.56% |
| Particles with pT of 20 to 50 GeV | 0.93% / 0.73% / 0.38% | 0.08 / 0.01 / 0.01 / 0.04 | 0.18 / 0.03 / 0.06 / 0.33 | 1.86% / 2.76% / 2.16% / 1.16% |
| Particles with pT above 50 GeV | 1.57% / 1.07% / 0.70% | 0.06 / 0.01 / 0.01 / 0.01 | 0.09 / 0.01 / 0.02 / 0.05 | 3.14% / 4.66% / 3.19% / 2.15% |
| Particles with \|eta\| above 4 | 1.31% / 0.82% / 0.60% | 0.06 / 0.01 / 0.01 / 0.01 | 0.11 / 0.01 / 0.04 / 0.08 | 2.62% / 3.89% / 2.43% / 1.84% |

- Among the three rules with a 5% rate, the paired test has the best chance for every quantity in the table. Against
  decision 0007 it is lower for the quantities with large errors, because its limit is higher.
- For new grids, the unpaired test is weaker than Release 1 for the two per-run quantities. The reason is the size of the
  references: 199 runs for Release 1, 48 here. More runs of the frozen build would close this (item 4).
- At 48 runs every rule has a low chance to detect a 1% shift of the particles above 50 GeV or of the forward particles. The
  shift that reaches the limit is about 2% for the paired test and larger for the other three (last column).

## What each rule would have decided

All generation builds with a gate result in `results/`. "Largest" is the largest |difference| in standard errors against
the reference of that gate. The familywise column applies 2.97 to the same comparisons; it is not a replay of item 3. The
paired column needs an accepted build in the same job with the same seeds. The gates of the folding pilots compared each
setting with setting 111 of the same job, unpaired and with 30 runs on each side. Their reference was not Release 1
(`results/generation-folding-2026-12-10/gate_*_pilot.json`, field `reference_events`). Their paired results use the 32
planned seeds of that job, of which 30 or 31 ran in both settings.

| Build or layout | Test sample | Reference of the gate | Largest | 0007 | Familywise | Paired, same job |
|---|---|---|---|---|---|---|
| Present process, 16 runs, `nevt_job = 50` | 32 runs, 259,268 events | Release 1 | 1.53, cross-section | accepted | accepted | no partner |
| Present process, unsplit | 26 runs, 211,113 events | Release 1 | 1.15, pT 20 to 50 GeV | accepted | accepted | no partner |
| Present process, 4,375 events per run | 95 runs, 192,513 events | Release 1 | 1.66, pT 20 to 50 GeV | accepted | accepted | no partner |
| Ninja, first 16 runs | 16 runs, 129,850 events | Release 1 | 1.82, pT 20 to 50 GeV | accepted | accepted | incomplete: 16 pairs and 2 of 17 quantities against the present process |
| Ninja, both run sizes | 32 runs, 181,654 events | Release 1 | 1.42, pT 10 to 20 GeV | accepted | accepted | |
| Ninja, wrong cross-section input (an error of ours) | 32 runs | Release 1 | 13.3, cross-section | rejected | rejected | |
| Ninja `-O`, job 62945517 | 48 runs, 389,546 events | Release 1 | 1.73, cross-section | accepted | accepted | the partner |
| Ninja `-O3` | 48 runs | Release 1 | 1.73, cross-section | accepted | accepted | identical records (item 1) |
| Ninja `-O3 -march=znver3` | 48 runs, 389,446 events | Release 1 | 2.20, cross-section | rejected | accepted | accepted: \|t\| 1.96 (\|eta\| 0.5 to 1), limit 3.08, p = 0.55 |
| Folding 121 | 30 runs | 111 of the same job | 4.71, survival | rejected | rejected | incomplete, 30 pairs: \|t\| 4.65, limit 3.18 |
| Folding 211 | 30 runs | 111 of the same job | 4.90, survival | rejected | rejected | incomplete, 31 pairs: \|t\| 5.44, limit 3.16 |
| Folding 221 | 30 runs | 111 of the same job | 8.54, survival | rejected | rejected | incomplete, 30 pairs: \|t\| 7.93, limit 3.17 |
| Split against unsplit, present process | 16 runs, 15 quantities | unsplit | 1.35 | incomplete | incomplete | |
| Release 1 procedure in the image | 2 runs | Release 1 | 1.52 | incomplete | incomplete | |

- The rules differ for `-march=znver3` only. Run by run its cross-section differs from the default build by +0.07 ± 0.20%. The
  offset of +1.16% from Release 1 is mostly in the default build with these seeds too (+0.91%). The gate pools runs and the
  paired test averages log ratios of runs, so the two numbers are not computed the same way.
- The folding pilots have fewer pairs than item 2 requires, so their paired results are exploratory. Folding is a definition
  change (item 6) in any case. It changes the survival, which counts events without their sign. Whether it changes the
  prediction is open ([folding](../benchmarks/generation_folding.md#physics-test)).
- The wrong-input row shows that the gate rejects a gross input error. It is no evidence of sensitivity to small physics changes.

## What fused multiply-add would save

Today's official build already has `-march=znver3` without fused multiply-add. The change is to enable it. That build has no
ledger row:

| Comparison | node-ms per event | Change |
|---|---|---|
| Three nodes, job 62945517: `-O3` against `-O3 -march=znver3` | 28.3 against 24.5 | -13.4% |
| One node, job 62960686: `-O3` against `-O3 -march=znver3` without fused multiply-add | 28.84 against 27.50 | -4.6% |
| One node, job 62950091: without against with fused multiply-add | 26.53 against 23.35 | -12.0% |

The first two rows give 9.2% for fused multiply-add alone, from different jobs. The last row gives 12.0% on one node. Neither
has an error. Applied to today's 23.5 node-ms, which includes the copied Born evaluations and 24 runs per node, they give:

| | Generation | Chain | Events in 10,000 node-hours |
|---|---|---|---|
| Today | 23.5 | 120.6 | 298.5 million |
| 9.2% less generation | 21.3 | 118.4 | 304.0 million |
| 12.0% less generation | 20.7 | 117.8 | 305.6 million |

That is 5.5 to 7.1 million more events, about 2%. The Born patch removes part of the work, and we don't know whether fused
multiply-add speeds up the rest by the same fraction. The review's 2 to 3 node-ms agrees with this range.

The measurement: one job with the official build with and without fused multiply-add on the same 48 planned seeds, in
alternating order, three nodes for about 3.5 hours (about 10.5 node-hours). It gives the paired test of item 2 and the official
cost. Not submitted.

## What is not settled

- Symmetry. The sign flips assume that the 17 differences of a run, taken together, are symmetric about zero when the physics is
  the same. Log ratios change sign when the builds are exchanged. Symmetry is not tested beyond the one pair of builds here.
- Independence of the pairs. The 48 runs ran on three nodes. We did not check whether the differences cluster by node or order.
- The estimand. The paired test averages log ratios of runs, the gate pools the events. For small differences they agree; we
  have not shown how far.
- The detection probabilities are plug-in estimates. The covariance of another pair of builds can be different.
- Drift. Each paired acceptance can move by an amount that no single test resolves. The anchor reports the sum, but at 48 runs
  it detects a 1% shift of the cross-section in few cases.
- The anchor is a 3.5.9 sample. It can show that builds stay the same. It can't show which version describes nature better.

## How to check the numbers

```bash
R=<scratch>/geant5_gen/runs/62945517; S=<work area>/gen/gen_sum/62945517
python3 bench/gate/gen_paired_rule.py --plan 81000003:16 82000003:16 83000003:16 \
    --a $R/ninja_n0 $R/ninja_n1 $R/ninja_n2 --sa $S/ninja/ninja_n{0,1,2}_run_%k.parquet \
    --b $R/o3znver3_n0 $R/o3znver3_n1 $R/o3znver3_n2 --sb $S/o3znver3/o3znver3_n{0,1,2}_run_%k.parquet
```

`bench/gate/gen_rule_power.py` takes the gate result of the `-march=znver3` build, this paired result and the 48 runs of the
default build. The folding comparisons use `--plan 91000003:16 92000003:16` and are incomplete: planned seeds are missing and there are fewer than 48 pairs. `bench/gate/test_gen_paired_rule.py` tests the input checks on made-up packs. All outputs are in
`results/plan-2026-12-11/`.
