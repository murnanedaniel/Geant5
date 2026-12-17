# Proposal: a chosen sample for full simulation

Status: a study proposal for the PI, 2026-12-11. It is no production plan. It would change what the dataset is, so a production
decision would need a decision record and the four results listed below.

## The trade

Generate more events than can be fully simulated, keep a generator-level record of each, and fully simulate a sample chosen
at generator level with known inclusion probabilities: all events of rare classes, a fraction of the common ones. Every
simulated event gets the full chain of today, Geant4 and the stages after it, with no fast or learned calorimeter
simulation. The budget stays at 10,000 node-hours.

At today's costs (generation 23.5 node-ms per event, Geant4 and the stages after it 97.1):

| Generated | Fully simulated | Fully simulated events given up | Largest gain in precision for a fully kept class |
|---|---|---|---|
| 298.5 M | 298.5 M (the uniform sample) | none | 1.00 |
| 500 M | 249.7 M | 48.8 M | 1.29 |
| 1,000 M | 128.7 M | 169.8 M | 1.83 |

- The last column is a ceiling: the square root of the generated events over those of the uniform sample, because a class
  can't be simulated with a probability above one. It holds for counts in a class that is kept whole, if the budget allows it.
- How the precision of other reconstruction-level quantities changes depends on the quantity. For bins that lie in the bulk
  class of the example below, the error is 2.2 times that of the uniform sample.
- Generator-level quantities come from all generated events. With 1 billion they are 1.83 times more precise than in the
  uniform sample.
- At today's costs the generation of a billion events takes 65% of the budget.

## Questions for the PI

1. Which uses should the dataset serve first? The trade pays off for studies of rare hard events, of the generator itself,
   and for methods that use the generator record of every event. It costs studies that need the natural mixture of events,
   among them most machine-learning uses.
2. Is a dataset whose simulated events carry inclusion weights acceptable for those uses?
3. Should a pilot be run before any decision?

## What a decision would need

None of these exists today.

1. Population. Exclusive classes in a fixed order (tail first, then the middle among the rest, then the bulk), counted event
   by event on the generator version used for production, split by the sign of the weight.
2. Cost. Generation, the selection step, Geant4, the stages after it and storage, measured per class. Hard events may cost
   more than the average of 97.1.
3. Return. For named uses (an inclusive rate, a hard tail, a tracking efficiency, a jet response, a training set), the error
   at a fixed budget, from a fully simulated pilot sample on which the selection is replayed many times and compared with
   uniform subsets of the same cost.
4. Allocation. The uniform sample, 500 million generated, 1 billion generated, and a uniform core with an enriched tail, all
   with the measured costs.

The first could be made from the HepMC files of earlier runs on scratch, without a new run. The second and third need jobs.
We have not estimated their cost and request none here.

## Illustrative numbers

These show the scale of the trade. They rest on assumptions that the four results above would replace.
`bench/plan/chosen_sample.py` makes all of them (`results/plan-2026-12-11/chosen_sample.txt`).

### Costs

| Case | Generation | Geant4 and after | Uniform, all fully simulated | Fully simulated, 1,000 M generated |
|---|---|---|---|---|
| Today, measured | 23.5 | 97.1 | 298.5 M | 128.7 M |
| Fused multiply-add enabled, estimated ([gate proposal](generation_gate_rule.md)) | 20.7 to 21.3 | 97.1 | 304 to 306 M | 151 to 158 M |
| Assumed | 15 | 80 | 378.9 M | 262.5 M |
| Assumed | 15 | 60 | 480.0 M | 350.0 M |

