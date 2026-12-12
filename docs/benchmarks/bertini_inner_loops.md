# Bertini inner loops on compact data: what a rewrite can save

WP6, 2026-12-12. Step 2 for the inner loops, after [step 1](bertini_capture.md).
Step 1 gave them a ceiling of 6.22 node-ms per event.
The ceiling is the union of the partner search, the particle records, type lookups, balance checks, containers, sorting and allocation. This page
measures the part that a rewrite with the same arithmetic could remove, the saving S. Prediction, rules and design come before any build.

## Where the time goes, from step 1

Samples of the replay profile with inline frames (job 63059903), 14,990 in the cascade. A sample can fall in several parts.

| Part | Samples | Matched on |
|---|---|---|
| partner search | 7,293 | any frame |
| particle records | 6,052 | leaf function |
| type lookups | 1,784 | leaf function |
| balance checks | 1,176 | any frame |
| containers | 665 | leaf function |
| sorting | 269 | any frame |
| allocation | 4 | leaf function |

The partner search has its own page. Without it, the largest part is the particle records: `G4InuclElementaryParticle`, `G4CascadParticle` and the
`G4DynamicParticle` inside each Bertini particle, with their four-vector arithmetic and the lookups of particle definitions.

## Candidate changes, all with the same arithmetic

| Change | Part it addresses |
|---|---|
| Bertini particles that hold a type code and a four-vector, with the `G4DynamicParticle` made only on output | records, type lookups |
| Type code to definition through a fixed table in place of the per-call lookups | type lookups |
| Balance check that sums the same values in the same order without building temporary particle lists | balance checks |
| Reserved capacity for the per-cascade vectors | containers |

The first change is the largest and the riskiest for the bits: every place that reads a mass, charge or momentum through the `G4DynamicParticle` has
to read the same double. The test compares the hashes of every call of the corpus.

## Measurements

1. Before any prototype, the line-level profile of the record functions in the replay (the inline frames of step 1, by source line), to show which
   operations in a record cost the time: definition lookups, copies, or the arithmetic itself.
2. Prototypes as patches, one per change, measurement builds only.
3. Builds A and B as for the partner search: A without patches, with code sections equal to the official build, B with one change or all of them.
4. Replay of the corpus with A and B, interleaved, on one core of a compute node; every call must give the captured hashes with B. S comes from the
   difference in cycles, weighted as the main estimate of step 1.
5. Only if S clears rule 1: official pools with A and B, paired, two nodes.

## Prediction

| Quantity | Prediction |
|---|---|
| S of the particle records and type lookups together | 0.7 to 2 node-ms per event |
| S of the balance checks | 0.1 to 0.4 |
| S of the containers | under 0.2 |
| S of all changes together, without the partner search | 1 to 2.5 |

## Rules

1. S gets an interval of two standard errors from the paired replays. The idea stops if the upper end is below 1 node-ms per event, goes to
   official pools if the lower end is at least 1, and is otherwise open.
2. S counts only if every call of the corpus gives the captured hashes with B, in two orders.
3. Regular queue only, no runs on login nodes. At most 4 node-hours.
