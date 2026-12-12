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

## Results: B against A

Job 63016605 ran on one node on 11 December 2026 and used 7.3 node-hours. All 132 runs of each sample ended well: 1,083,541 merged events in A and 1,342,592 in B.
The job was marked as failed because the summary of A broke under the Python 3.6 of the compute nodes. We wrote that summary by hand from the kept files, and the fix is in `gen_summary.py`.
The full table, with about 120 quantities, is in [`results/fxfx-version-2026-12-11/compare_old_new.txt`](https://github.com/murnanedaniel/Geant5/blob/wp3/generation-fxfx-fix/results/fxfx-version-2026-12-11/compare_old_new.txt), with the summaries of both samples.

Jets are anti-kt with R = 0.4, pT above 25 GeV and |η| below 2.5. Additional jets are jets without a top decay product within ΔR = 0.4. Rates are in pb. The error of the ratio comes from a bootstrap over the runs.

| Quantity | A, 3.5.9 | B, 3.5.17 | B / A |
|---|---|---|---|
| Merged cross-section | 1558.6 ± 4.4 | 1520.1 ± 4.0 | 0.975 ± 0.004 |
| Negative fraction after merging | 0.3397 | 0.3259 | 0.960 ± 0.002 |
| Merged over parton events | 0.469 | 0.581 | 1.239 ± 0.001 |
| Two partons at NLO | 273.3 ± 2.8 | 207.8 ± 2.1 | 0.760 ± 0.011 |
| One parton at NLO | 466.6 ± 3.0 | 495.2 ± 2.3 | 1.061 ± 0.008 |
| No parton at NLO | 818.7 ± 2.6 | 817.1 ± 2.6 | 0.998 ± 0.004 |
| Two additional jets | 348.2 ± 2.2 | 322.5 ± 1.7 | 0.926 ± 0.007 |
| Four or more additional jets | 78.1 ± 1.3 | 66.6 ± 1.0 | 0.853 ± 0.019 |
| Leading jet pT above 200 GeV | 180.4 ± 1.7 | 154.9 ± 1.2 | 0.859 ± 0.011 |
| Leading jet pT above 500 GeV | 9.50 ± 0.46 | 6.90 ± 0.30 | 0.726 ± 0.050 |
| Second jet pT above 200 GeV | 51.6 ± 0.9 | 42.9 ± 0.6 | 0.832 ± 0.018 |
| Third jet pT above 150 GeV | 30.1 ± 0.7 | 24.7 ± 0.5 | 0.820 ± 0.026 |
| Fourth jet pT above 100 GeV | 49.3 ± 0.9 | 41.0 ± 0.7 | 0.832 ± 0.020 |
| HT above 800 GeV | 64.6 ± 1.0 | 51.3 ± 0.7 | 0.795 ± 0.017 |
| HT above 1200 GeV | 11.0 ± 0.4 | 7.5 ± 0.3 | 0.681 ± 0.041 |
| Top pT above 300 GeV | 68.0 ± 1.2 | 63.2 ± 0.8 | 0.928 ± 0.020 |
| m(tt) above 800 GeV | 117.4 ± 1.4 | 117.6 ± 1.0 | 1.002 ± 0.015 |
| pT(tt) above 200 GeV | 165.9 ± 1.5 | 123.4 ± 1.1 | 0.744 ± 0.010 |
| Closest additional jets, ΔR below 0.6 | 65.7 ± 1.0 | 44.2 ± 0.8 | 0.673 ± 0.016 |
| Closest additional jets, ΔR 0.6 to 0.8 | 72.4 ± 1.0 | 51.3 ± 0.7 | 0.708 ± 0.014 |
| Closest additional jets, ΔR 0.8 to 1.0 | 58.0 ± 0.9 | 44.2 ± 0.7 | 0.762 ± 0.016 |
| Mean number of central charged particles | 68.46 ± 0.06 | 67.36 ± 0.06 | 0.984 ± 0.001 |

A null test on 60 runs of A, split in two halves, gave no difference of three standard errors or more. The largest was 2.5.

Against the expectations above:

- The changes of the cross-section, of the leading jet above 200 GeV and of the charged particles lie in the expected ranges.
- Events with two partons at NLO fall, and the third and fourth jet and HT fall by more than the leading jet, as expected.
- The negative fraction falls to 32.6%, less than the expected 28 to 32%.
- Top pT above 300 GeV falls by 7 ± 2%, slightly more than expected.
- Close pairs of additional jets fall by 24 to 33% below ΔR = 1. The note on 3.5.17 made us expect a rise.

### Which fix causes which change

This part is inference. B against A measures the sum of the three fixes, and no sample here separates them.

- The fall of events with two partons, of the hard jet tails and of pT(tt), together with the larger share of events kept by the merging, fits the cut fix of 3.5.11: in 3.5.9 the parton cut was at 1 GeV, so the merging in Pythia removed more events, and the release notes report too many hard jets.
- The fall of close jet pairs may also come from the 3.5.11 cut fix, larger than the rise expected from 3.5.17. We haven't tested this.
- A build of 3.5.11 would split the two releases (about 8 to 10 node-hours). It is on hold until it is clear what the releases need.
- The point weights (#555) are off in A and B. Sample C measures them.

### Cost

The timing of job 63016605 isn't a cost figure, because A ran at low priority beside the grid steps of B. Job 63034766 measured both versions in the official layout of 24 runs per node, with the tuned build, the Born copies and the grids of A and B. Each of the two nodes ran both versions with the same seeds, in opposite order (`results/fxfx-cost-2026-12-11/`).

| Pack | Node | Merged events | Survival | Wall | node-ms per merged event |
|---|---|---|---|---|---|
| 3.5.9, first | nid006313 | 196,900 | 0.469 | 1,794 s | 9.11 |
| 3.5.17, second | nid006313 | 243,923 | 0.581 | 1,549 s | 6.35 |
| 3.5.17, first | nid006354 | 244,680 | 0.583 | 1,548 s | 6.32 |
| 3.5.9, second | nid006354 | 197,067 | 0.469 | 1,811 s | 9.19 |

- Per merged event 3.5.17 needs 0.69 times the node time of 3.5.9. The two nodes agree to within 1%.
- With the power of an event from the large samples above (0.121 against 0.103), the cost per effective event is 0.59 times that of 3.5.9.
- The merging keeps 24% more events, and a parton event costs 18% less CPU. Both follow from the fixes, so this saving comes with the physics change.
- Both versions used grids at accuracy 0.003. The official figure uses production grids at 0.001, so this ratio doesn't replace it.

The official figure doesn't change. A new generator version of the golden unit needs Daniel's decision.

## Results: C against B

Job 63034756 built 3.5.17 again with the point weights of #555 and made both grid steps with the seeds of B. Then it generated events with new seeds. The grid steps took 4.9 hours, so the time for events ended after 112 of the planned runs. C has 1,134,108 merged events. All 112 runs ended well (`compare_b_c.txt`).

| Quantity | B | C | C / B |
|---|---|---|---|
| Merged cross-section | 1520.1 ± 4.0 | 1542.3 ± 3.4 | 1.015 ± 0.004 |
| Two partons at NLO | 207.8 ± 1.9 | 220.2 ± 2.2 | 1.060 ± 0.015 |
| One parton at NLO | 495.2 ± 2.2 | 503.0 ± 2.4 | 1.016 ± 0.007 |
| No parton at NLO | 817.1 ± 2.6 | 819.1 ± 2.4 | 1.002 ± 0.004 |
| Two additional jets | 322.5 ± 1.7 | 332.8 ± 1.9 | 1.032 ± 0.008 |
| Leading jet pT above 200 GeV | 154.9 ± 1.2 | 155.8 ± 1.6 | 1.006 ± 0.013 |
| HT above 800 GeV | 51.3 ± 0.7 | 51.5 ± 0.9 | 1.004 ± 0.022 |
| Top pT above 300 GeV | 63.2 ± 0.8 | 62.5 ± 0.9 | 0.990 ± 0.019 |
| Closest additional jets, ΔR below 0.6 | 44.2 ± 0.9 | 43.9 ± 0.7 | 0.993 ± 0.026 |
| Negative fraction after merging | 0.3259 | 0.3259 | 1.000 ± 0.002 |

- The cross-section rises by 1.5 ± 0.4%, where we expected 0.5%.
- Events with two partons at NLO rise by 6.0 ± 1.5%, where we expected 1%. The sums of the grid files point the same way: the absolute cross-section of the channels with two partons is 3.2% higher in C.
- The shapes of the tails don't change beyond their errors, as expected. The differences of three to four standard errors in the jet counts follow the rise of events with two partons.
- C used 27% more CPU per merged event than B. The two samples ran on different nodes, without pairing, and C made its own grids, so its upper bounds differ from those of B. We don't take this as a cost of the point weights.