The assumed rows are not measurements. 15 is the optimistic generation figure of the
[idea register](../ideas.md#can-any-combination-reach-36). The simulation figures assume that Geant4 becomes cheaper again,
for example with a GPU route whose price for this detector nobody has measured. The 97.1 is a sum of separate measurements,
and the stages after Geant4 were timed on files without the readout window.

The margin is small. One node-ms more per generated event costs 10.3 million simulated events. If the whole selected sample
costs 10% more downstream than the average of 97.1, it loses 11.7 million. If only the 40.4 million tail events of the
example below cost 10% more, it loses about 4.0 million.

### An example of classes

The shares are signed fractions of the single distributions of 259,268 generated events of the present process
(`results/generation-2026-12-08/physics/compare_pack16x16_nevt50.json`). They are not event counts. With signed weights a
union can be larger than the sum of its parts, and the share of negative weights changes from bin to bin, so these sums don't
bound the counts.

| Class | Definition (any of) | Sum of the signed shares | Inclusion probability |
|---|---|---|---|
| Tail | top pT above 400 GeV; 9 or more jets with pT above 30 GeV and \|eta\| below 4.5; ttbar pT above 500 GeV | 4.0% | 1 |
| Middle | top pT 250 to 400 GeV; 8 jets; ttbar pT 300 to 500 GeV | 15.0% | 0.25 |
| Bulk | the rest | 81% | 0.063 |

If these sums were event fractions, which they are not, the 128.7 million simulated events would be split as follows:

| Class | Chosen sample | Uniform sample |
|---|---|---|
| Tail | 40.4 M | 12.1 M |
| Middle | 37.4 M | 44.7 M |
| Bulk | 50.9 M | 241.8 M |

 The design depends strongly on the real tail share:

| Tail share | Tail simulated | Middle simulated | Left for the bulk |
|---|---|---|---|
| 4.0% | 40.4 M | 37.4 M | 50.9 M |
| 8% | 80.0 M | 37.4 M | 11.3 M |
| 10% | 100.0 M | 37.4 M | none: the design doesn't fit |

### Precision of single bins

An illustrative generator-level projection. It assumes that every event of a bin is in one class. That holds for the tail
bins by construction and not in general: a top of 75 to 100 GeV can be in an event with nine jets. The errors scale as one
over the square root of the events, from the error measured on 259,268 events with signed NLO weights.

| Bin | Class | Measured, 259,268 events | Uniform, 298.5 M | Chosen sample | Generator level, 1,000 M |
|---|---|---|---|---|---|
| Top pT 75 to 100 GeV | bulk | 1.5% | 0.044% | 0.096% | 0.024% |
| Top pT 400 to 500 GeV | tail | 8.2% | 0.241% | 0.131% | 0.131% |
| Top pT 500 to 700 GeV | tail | 16.0% | 0.471% | 0.257% | 0.257% |
| 5 jets | bulk | 1.2% | 0.036% | 0.078% | 0.019% |
| 9 jets | tail | 5.8% | 0.171% | 0.094% | 0.094% |
| ttbar pT above 500 GeV | tail | 7.0% | 0.205% | 0.112% | 0.112% |

For a reconstruction-level mean over all events, from the simulated events alone, an illustrative ratio is 2.0 times the error
of the uniform sample. It holds only if the per-event contributions w (y - mean) have the same second moment in every class,
and with the class sizes above. A mean dominated by the tail does better, one dominated by the bulk does
worse. An estimator that uses the generator record of every event as a predictor can recover part of the loss. We have not
estimated how much.

## Draft text for the dataset card

To be completed with the real counts and definitions after validation:

> This release contains generator-level records for N ttbar events. A sample of n of them, chosen with generator-level
> information by the procedure below, received the full Geant4 simulation and reconstruction chain, with no fast or learned
> calorimeter simulation. Each record holds its signed generator weight, its class, its inclusion probability and whether it
> was simulated. For a total over the generated events, sum the simulated events with their generator weight divided by their
> inclusion probability. For a mean, use the signed normalisation of the complete generator sample. Counts of simulated events
> without these weights describe the selection and differ from ttbar production. Records that were not simulated have no
> detector response.

The card would also state the versions and cards of the generator, the classes and their order, the counts by class and sign,
the seeded selection and how a lost or failed event is handled.

## Risks

- Users who ignore the inclusion weights get distorted distributions. A model trained on the simulated events without weights
  learns the mixture of the classes. Training with signed weights that also differ by a factor of 16 between classes needs
  loss functions and loaders that standard tools don't provide.
- The classes are fixed before simulation. A study of a region left in the bulk has up to 2.2 times larger errors, and nothing
  can be added later without new simulation.
- Large reconstructed tails can come from ordinary generator events: jets lost in cracks, fake jets, badly measured objects.
  Those stay limited by the bulk sample.
- Efficiencies, resolutions, normalised and unfolded distributions need errors and covariances that follow the design.
- If simulation fails more often in some classes, the stored probabilities no longer describe the delivered sample.
- Hard events can run longer and use more memory, which changes the packing of the jobs.
- Most of the budget goes to generation. A staged production, with the generator, the costs and the return checked on a first
  part, would limit the loss if a fault is found later.
- The shares come from a MadGraph 3.5.9 sample. A newer version changes the tails (draft PR 118), so the design would be made
  on the production version.
- Storage: 1.76 MB per simulated event as written today, about 1.0 MB as a lossless compact copy. 128.7 million events take
  about 230 TB as written, against about 525 TB for the uniform sample. Compressed HepMC as the runs write it takes 41.1 kB per
  event, from the 48 runs of the default build of job 62945517 (`results/plan-2026-12-11/hepmc_size.json`). For a billion
  events that is about 41 TB.

## What is not checked

- The joint distribution of the class variables, and the event counts and signs per class.
- The cost of the selection, of the generator records and of hard events in Geant4 and after it.
- The return for any named use.
- Whether a billion is a good number of generated events.
