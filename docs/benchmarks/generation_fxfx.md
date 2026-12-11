# The FxFx fixes of MadGraph 3.5.17

WP3, ordered by the project lead on 2026-12-11. Our generator and the released ttbar samples use MadGraph 3.5.8 or 3.5.9. Both have errors in the FxFx merging that later releases fix.
This page measures the size of the change in the physics first, and then the cost. Nothing here changes the production or the official total. A new version is a change of the golden unit, so the PI decides about it.

The plan and the expectations below were committed before the first job.

## What was fixed

| Fix | Release | What changes in the code |
|---|---|---|
| Order of two steps in the real-emission term | 3.5.11 | The prefactors of the real emission are now computed before the FxFx scales are set (`driver_mintMC.f`) |
| Cut on the resolved partons | 3.5.11 | The cut on the parton jets uses the value `ptj` = 20 GeV, where it had a fixed 1 GeV (`cuts.f`) |
| Same measure in MadGraph and Pythia | 3.5.17 | The parton cut uses the exclusive kT distance, as the veto in Pythia does. Two close partons above the scale are no longer cut away (`cuts.f`) |

The [release notes](https://github.com/mg5amcnlo/mg5amcnlo/blob/3.x/UpdateNotes.txt) say that the first error gave too many events with negative weight and too many jets at high pT, mostly in samples with 2 or 3 jets at NLO.
For the last one they report too few events with two jets closer than 1 in ΔR, mostly in boosted events.

One more change isn't in any 3.5 release: [MadGraph7 #555](https://github.com/MadGraphTeam/MadGraph7/pull/555) weights the iterations of the second grid step by their number of points ([bounds page](generation_bounds.md#the-stored-cross-sections-are-too-low)).
We keep it as a separate switch (`gen_point_weights.py`).

We wrote the process p p to ttbar with both versions and compared the files. Apart from the fixes, the amplitude routines have other names for temporary variables and some helper files differ. `born.f` is the same text.

## Samples

| Sample | MadGraph | Second grid step | Iterations weighted by |
|---|---|---|---|
| A | 3.5.9 | pilot accuracy, 0.003 | their own error |
| B | 3.5.17 | 0.003 | their own error |
| C | 3.5.17 | same iterations as B | number of points |

- The cards are the same files for all three. All use the official compiler flags and the copied Born evaluations.
- A uses the pilot grids of the [folding study](generation_folding.md), with the bound of the production grids in the three channels that had a zero bound. B makes both grid steps itself.
- The grids of A and B have the same accuracy, so the loss above the bounds should be similar. It isn't the same, and this stays a systematic error of the comparison. In the pilot the loss was 3.9% of the non-virtual and 13.5% of the virtual part, as absolute cross-section.
- B against A gives the effect of all fixes in 3.5.17. C against B gives the effect of the point weights, first from the channel sums and then with events.
- We can't split B against A into the three fixes. This would need a build of 3.5.11 and one more grid run.

## Statistics

We plan 132 runs of 17,500 parton events per sample, about one million merged events. With a negative fraction of 34%, the power of an event is 0.10. For a tail with a tenth of the events the error of the ratio of two samples is then 1.4%. For a tail with a twentieth it is 2%.
So a change of 5% in such a tail gives at least 2.5 standard errors. For rarer tails the table states the error.

Seeds: the 132 numbers from 93000003 on for A, and from 94000003 on for B. No earlier job used them.

The errors come from the spread between the runs. With about 90 quantities, two or three lie above two standard errors by chance. So we call a difference seen from three standard errors on.

## Expectations

These are guesses from the code and the release notes.

| Quantity | B against A |
|---|---|
| Negative fraction after merging | falls from 33.7% to between 28 and 32% |
| Merged cross-section | changes by less than 5% |
| Share of events with two partons at NLO | falls |
| Leading jet pT above 200 GeV | falls by 5 to 15% |
| Third and fourth jet, HT above 800 GeV | fall by more than the leading jet |
| Top pT above 300 GeV | changes by less than 5% |
| Closest additional jets, ΔR below 1 | the share rises by 5 to 20% |
| Charged particles | fall by 1 to 3% |
| Generation cost | within 20% of A at the same grid accuracy |

For C against B we expect +0.5% in the signed cross-section, +1% in the events with two partons, and no visible change of any shape.

## Runs and budget

1. One regular job on one node (`bench/jobs/generation_version_job.sh`): it writes and compiles 3.5.17, makes both grid steps, and then the events of B. The events of A run at low priority on the cores that the grid steps leave idle. Estimate: 10 node-hours.
2. C: the sums in the grid files of B replaced by the sums with point weights, then events. Estimate: 3 node-hours.
3. Cost of B with production grids, only if the physics is accepted. This has a budget of its own in the order.

The limit is 15 node-hours for the steps here, and 40 together with the bounds study. The job ends before the maintenance on 16 December.

Stop rule: a failed grid step isn't repeated without a report. With less than half of the planned events we report the table as it is, with its errors.
