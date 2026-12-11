# Folding against negative weights

**Closed on 2026-12-11: folding is not adopted.** The best point estimate is a 5 ± 3% lower cost of the chain per effective event, with setting 121. It holds only if the CPU ratio of the pilot carries over to the
grids of the production. No folded setting passed the physics gate. A larger physics test isn't planned.

WP3, a study approved by the PI on 2026-12-10. Nothing here changes the production or the official total. The prediction below was committed before
the first run with folding.

## Question

Which folding setting gives the lowest cost of the whole chain per effective event for our ttbar sample?

The figure of merit is (generation + 93.8 + 13.5) / (1 - 2f)², in node-ms per effective event. 93.8 is Geant4, 13.5 is the stages after it
([chain](../hill_climb.md)), and f is the fraction of negative weights after merging. All our weights have the same size, so (1 - 2f)² is the statistical power
of an event for the total rate. For a shape the power differs from bin to bin, so we also give the effective events per bin for the top pT, HT and the number of jets.

## What folding does in version 3.5.9

The run card has `folding`, three numbers for the radiation variables xi, y and phi. Allowed are powers of two up to 8. We write a setting as three digits: 111 is the default, without folding.
The grids of the first step are always made without folding. The second step and the event generation use the setting, so every setting needs its own second step.

