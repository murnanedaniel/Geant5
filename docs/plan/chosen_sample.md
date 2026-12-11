# Proposal: a chosen sample for full simulation

Status: proposal for the PI, 2026-12-11. It changes what the dataset is, so it needs a decision record before any production.

## Proposal

- Generate 1 billion events and keep a generator-level record of every event.
- Fully simulate and reconstruct a sample chosen at generator level, with inclusion probabilities that are known for every
  event and stored with it. The strata are jet multiplicity, hard-jet and top kinematics, and the sign of the weight.
- Every simulated event gets the full chain of today: Geant4 and the stages after it. No fast or learned calorimeter
  simulation is used anywhere.
- The budget stays at 10,000 node-hours.

At today's costs this gives 1 billion generated events and 129 million fully simulated ones, against 299 million fully
simulated events if all events are treated alike. Quantities in the hard tails become up to 1.8 times more precise.
Quantities in the bulk become about 2.2 times less precise at reconstruction level. The rest of this page gives the numbers.

## How many events

`bench/plan/chosen_sample.py` (output in `results/plan-2026-12-11/chosen_sample.txt`). With G node-ms per event for
generation and S for everything after it, the fully simulated events are (3.6 × 10^10 - 10^9 × G) / S.

| Case | Generation | Geant4 and the stages after it | Uniform sample, all fully simulated | Fully simulated, with 1,000 M generated | Node-hours for generation |
|---|---|---|---|---|---|
| Today (ledger, 2026-12-11) | 23.5 | 97.1 | 299 M | 129 M | 6,528 |
| Today, with `-march=znver3` accepted ([gate proposal](generation_gate_rule.md)) | 20.7 | 97.1 | 306 M | 158 M | 5,750 |
| Assumed: generation 15, simulation 80 | 15 | 80 | 379 M | 262 M | 4,167 |
| Assumed: generation 15, simulation 60 | 15 | 60 | 480 M | 350 M | 4,167 |

