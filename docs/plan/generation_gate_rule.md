# Proposal: generation acceptance with a 5% false-rejection rate

Status: proposal for the PI, 2026-12-11. Nothing changes until a decision record replaces
[decision 0007](../decisions/0007-generation-acceptance.md). All verdicts elsewhere keep the rule as it stands.

## Proposal

1. A build whose parton records are identical as printed to an accepted build needs no statistical test. This is how the
   `-O3` build, the build without fused multiply-add and the copied Born evaluations were accepted, and it stays.
2. A build that keeps the grids and the seeds (compiler options, patches of generated code, layouts) is compared with the
   accepted build in the same job, on the same seeds, with at least 48 runs. For each quantity of decision 0007 the
   difference is taken run by run. The build is accepted if the largest |t| of the quantities is below the 95% point of
   the same statistic under random sign flips of whole runs. For 48 runs that point is 3.08.
3. A build with new grids, a new process or a new MadGraph version is compared with a sample of the accepted build of the
   same MadGraph version, with independent seeds, at the familywise limit that the gate already prints (`familywise_z`,
   2.97 for 17 quantities at 5%).
4. Every accepted build is also compared with a fixed anchor sample, and the result is reported. The anchor would be the
   389,546 events of the default `-O` Ninja build of job 62945517. A shift of the anchor comparison beyond the limit of
   item 3 goes to the PI and does not reject the build by itself.
5. Changes of the physics definition (folding, MC@NLO-Delta, another MadGraph version) go to the PI, whatever the result of the test.
6. Comparisons with Release 1 stay on the benchmark pages as information.

Under items 2 and 3 a build with unchanged physics is rejected in 5% of cases. Under decision 0007 it is 43 to 45%.

## Why decision 0007 rejects good builds