For every point the event loop evaluates the real emission, the counterterms and the Born terms once per fold. It evaluates the loops once, in the first fold (`fks_singular.f`).
The weights of the S events, which have Born kinematics, are then summed over the folds before the sign is taken. H events, which have one more parton, are not summed.
So folding can remove negative S events and no negative H events. [arXiv:2002.12716](https://arxiv.org/abs/2002.12716) says the same.

## Where our negative weights are

We matched the merged events of five runs of job 62992446 to their parton events through the momenta of the top quarks (`bench/generation/gen_sh_merged.py`).
All 40,292 events have a partner.

| Parton multiplicity | Type | Share of merged events | Negative within the type | Negative, of all events |
|---|---|---|---|---|
| 0 | S | 22.2% | 7.8% | 1.7% |
| 0 | H | 8.1% | 63.2% | 5.1% |
| 1 | S | 25.8% | 21.5% | 5.6% |
| 1 | H | 15.0% | 64.3% | 9.7% |
| 2 | S | 16.0% | 33.5% | 5.4% |
| 2 | H | 12.9% | 50.5% | 6.5% |
| All | S | | | 12.7% |
| All | H | | | 21.3% |

Of the 33.9% negative weights, 21.3 points come from H events. If folding removed every negative S event and cost nothing, f would be 28.5%
and the figure of merit would fall by 44%. No setting can do better.

## Is the prediction of the physics unchanged?

Folding is meant to change the sampling only, and [arXiv:2002.12716](https://arxiv.org/abs/2002.12716) finds no significant difference in its distributions. There is one reservation for our version.
[arXiv:2611.06769](https://arxiv.org/abs/2611.06769) shows that folding is free of bias only if the information passed to the shower with an S event doesn't depend on the radiation variables.
According to that paper the starting scale depended on them in some regions in all versions up to 3.8. In 3.5.9 the code picks one fold at random by the size of its weight and passes on its scale
(`update_shower_scale_Sevents_v2`). So a small shift of the distributions is possible. The test below can only limit its size.

## Prediction

The papers give the negative S fraction with folding for single processes. We took the relative reduction of the process closest to each multiplicity:
ttbar without partons, W + jet for one parton and Hbb for two (the first table of [arXiv:2310.04160](https://arxiv.org/abs/2310.04160)). For two partons with 441 we assumed somewhat more reduction than in that table. The values for 211 and 121 are guesses between the neighbours.
The cost factors are guesses too, guided by the same table. Generation without folding is taken as 23 node-ms per event.

| Setting | f after merging | Power (1 - 2f)² | Generation, node-ms | Figure of merit | Against the default | Generation at which the setting breaks even |
|---|---|---|---|---|---|---|
| 111 | 33.9% | 0.103 | 23 | 1263 | | |
| 211 or 121 | 33.0% | 0.115 | 37 | 1250 | -1% | 38 |
| 221 | 32.2% | 0.127 | 55 | 1284 | +2% | 53 |
| 441 | 31.5% | 0.137 | 161 | 1960 | +55% | 66 |

We expect a gain of a few percent at most, from a light setting, and a clear loss with 441. The script is `results/generation-folding-2026-12-10/prediction.py`.

## Pilot

Every arm uses the build with copied Born evaluations at `-O3 -march=znver3 -ffp-contract=off`, the same first grid step and the same cards except `folding`.

1. Second grid step, one node in regular, all arms side by side, with a lower accuracy than in production (`req_acc = 0.003`).
   At the production value of 0.001 the long channels take eight hours on one core. The arm with 441 runs at 0.01 and gives only f at parton level,
   from the signed and the absolute cross-section that the step reports. Estimate: 3 node-hours.
2. Event generation and shower, two nodes in regular. 16 runs of 16 cores with 7,000 events each, with the other four arms in opposite order on the two nodes.
   Estimate: 4.5 node-hours. This gives f after merging to about 0.2 points per arm, and the cost per merged event.
3. The best setting against the default with decision [0007](../decisions/0007-generation-acceptance.md), 17 quantities and the cross-section,
   with more events if the pilot sample is too small. Estimate: up to 4 node-hours.

In all about 8 node-hours for the pilot and 12 with the test. The grid step is set-up cost and is counted apart from the cost per event.
The grids are less precise than those of the production in all arms, so the costs are compared with the 111 arm of the pilot.

What ran differently:

- We stopped the arm with 441 early, to give its cores to the others.
- The last channels of 221 came from a second worker in the same job, and one channel (gg to ttgg, 81) from a run at `req_acc = 0.01`.
- Step 3 was done only on the events of step 2.
- The grids took 3.7 node-hours (job 62998153).
- The events took 4.5 node-hours (job 63009542).

## Result

If the CPU ratios of the pilot also hold for our production grids, 121 and 221 lower the figure of merit by about 5%, at two standard errors. 211 doesn't help. Two seeds are left out of every setting (see [the fault](#a-fault-in-the-pilot)).

| Setting | Merged events | f after merging | Negative S | Negative H | Power | CPU per event, against 111 | Pilot as it ran, node-ms per event |
|---|---|---|---|---|---|---|---|
| 111 | 98,546 | 33.69 ± 0.15% | 12.3% | 21.4% | 0.106 | 1 | 11.3 |
| 211 | 99,982 | 32.96 ± 0.15% | 10.2% | 22.7% | 0.116 | 1.63 | 30.4 |
| 121 | 99,963 | 32.33 ± 0.15% | 8.3% | 24.1% | 0.125 | 1.62 | 42.6 |
| 221 | 101,505 | 31.27 ± 0.15% | 6.7% | 24.5% | 0.140 | 2.46 | 46.3 |

Folding removes negative S events, as expected. The share of negative H events rises, because fewer events are left.
The columns for S and H count all runs that ended well, also the two seeds, because the matching wasn't saved per seed. Their sum agrees with f within 0.1 points.
The last column has the whole time of the two packs with the pilot grids, also the failed runs. Most of the rise comes from waiting 30 minutes before a stuck run was ended, so we compare the CPU time.

| Setting | Generation at production grids, node-ms | Figure of merit | Against 111 | Predicted | Generation at which the setting breaks even |
|---|---|---|---|---|---|
| 111 | 23.5 (measured, job 62992446) | 1230 | | | |
| 211 | 38 | 1253 | +2 ± 3% | -1% | 36 |
| 121 | 38 | 1164 | -5 ± 3% | -1% | 46 |
| 221 | 58 | 1178 | -4 ± 2% | +2% | 65 |

The errors are statistical. They come from bootstrap samples of the 30 seeds, the same seeds for all settings. For the folded settings the generation cost is an estimate: the measured cost of 111 times the ratio of the CPU times per event in the pilot. It assumes that this ratio is the same for grids of production accuracy, which we haven't measured.

- The ratio of the pack times is smaller and would give a gain of 11% for 221. We don't use it: the short packs left a third of the node idle with 111 and less with folding.
  The CPU time in the production layout corresponds to about 90% of the node.
- Without leaving out the two seeds the changes are the same within 0.4 points.
- The second grid step is paid once. In the pilot it took 74 CPU hours without folding. With 221 it took 210. For the production accuracy we expect about 500 CPU hours for 221, some two node-hours.
- The arm with 441 was stopped after 50 channels, a tenth of all. There f at parton level fell from 37.5% to 34.5%, at ten times the CPU. That is far beyond its break-even.

### Shapes

For some bins we list the effective number of events in the pilot samples, about 100,000 events each. The last two columns are the chain cost per effective event in the bin against 111, with the generation cost used above.

| Quantity | Bin | Effective, 111 | 121 | 221 | Cost, 121 | Cost, 221 |
|---|---|---|---|---|---|---|
| Top pT | below 50 GeV | 1531 | 1930 | 2197 | -11 ± 6% | -9 ± 6% |
| Top pT | 100 to 150 GeV | 2814 | 3211 | 3862 | -1 ± 5% | -5 ± 3% |
| Top pT | 200 to 300 GeV | 1135 | 1491 | 1446 | -14 ± 7% | +2 ± 5% |
| HT | 100 to 200 GeV | 1798 | 2159 | 2379 | -6 ± 5% | -2 ± 7% |
| HT | 300 to 500 GeV | 3710 | 4468 | 5272 | -6 ± 4% | -8 ± 4% |
| HT | 500 to 800 GeV | 1352 | 1517 | 1604 | 0 ± 10% | +10 ± 7% |
| Jets | 3 | 1581 | 1746 | 2102 | +2 ± 6% | -2 ± 6% |
| Jets | 6 or more | 3230 | 3821 | 4595 | -5 ± 5% | -9 ± 4% |

The power itself falls by a factor of two to three towards high HT and many jets. The gain from folding shows no clear trend with any of the three quantities at this precision.

### Physics test

We compared each setting with the 111 arm by decision [0007](../decisions/0007-generation-acceptance.md), on the events of the pilot. None is accepted by the rule as written.

| Setting | Within two standard errors | Beyond |
|---|---|---|
| 211 | 16 of 17 | merging survival +1.46 ± 0.28% |
| 121 | 16 of 17 | merging survival +1.44 ± 0.31% |
| 221 | 15 of 17 | merging survival +3.00 ± 0.38%, particles with pT of 20 to 50 GeV -2.2 ± 1.1% |

- The merging survival counts events without their sign. Folding writes fewer pairs of positive and negative S events, so the mixture of types changes and this count can move.
  The signed count per requested event rises by 18.3 ± 1.3% for 221. From the absolute cross-sections of the grid step we expect 18.5%. The merged cross-section agrees with 111 within its error of 1.1%. Neither shows that the shapes are the same.
- The shift of the particles between 20 and 50 GeV is 2.04 standard errors. One such value among 15 is not unusual, but this sample can't exclude a real shift of one to two percent.

The survival errors come from pairs of runs with the same seed. Whether the rule should use the signed survival for a setting like this is a decision for the PI. The cross-section already contains the same information.

## A fault in the pilot

Five of the 96 runs with folding failed, always with one of two seeds, 91000015 or 92000012. In each of them one channel job ended with status 139, a segmentation fault. MadGraph then waited for ever, and our own script
killed the run after 30 minutes, which gives the run the status 137. We trace the fault to our restart of the second grid step.

- MadGraph keeps an upper bound for the virtual part of every channel. The second grid step starts it from the stored virtual cross-section and lets it grow by at most a factor of two per point. A start at zero stays at zero.
- A normal run starts from the first grid step. We started from the finished production grids, and three of the 498 channels have a zero there: the code never updates the sum when the first iteration had no virtual point.
- With a bound of zero, the event generation accepts every virtual trial, also one without any contribution. As the first event of a job this is a crash, later it can be a wrong event.

We repeated the failed channel job of each run on the login node, with the unmodified process file for the pinned image. The last column uses the bound of the production grids for the three channels with a zero bound.

| Run | Channel job | Bound zero | Positive bound |
|---|---|---|---|
| 211, seed 91000015 | gg to ttgg, 61 | status 139 | ends well |
| 121, seed 91000015 | gg to ttgg, 61 | status 139 | ends well |
| 221, seed 91000015 | gg to ttgg, 61 | status 139 | ends well |
| 121, seed 92000012 | uu̅ to ttgg, 38 | status 139 | ends well |
| 221, seed 92000012 | uu̅ to ttgg, 38 | status 139 | ends well |

For the job of 211 we also ran builds with -O3, with and without the copied Born evaluations, and both crash in the same way. So in this job neither the flags nor the copies cause the fault. The other four were not repeated with these builds.
In 15 further folded jobs with another seed, the events of the patched, the unpatched and the unmodified build are identical.

All 498 bounds are positive in the two process files we inspected, `ttbar_fxfx_pr8.tgz` and `ttbar_fxfx_pr9_ninja.tgz`. So the fault can't come from a zero bound in runs with these files. We make no statement about other process files. In the three channels, production with these files never generates a virtual event
([generation page](generation.md#channels-without-virtual-events)).

We estimate that 0.03 to 0.04% of the parton events of the folded settings come from the faulty path. This is small against the statistical errors above.
`gen_fold_grids.sh` now starts the bound from the first grid step, and `gen_fold_process.sh` refuses grids with a zero bound. For packs on the plan line `#end_failed`, `gen_run.sh` ends a run 30 s after a channel job has failed.

## The accuracy of the grids matters for the cost

The 111 arm cost 11.3 node-ms per event in the pilot, and production costs 23.5. The pilot grids come from fewer points, so their upper bounds are lower.

| Grids | Trial points per event | Events above the bound, non-virtual | Virtual |
|---|---|---|---|
| Production, `req_acc = 0.001` | 181 | 1.8% | 6.7% |
| Pilot, `req_acc = 0.003` | 73 | 3.9% | 13.5% |

An event above its bound is written too rarely. So the cheaper grids can distort the sample, and 11.3 is no measurement of a production cost. Less precise grids save more generation time than folding costs, and their effect on the physics would need a study of its own.

## Other options against negative weights, on paper

None of these was run. MC@NLO-Delta and Born spreading are for the PI to decide about. We scaled published reductions to our sample, separately for each parton multiplicity, and for the last row in total
(`results/generation-folding-2026-12-10/paper_estimates.py`). We assumed that the signed cross-section of every multiplicity stays and that the CPU factors carry over. The published processes and cuts differ from ours, so the figures show the size of a possible gain and no more.

| Option | f, scaled | Generation, against now | Figure of merit | Change |
|---|---|---|---|---|
| Now | 33.9% | 1 | 1266 | |
| MC@NLO-Delta | 20% to 25% | 2 to 3 | 440 to 690 | -65% to -46% |
| MC@NLO-Delta with folding 221 | 18% | 6 to 9 | 600 to 770 | -53% to -39% |
| Born spreading | 32% | 1.1 to 1.3 | 1060 to 1090 | -17% to -14% |
| All options of the new version, without Delta | 20% | 3.6 | 550 | -57% |

### MC@NLO-Delta

It multiplies the cross-section of the H events by the probability that the shower makes no emission between its starting scale and the real emission, and moves the rest to the S events
([arXiv:2002.12716](https://arxiv.org/abs/2002.12716)). Negative H events, our larger part, become fewer. Every colour line also gets its own starting scale.

- Change in the sample: the matching is another one, with the same NLO accuracy. The distributions move. For the pT of the hard system the newer paper reports differences to MC@NLO of at most about 10%.
- Availability: our version has the switch `mcatnlo_delta`. The run card code refuses showers other than Pythia 8 and doesn't look at the merging. [arXiv:2611.06769](https://arxiv.org/abs/2611.06769) says Delta isn't available with FxFx merging yet.
  So our merged sample can't use it today without new work in the generator.
- Estimate: the first table of [arXiv:2002.12716](https://arxiv.org/abs/2002.12716) gives f with and without Delta. We used ttbar for no extra parton and W + jet for one. For two partons we used Hbb at the high end of f and W + jet at the low end.
  That paper gives two to three times the running time.

### Born spreading

It moves the Born term within the radiation variables to where the rest of the S weight is negative. The integral over these variables stays.
So it acts on S events only, like folding, and the same floor of 28.5% holds.

- Change in the sample: none from the spreading itself, if the starting scales depend on Born quantities only. The new version of [arXiv:2611.06769](https://arxiv.org/abs/2611.06769) has such scales and our version doesn't.
  So we would have to change the version. According to the paper the new scales change the pT of the ttbar system by a few percent over most of its range, and distributions of merged W + jets by up to 14% near the merging scale.
  That is a new definition of the sample.
- Estimate: section 7 of that paper gives the share of negative S events per multiplicity for merged W + 0, 1, 2 jets. The CPU time rises by 12% there, and by up to 31% for most single processes.

### The new version as a whole

The same paper has sums over emission histories and over FKS sectors, which lower f further. The baseline of the paper is the new version with these options off. With all options except Delta the negative fraction of merged W + jets falls from 14.3% to 8.6%
at our merging scale of 40 GeV, for four times the CPU. Our f is more than twice as large, and we assumed the same relative reduction. So the last row of the table is the least certain one.
The new version also has a faster FxFx clustering. That was most of the CPU in their example and is about 4% of ours (job 62969557).

On paper, the options that reach H events have a much larger possible gain than folding. Geant4 and the stages after it are four fifths of the chain, so a slower generation costs little.
They all change the definition of the sample.
