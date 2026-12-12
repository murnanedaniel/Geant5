# Bertini partner search: what a batched evaluation can save

WP6, 2026-12-12. Step 2 for the parallel partner search, after [step 1](bertini_capture.md). Step 1 gave it a ceiling of 3.73 node-ms per event. That
ceiling holds the transport of cascade particles in the nucleus within `generateParticleFate`, outside the elementary collisions. It leaves out some
transport work elsewhere, such as `particleCanInteract` and `worthToPropagate` in `G4IntraNucleiCascader`. This page measures the part that evaluating
the collision partners together could remove with the same bits, the saving S. The prediction, the rules and the design come before any build. The
design went to the external review (`Geant5_work/reviews/bertini/astra_stest_1.md`), and this version takes in its findings.

## What the source shows

In Geant4 11.3.2, `G4NucleiModel::generateInteractionPartners` handles one cascade particle in one zone:

- It returns early for particles that cannot interact. Otherwise, for the proton and then the neutron, if the nucleus still holds one (and not the
  neutron for a negative muon), it generates a target nucleon with a Fermi momentum (`generateNucleon`: one draw for the momentum, then draws for
  the angles), computes the inverse mean free path (`inverseMeanFreePath`), and calls `generateInteractionLength`.
- `generateInteractionLength` has three branches. Below a small inverse mean free path it draws nothing. For a primary photon or muon
  (`forceFirst`) it draws the distance at once. Otherwise it draws a number against the interaction probability pw = 1 - exp(-path / mfp), and only
  if that number lies below pw draws the distance.
- For pions, muons and photons it then builds the eligible quasi-deuterons, pp, pn and nn in that order and subject to charge and availability. Each
  needs two nucleon momenta. If their summed inverse mean free path exceeds the cutoff, it draws one path for the sum through the same three
  branches, and only if that path lies inside the zone, one more number to choose among them.
- It sorts the partners by path length and appends a placeholder with the zone path, which is not a partner.

`generateParticleFate` then tries the partners in order. A collision that gives no outgoing particles ends the loop. Pauli blocking and the trailing
check reject a partner and go on to the next.

The random numbers of a candidate follow those of the candidate before it, and how many that candidate used depends on its own acceptance draw against
pw, which needs its mean free path. A batched version with the same bits therefore has to guess, for each candidate, whether it draws a distance,
fetch the next candidate's numbers on that guess, and redo the candidate when the guess fails. It also has to restore the exact state of the random
engine when it fetched too many numbers. Two pieces of state in the model are shared between candidates and would have to be kept apart: the
`dummy_convertor` that `inverseMeanFreePath` overwrites for each candidate, and the cache of the last argument and position in
`G4CascadeInterpolator`. The order of floating-point sums and of the partner list has to stay as it is.

## Where the time goes, from step 1

In the replay profile of step 1 (job 63059903, without weights), as shares of the cascade:

| Part, matched on the frame named | Share |
|---|---|
| `generateInteractionPartners` with everything under it | 39.9% |
| `inverseMeanFreePath` under it | 14.8% |
| `generateNucleon` under it, the exact frame | 12.9% |
| `generateInteractionLength` under it | 5.0% |
| sorting under it | 0.3% |

The mean free paths take about 1.2 node-ms per event. With two nucleon candidates in most calls, overlapping them could remove about half of that if
every guess held. That is a planning estimate and not a bound.

## Measurements

1. Counts first, from a counting build (a patch kept outside `stack/patches/geant4/`, which the production build applies in full): per call the
   candidates by kind, the branch each candidate takes in `generateInteractionLength`, the quasi-deuteron path test and selection, the partners kept
   without the placeholder, and in `generateParticleFate` the partners tried, the collisions without outgoing particles, and the Pauli and trailing
   rejections. From the branches follows the rate at which the guess "no distance draw" fails.
2. A prototype only if the counts allow it (rule 1): random numbers fetched on the guess, with the engine state restored on a failed guess, the mean
   free paths of the guessed candidates computed together with their own convertors and interpolator state, and the stock order of sums and partners.
3. Three builds from the official sources, flags and compiler profile. A0 has no patch, and its code sections must equal those of the official build,
   as in step 1. A1 has no patch either, but the compiler profile of the translation units that the patch touches is withheld. B has the patch, with
   the profile of the same units withheld. S compares A1 with B; A0 against A1 gives the effect of the withheld profile. The build logs must show the
   missing-profile and coverage-mismatch messages only for those units, and every run checks which libraries it loaded.
4. Identity, before any timing counts: A0, A1 and B replay all 12,404 calls of the corpus in two orders and every repetition with both captured hashes,
   after the replay program is rebuilt (rule 2). B then runs the full-event tests of step 1 against A0, with one thread and with the seeded DD4hep at
   16 x 16.
5. Timing on the 10,000 calls of lowest priority, on one core of a compute node: one warm-up pass, then 20 pairs of runs of A1 and B in fresh processes,
   in alternating order, each pair on the same shuffled order. The time of a run is the thread CPU time summed over the calls to `ApplyYourself`. With
   C the mean time of a run, S = W x (1 - C_B / C_A1) node-ms per event, with W = 7.96 from step 1. Its standard error comes from the paired
   differences. A bootstrap over the calls gives the error from the choice of the corpus, and the page reports both. The leaf weighting of step 1 is
   reported beside it as a check. That the saving in a single-core replay carries over to the pool, where two threads share each core, stays an
   assumption until step 6.
6. Official pools only if S clears rule 3: two nodes, with A1 and B on each in opposite order. The pools have the size and the options of the
   official command. The endpoint is the node time per event of B minus A1 on each node.

## Prediction

| Quantity | Prediction |
|---|---|
| nucleon candidates per call | 1.5 to 2 on average |
| candidates that draw a distance (the guess fails) | 10% to 40% |
| S in the replay | 0.1 to 0.5 node-ms per event |

We expect the partner search to stop, most likely at step 1 of the measurements.

## Rules

1. After the counts: if fewer than half of the candidates that follow another candidate keep the guess, the idea stops without a prototype.
2. A timing counts only if A0, A1 and B pass every identity test of measurement 4, and the replay program checks the corpus digest, the record count,
   every read, every repetition, and the four-momentum bit for bit.
3. S gets an interval of two standard errors from the paired runs. The idea stops if the upper end is below 1 node-ms per event, goes to official
   pools if the lower end is at least 1, and is otherwise open.
4. In the official pools the idea goes on only if B is faster on both nodes and the mean difference is at least 1 node-ms per event. If the nodes
   disagree, the page reports no decision.
5. Regular queue only, no runs on login nodes. At most 3 node-hours, of which 1.6 are kept for the official pools.

The step 1 files these tests use (corpus, records, manifests, replay program, profiles) are kept with checksums in
`Geant5_work/wp6/cache/bertini_step1/SHA256SUMS`.