Decision 0007 rejects a build if any of 17 quantities is beyond two standard errors. With the correlations of the quantities
taken from the runs, a build with exactly the physics of the reference is rejected in 43 to 45% of cases. This holds at
all three sample sizes computed ([how often the rule rejects a good build](../benchmarks/generation_packed.md#how-often-the-rule-rejects-a-good-build),
`results/generation-o3-2026-12-10/false_rejection.json`). More events don't help, because the limit shrinks with the error.
For a 5% rate the limit has to be 2.9 to 3.0 standard errors.

The second problem is the reference. Release 1 was made with MadGraph 3.5.8, before the FxFx fixes of 3.5.11 to 3.5.17. The
draft [PR 118](https://github.com/murnanedaniel/Geant5/pull/118) measures 3.5.17 against 3.5.9 with the same cards:

| Quantity, 3.5.17 over 3.5.9 | Ratio |
|---|---|
| Merged cross-section | 0.975 ± 0.004 |
| Events with HT above 1200 GeV | 0.68 ± 0.04 |

 A
comparison with Release 1 tests agreement with a generator known to have these faults. If production moves to a newer version,
Release 1 can't be the reference at all.

## Power

Power is the probability to reject a build whose only change is a shift of 0.5% or 1% in one quantity. It is computed with
the standard errors of the samples below and the limit of each rule, in the normal approximation
(`bench/gate/gen_rule_power.py`, `results/plan-2026-12-11/power.json`). For the familywise rules the other 16
quantities add at most the 5% of a good build.

| Column | Comparison | Limit |
|---|---|---|
| 0007 | Release 1, 48 test runs. The power counts this quantity alone; the rule rejects a good build in 43 to 45% of cases anyway. | 2 |
| Familywise | Release 1, the same samples | 2.97 |
| Unpaired | Two samples of 48 runs of the same version with independent seeds. The errors come from the run-to-run spread of the 48 runs of the default build. | 2.97 |
| Paired | The default build against the `-march=znver3` build on the same 48 seeds | 3.08 |

| Quantity | Standard error: Release 1 / unpaired / paired | Power for 0.5%: 0007 / familywise / unpaired / paired | Power for 1% |
|---|---|---|---|
| Cross-section per run | 0.53% / 0.67% / 0.20% | 0.15 / 0.02 / 0.01 / 0.27 | 0.46 / 0.14 / 0.07 / 0.97 |
| Merging survival per run | 0.11% / 0.16% / 0.06% | 0.99 / 0.93 / 0.57 / 1.00 | 1.00 / 1.00 / 1.00 / 1.00 |
| Stable particles | 0.28% / 0.17% / 0.12% | 0.41 / 0.12 / 0.51 / 0.83 | 0.94 / 0.72 / 1.00 / 1.00 |
| Central particles | 0.40% / 0.26% / 0.15% | 0.22 / 0.04 / 0.15 / 0.60 | 0.69 / 0.31 / 0.82 / 1.00 |
| Particles with pT of 5 to 10 GeV | 0.54% / 0.37% / 0.18% | 0.14 / 0.02 / 0.05 / 0.36 | 0.44 / 0.13 / 0.40 / 0.99 |
| Particles with pT of 20 to 50 GeV | 0.93% / 0.73% / 0.38% | 0.08 / 0.01 / 0.01 / 0.04 | 0.18 / 0.03 / 0.06 / 0.33 |
| Particles with pT above 50 GeV | 1.57% / 1.07% / 0.70% | 0.06 / 0.00 / 0.01 / 0.01 | 0.09 / 0.01 / 0.02 / 0.05 |
| Particles with \|eta\| above 4 | 1.31% / 0.82% / 0.60% | 0.06 / 0.01 / 0.01 / 0.01 | 0.11 / 0.01 / 0.04 / 0.08 |

- The paired test has the highest power for every quantity, because a run and its partner share most of their events. For a
  1% shift of the cross-section the power is 97%.
- The familywise limit against Release 1 costs power. For the cross-section it falls from the 0007 column to the next in
  the table.
- For builds with new grids, the unpaired same-version test is weaker than Release 1 for the two per-run quantities. Release 1
  has 199 runs, and the same-version reference here has 48. A larger reference closes this: the anchor sample of
  item 4 can grow with every accepted build of the same version.
- None of the rules finds a 1% shift in the particles above 50 GeV or in the forward particles at 48 runs. That is a limit of
  the sample size, and it holds for decision 0007 too.

## What each rule would have decided

All generation builds with a gate result in `results/`. The column "largest" gives the largest |difference| in standard
errors and the quantity. The paired column is computed only where an accepted build ran in the same job with the same seeds.

| Build or layout | Test sample | Largest, against its reference | 0007 | Familywise, 2.97 | Paired, same job |
|---|---|---|---|---|---|
| Present process, 16 runs, `nevt_job = 50` | 32 runs, 259,268 events | 1.53, cross-section | accepted | accepted | no partner |
| Present process, unsplit | 26 runs, 211,113 events | 1.15, pT 20 to 50 GeV | accepted | accepted | no partner |
| Present process, 4,375 events per run | 95 runs, 192,513 events | 1.66, pT 20 to 50 GeV | accepted | accepted | no partner |
| Ninja, first 16 runs | 16 runs, 129,850 events | 1.82, pT 20 to 50 GeV | accepted | accepted | 2 of 17 quantities: cross-section +0.64 ± 0.87%, survival +0.04 ± 0.16% against the present process |
| Ninja, both run sizes | 32 runs, 181,654 events | 1.42, pT 10 to 20 GeV | accepted | accepted | |
| Ninja, wrong cross-section input (an error of ours) | 32 runs | 13.3, cross-section | rejected | rejected | |
| Ninja `-O`, job 62945517 | 48 runs, 389,546 events | 1.73, cross-section | accepted | accepted | the partner |
| Ninja `-O3` | 48 runs | 1.73, cross-section | accepted | accepted | identical records, no test needed |
| Ninja `-O3 -march=znver3` | 48 runs, 389,446 events | 2.20, cross-section | rejected | accepted | accepted, largest \|t\| 2.02 (\|eta\| 0.5 to 1), limit 3.08 |
| Folding 121, against 111 of the same job | 30 runs | 4.71, survival | rejected | rejected | rejected: \|t\| 4.68, limit 3.18 |
| Folding 211 | 30 runs | 4.90, survival | rejected | rejected | rejected: \|t\| 5.45, limit 3.16 |
| Folding 221 | 30 runs | 8.54, survival | rejected | rejected | rejected: \|t\| 7.89, limit 3.17 |
| Split against unsplit, present process | 16 runs, 15 quantities | 1.35 | incomplete | incomplete | |
| Release 1 procedure in the image | 2 runs | 1.52 | incomplete | incomplete | |

- The rules differ for one build, `-march=znver3`. Its cross-section differs from the default build of the same job by
  +0.08 ± 0.20%, and its largest paired |t| is 2.02.
- The folding settings are rejected by all three rules, by the survival, which counts events without their sign. They change the
  definition of the sample and go to the PI under item 5 in any case.
- The present process against the Ninja process (job 62941020) has summaries for the Ninja runs only, so the paired
  test there has the two per-run quantities. A full paired test would need the 16 summaries of the present process, which
  can be made from the HepMC files on scratch without a new run.
- The draft PR 118 (MadGraph 3.5.17) has a cross-section ratio 6 standard errors from one. Any of the rules would reject it.

## What `-march=znver3` would save

The build with fused multiply-add has no ledger row. Its figures are on two pages:

| Comparison | node-ms per event | Change |
|---|---|---|
| Three nodes, job 62945517: `-O3` against `-O3 -march=znver3` | 28.3 against 24.5 | -13.4% |
| One node, nid200031, job 62950091: without against with fused multiply-add | 26.53 against 23.35 | -12.0% |
| Without fused multiply-add against `-O3`, one node, job 62960686 | 27.50 against 28.84 | -4.6% |

From the first and the last row, fused multiply-add alone gives about 9%. The second row gives 12% on one node. The
official generation figure today is 23.5 node-ms, with the copied Born evaluations and 24 runs per node. If the same
fraction holds there, fused multiply-add saves 2.2 to 2.8 node-ms. This agrees with the 2 to 3 of the review. It was not measured on the
official build: the Born patch removes part of the work, and we don't know whether fused multiply-add speeds up the rest by
the same fraction.

| | Chain, node-ms per event | Events in 10,000 node-hours |
|---|---|---|
| Today | 120.6 | 298.5 million |
| With fused multiply-add | 117.8 to 118.4 | 304.1 to 305.6 million |

That is 5.6 to 7.1 million more events, about 2%.

To accept it under the proposed rule, one job like 62945517 would run the official build with and without fused
multiply-add on the same 48 seeds. That is three nodes for about 3.5 hours, some 10 node-hours of research budget. It would give the paired test and the
official cost at the same time. Not submitted.

## What the proposal does not settle

- Drift. A chain of paired acceptances can move step by step by amounts that no single test resolves. Item 4 reports the
  distance to the anchor, but at 48 runs it finds a 1% shift of the cross-section in few cases.
- The sign-flip limit assumes that the run differences are symmetric when the physics is the same. Builds that change only the
  last digits fit this. It is not tested on more than one pair of builds.
- The power figures use the normal approximation and one sample of each kind. They are estimates.
- The anchor is a 3.5.9 sample with the FxFx faults of PR 118. It can show that builds stay the same. It can't show that they agree with a generator without these faults.
- Items 2 and 3 replace a two-standard-error limit with one near three. Real shifts of 1 to 2 standard errors pass more often.
  For a 1% shift of the cross-section this is offset only for builds that can be paired.

## How to check the numbers

```bash
R=<scratch>/geant5_gen/runs/62945517; S=<work area>/gen/gen_sum/62945517
python3 bench/gate/gen_paired_rule.py \
    --a $R/ninja_n0 $R/ninja_n1 $R/ninja_n2 --sa $S/ninja/ninja_n{0,1,2}_run_%k.parquet \
    --b $R/o3znver3_n0 $R/o3znver3_n1 $R/o3znver3_n2 --sb $S/o3znver3/o3znver3_n{0,1,2}_run_%k.parquet
```

The power table comes from `bench/gate/gen_rule_power.py` with the gate result of the `-march=znver3` build, the paired result above, and the 48 runs of the default build. The outputs are in `results/plan-2026-12-11/`.
