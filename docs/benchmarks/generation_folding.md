# Folding against negative weights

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

## Other options against negative weights, on paper

None of these was run. MC@NLO-Delta and Born spreading are for the PI to decide about. We scaled published reductions to our sample, separately for each parton multiplicity
(`results/generation-folding-2026-12-10/paper_estimates.py`). The published processes and cuts differ from ours, so the figures show the size of a possible gain and no more.

| Option | f, scaled | Generation, against now | Figure of merit | Change |
|---|---|---|---|---|
| Now | 33.9% | 1 | 1266 | |
| MC@NLO-Delta | 20% to 25% | 2 to 3 | 440 to 690 | -65% to -46% |
| MC@NLO-Delta with folding 221 | 18% | 6 to 9 | 600 to 770 | -53% to -39% |
| Born spreading | 32% | 1.1 to 1.3 | 1060 to 1090 | -17% to -14% |
| All options of the new version, without Delta | 19% | 3.6 | 500 | -60% |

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

The same paper has sums over emission histories and over FKS sectors, which lower f further. With all options except Delta the negative fraction of merged W + jets falls from 14.3% to 8.6%
at our merging scale of 40 GeV, for four times the CPU. Our f is more than twice as large, and we assumed the same relative reduction. So the last row of the table is the least certain one.
The new version also has a faster FxFx clustering. That was most of the CPU in their example and is about 4% of ours (job 62969557).

On paper, the options that reach H events have a much larger possible gain than folding. Geant4 and the stages after it are four fifths of the chain, so a slower generation costs little.
They all change the definition of the sample.
