# Bertini partner search: what a batched evaluation can save

WP6, 2026-12-12. Step 2 for the parallel partner search, after [step 1](bertini_capture.md).
Step 1 gave it a ceiling of 3.73 node-ms per event. That ceiling holds all transport of cascade particles in the nucleus outside the elementary collisions. This page measures the part
that evaluating the collision partners together could remove with the same bits, the saving S. Prediction, rules and design come before any build.

## What the source shows

In Geant4 11.3.2, `G4NucleiModel::generateInteractionPartners` handles one cascade particle in one zone:

- For the proton and then the neutron, if the nucleus still holds one, it generates a target nucleon with a Fermi momentum (`generateNucleon`, one
  random number for the momentum and more for the angles). It then computes the inverse mean free path (`inverseMeanFreePath`, cross-section
  tables and the zone density) and draws a path length (`generateInteractionLength`). That draw happens only if the inverse mean free path is above
  a small cutoff.
- For pions, muons and photons it repeats this for up to three quasi-deuterons and draws one more path for their sum, then one more number to choose
  among them.
- It sorts the partners by path length.

Every candidate's random numbers come after those of the candidate before it, and whether a candidate draws a path length depends on its inverse
mean free path. A batched version with the same bits therefore has to fetch the random numbers in the stock order. It can do so by assuming that
every candidate draws, and falls back to the stock order when one does not. Only the deterministic work in between, mostly the mean free paths, can
overlap.

## Where the time goes, from step 1

In the replay profile of step 1 (job 63059903, without weights), as shares of the cascade:

| Part | Share |
|---|---|
| `generateInteractionPartners` with everything under it | 39.9% |
| `inverseMeanFreePath` under it | 14.8% |
| nucleon generation under it | 13.0% |
| path-length draws under it | 5.0% |
| sorting under it | 0.3% |

The mean free paths take about 1.2 node-ms per event. With two nucleon candidates in most calls, overlapping them removes at most about half.

## Measurements

1. Counts on the corpus of step 1, from a counting build (a patch in `stack/patches/`, measurement builds only): candidates per call, calls where
   a candidate skips its draw, partners kept, and partners tried in `generateParticleFate` before one is accepted.
2. A prototype as a patch to `generateInteractionPartners`: random numbers fetched in the stock order on the assumption above, the mean free paths of
   all candidates computed together, the stock order as fallback.
3. Two builds from the same sources, flags and compiler profile as the official build: A without the patch, whose code sections must equal the
   official build (as in step 1), and B with it. The patched functions run without profile data in B; the page reports how much code that affects.
4. Replay of the corpus with A and B, interleaved, on one core of a compute node: every call must give the captured hashes with B. S comes from the
   difference in cycles, weighted as the main estimate of step 1.
5. Only if S clears rule 1: official pools with A and B, paired, two nodes.

## Prediction

| Quantity | Prediction |
|---|---|
| candidates per call | 2 to 3 on average |
| calls with a candidate that skips its draw | under 1% |
| S in the replay | 0.2 to 0.7 node-ms per event |

We expect the partner search to stop here.

## Rules

1. S gets an interval of two standard errors from the paired replays. The idea stops if the upper end is below 1 node-ms per event, goes to
   official pools if the lower end is at least 1, and is otherwise open.
2. S counts only if every call of the corpus gives the captured hashes with B, in two orders.
3. Regular queue only, no runs on login nodes. At most 3 node-hours.
