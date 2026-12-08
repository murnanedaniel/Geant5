# Research plan

Version 0.1, 2026-12-08. This plan is a hypothesis. It names milestones and what we expect to learn at each one,
and it says where we would pivot. It is revised by pull request, with a decision record for every change of direction.

## Aim

Full detector simulation and reconstruction of 1B golden events in 10,000 CPU node-hours and 1 PB, with the physics
of Geant4 `FTFP_BERT` kept inside the acceptance gate. Stated as a rate: 100,000 events per node-hour, from about
3,000 today for the whole chain.

## Where a factor of 30 could come from

No single idea is expected to give it. The working hypothesis is a product of independent factors, each measured:

| Lever | Hypothesis | Expected factor on its stage | Confidence |
|---|---|---|---|
| A. Engineering around Geant4 | I/O, memory, packing, build, DD4hep wrapper overhead | 3 (already seen, needs equivalence) | high |
| B. Chain engineering | one process, all stages in memory, every core busy | 5 to 8 on the stages after Geant4 | high |
| C. Geant4 internals | navigation, field stepping, cross-section lookup, specialised EM tracking | 1.5 to 2 | medium |
| D. Data-oriented transport | batch particles by volume and process; vectorise | 2 to 4 on EM showers | low to medium |
| E. GPU offload | EM showers on GPU (AdePT, Celeritas style) while hadrons stay on CPU | large on the EM share, limited by the rest | medium, depends on allocation |
| F. Exact-in-distribution shortcuts | shower libraries and surrogates validated against the gate | large, but a separate track from exact transport | medium |
| G. Event generation | measure first; NLO matching may dominate at this budget | unknown | unknown |
| H. Storage | compact encodings, no duplicated links, geometry-derived columns | 2 to 3 on disk | high |

Amdahl's law is the main risk: after each win the next bottleneck moves. The benchmark suite exists to tell us
where it moved.

## Work packages

**WP0. Laboratory (month 0 to 1).** Repository, pinned stack (Geant4 in DD4hep through a reproducible build),
benchmark suite, physics gate, ledger, documentation site. Deliverable D0.1: out-of-the-box baseline of the golden
unit, reproduced three times, with a cost map by subdetector, particle type and physics process.

**WP1. Cost model of Geant4 (month 0 to 6).** How each piece scales: steps per event against particle multiplicity
and energy; time per step by volume, particle and process; navigation against geometry depth; memory against
secondaries and hit collections; thread scaling and where it stops. Deliverable D1.1: a public cost model that
predicts golden-unit time within 10% from counts alone. D1.2: the same for pileup 200 and for a second detector.

**WP2. Exact speedups (month 0 to 12).** Everything that keeps bit identity or statistical equivalence.
First task: explain why the first optimisation round fails the gate and repair it. Then build flags, memory layout,
geometry navigation, field propagation, specialised tracking managers, wrapper overhead in DD4hep.
Deliverable D2.1: a gate-passing build at 3 times stock. D2.2: patches offered upstream to DD4hep and Geant4.

**WP3. Chain and storage (month 0 to 9).** Generation cost, single-process chain with no intermediate files,
reconstruction packing, compact output under 1 MB per event. Deliverable D3.1: stages after Geant4 under 20 node-ms.
D3.2: output format at or below 0.8 MB per event with a lossless decoder.

**WP4. Parallel and GPU transport (month 3 to 30).** Literature and code review of AdePT, Celeritas, G4HepEm,
VecGeom surface models, Opticks, sub-event parallelism in Geant4 11. Decide by evidence between adopting, extending
or building. Deliverable D4.1 (month 6): a reviewed map of what is solved, what is hard and why. D4.2 (month 12):
EM transport of the golden unit offloaded with the gate passed. D4.3 (month 24): hadronic and neutron transport
plan, with a prototype if we can show from the cost model that it pays.

**WP5. Validated shortcuts (month 6 to 36).** Shower libraries and learned surrogates as an explicit second tier,
always scored against the reference with the gate's quantities. Deliverable D5.1: the accuracy against cost frontier
for the calorimeter on the golden unit.

**WP6. Generality and hand-back (month 12 to 36).** Second and third detectors (an ATLAS-like and a CMS-like
description in DD4hep), pileup, upstream contributions, a release others can run. Deliverable D6.1: the same
benchmark on three detectors. D6.2: 1B golden events produced and published.

## Milestones

| When | Milestone | Pivot question |
|---|---|---|
| Month 1 | M1: baseline and cost map published | Is Geant4 really the dominant term once generation is measured? |
| Month 3 | M2: gate-passing exact build, 3 times stock | If the gate cannot be met, which change breaks it, and do we keep that change? |
| Month 6 | M3: chain after Geant4 under 20 node-ms; cost model within 10% | If I/O still dominates, redesign the chain before touching transport. |
| Month 12 | M4: 10 times stock on Geant4 with the gate passed | If stuck below 5 times, move effort from exact transport to WP5. |
| Month 24 | M5: 100,000 events per node-hour on the golden unit | If only reachable with GPUs, re-state the budget in a decision record. |
| Month 36 | M6: 1B events delivered, three detectors, patches upstream | |

## Staffing

See [staff.md](../lab/staff.md). Roles are assigned after interviews and revised when the work shows who is good at
what. Every work package has one lead and one reviewer who is not the lead.

## Reporting

A short public report at every milestone: what was promised, what was measured, what changed in the plan and why.
The ledger is the quantitative record; the reports explain it.