The first two rows are measured costs. The last two are assumptions. The generation figure of 15 is the optimistic one of the
[idea register](../ideas.md#can-any-combination-reach-36). The two simulation figures assume that Geant4 becomes cheaper
again, for example with the GPU route, whose price for this detector nobody has measured.

- At today's costs the generation of a billion events takes 65% of the budget.
- The number of generated events is a free choice. With 500 million generated, 250 million can be fully simulated today.
  With 300 million generated it is 298 million, which is the uniform sample.
- The gain in the tails can't exceed the square root of (generated / uniform), because a stratum can't be simulated with a
  probability above one. With today's costs that limit is a factor of 1.83.

## An example of the strata

The shares come from the generator-level distributions of 259,268 events of the present process
(`results/generation-2026-12-08/physics/compare_pack16x16_nevt50.json`). Strata of this kind would be defined on the
generator record, before Geant4.

| Stratum | Definition (any of) | Share of events | Inclusion probability |
|---|---|---|---|
| Tail | top pT above 400 GeV (1.23%); 9 or more jets with pT above 30 GeV and \|eta\| below 4.5 (2.07%); ttbar pT above 500 GeV (0.73%) | at most 4.0% | 1 |
| Middle | top pT 250 to 400 GeV (7.26%); 8 jets (4.28%); ttbar pT 300 to 500 GeV (3.42%) | at most 15.0% | 0.25 |
| Bulk | the rest | at least 81% | 0.063 |

The shares are sums of the single distributions, so they are upper limits: an event can be in more than one class.
They are also signed fractions. The share of negative weights is larger in the tails, so the real event counts there are
larger than these. Both effects move budget between the strata, and the design would be fixed on the counts of a real sample.

With today's costs the 129 million fully simulated events would be:

| Stratum | Chosen sample | Uniform sample of 299 M |
|---|---|---|
| Tail | 40.4 M | 12.1 M |
| Middle | 37.4 M | 44.7 M |
| Bulk | 50.9 M | 241.8 M |

Within each stratum the selection would be balanced by the sign of the weight: the same probability for both signs, with
the number of events of each sign fixed rather than random. This keeps the signed sum of each stratum close to that of the
generated events. Selecting one sign more often than the other does not reduce the variance.

## Precision

The relative error of a bin, measured on 259,268 events with signed NLO weights, scaled to the number of events of its
stratum. All weights of a sample have the same absolute value, and about a third are negative, so a billion events have the
statistical power of about 100 million events of one sign for the total rate
([negative weights](../benchmarks/generation_packed.md#negative-weights)). The table includes this.

| Bin | Stratum | Measured, 259,268 events | Uniform, 299 M fully simulated | Chosen sample, fully simulated | Generator level, 1,000 M |
|---|---|---|---|---|---|
| Top pT 75 to 100 GeV | bulk | 1.5% | 0.044% | 0.096% | 0.024% |
| Top pT 300 to 400 GeV | middle | 3.8% | 0.113% | 0.123% | 0.062% |
| Top pT 400 to 500 GeV | tail | 8.2% | 0.241% | 0.131% | 0.131% |
| Top pT 500 to 700 GeV | tail | 16.0% | 0.471% | 0.257% | 0.257% |
| 5 jets | bulk | 1.2% | 0.036% | 0.078% | 0.019% |
| 8 jets | middle | 3.5% | 0.103% | 0.113% | 0.056% |
| 9 jets | tail | 5.8% | 0.171% | 0.094% | 0.094% |
| 10 jets | tail | 13.0% | 0.382% | 0.209% | 0.209% |
| ttbar pT above 500 GeV | tail | 7.0% | 0.205% | 0.112% | 0.112% |

For typical uses:

- Inclusive rates. The cross-section and the generator-level distributions come from all billion events and are 1.8 times
  more precise than in the uniform sample. A reconstruction-level mean over all events, taken from the simulated events alone,
  is 2.0 times less precise than in the uniform sample. Using the generator record of every event as a predictor, and the
  simulated events only for the difference between reconstruction and generator level, can recover part of this. How much
  depends on how closely the two levels follow each other, and we have not estimated it.
- Hard tails. Every event in the tail stratum is simulated. Bins there have 1.8 times smaller errors than in the uniform
  sample, the same as at generator level.
- Tracking and jet performance. Efficiencies and resolutions in the bulk are averages over many objects per event. With 51
  million simulated bulk events the statistical error of a tracking efficiency is far below the systematic ones, as it is with
  242 million. Jets and tops above a few hundred GeV, and very busy events, gain the same factor of 1.8 as the tail bins. For
  studies that need the natural mixture of events, for example training a model on unweighted events, the chosen sample has
  4.8 times fewer bulk events than the uniform sample, and its events carry weights that differ by a factor of 16 between strata.

## What the dataset card would say

> ColliderML Release 2, ttbar with up to two extra jets at NLO (MadGraph5_aMC@NLO with FxFx merging, Pythia 8).
> 1,000,000,000 events were generated. Their generator-level records are all published. 128,700,000 of them were
> fully simulated with Geant4 and reconstructed. They were selected at generator level, before any simulation, by a seeded
> random draw with a probability that depends on the stratum of the event (table of strata in this card). The probability
> is stored with every event. To estimate a quantity of the generated population, weight every simulated event with its
> generator weight divided by its inclusion probability. Unweighted histograms of the simulated events are not distributions
> of ttbar events. The simulation is the full simulation of the official chain, with no fast or learned calorimeter
> simulation. Events that were not simulated have generator-level records only.

## Risks

- Users who ignore the inclusion weights get distorted distributions. The card, the column names and the loaders would have
  to make the weight hard to miss. A model trained on the simulated events without weights learns the mixture of the strata. That
  mixture differs from the one of ttbar events.
- The strata are fixed before simulation. A study that needs a region the design left in the bulk gets 2.2 times larger
  errors than with the uniform sample, and nothing can be added later without new simulation.
- The selection variables are generator-level quantities. Events whose reconstruction differs strongly from their generator
  record, for example jets lost in cracks, are sampled by their generator content. This is unbiased with the weights, but
  the precision for such events follows the stratum of their generator record.
- Inclusion weights multiply the signed NLO weights. The weights then differ by a factor of 16 between strata, which
  increases the variance of anything that mixes strata.
- Two thirds of the budget is spent on generation before any simulated event exists, and the generator rule of the
  [gate proposal](generation_gate_rule.md) has to be settled first. A fault in the generator found later costs two thirds
  of the budget again.
- Storage: today a fully simulated event takes 1.76 MB on disk. 129 million take about 230 TB, against about 525 TB for
  the uniform sample. The generator records add 41 kB per event as the compressed HepMC that the runs write today, about 41 TB for a billion events.
- The selection runs between generation and Geant4. It needs jet clustering per event and a seeded draw that can be
  repeated. We expect its cost to be small against 23.5 node-ms, and we have not measured it.
- The shares of the strata above come from a 3.5.9 sample. A newer MadGraph changes the tails, by a third for events with
  very large HT in the draft PR 118. The design would be made on the version used
  for production.

## What is not checked

- The joint distribution of the strata variables. The shares are upper limits from single distributions.
- The share of negative weights per stratum, which sets the true event counts and the effective precision in the tails.
- The gain from using the generator record as a predictor for reconstruction-level quantities.
- The cost of the selection step and of writing a billion generator records.
- Whether 1 billion is the best number of generated events. The page shows 300 and 500 million as other points.
