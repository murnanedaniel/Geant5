# Strategy

Version 0.1, 2026-12-08. The research plan lists the work. This page says how we expect the factor of 30 to be
found, what we think the odds are, and how each early measurement changes the plan.

## The budget, stage by stage

Target split of the 36 node-ms per golden event. It is a starting allocation; the ledger will move it.

| Stage | Today (node-ms) | Target | Factor needed |
|---|---|---|---|
| Generation | not measured | 3 | unknown |
| Geant4 | 552 as shipped | 20 | 28 |
| Digitisation and tracking | 69 | 5 | 14 |
| Particle flow | 47 | 4 | 12 |
| Tables and output | 49 | 3 | 16 |
| Checks | 41 | 1 | 40 (by sampling) |

## Two numbers per stage: work and utilisation

Node time = CPU work per event / (cores x utilisation). They are improved by different people with different tools,
so the ledger tracks both.

| Geant4 build | CPU-s per event, one thread | Ideal node-ms on 128 cores | Measured node-ms | Utilisation |
|---|---|---|---|---|
| As shipped | 27.6 | 216 | 552 | 39% |
| First optimisation round | 14.3 | 112 | 165 | 68% |
| Target | about 2.6 | 20 | 20 | above 90% |

So for Geant4 the climb has two parts: about 9 times less CPU work per event, and a node that is nearly fully used.
The stages after Geant4 are the reverse case: their CPU work is already near budget (about 17 node-ms in total) and
almost all of the gap is utilisation, files and memory.

## Our honest prior

| Route to 20 node-ms for Geant4 | Probability we assign today |
|---|---|
| Exact transport on CPU alone reaches 28 times | under 10% |
| Exact transport on CPU reaches 5 to 8 times | about 60% |
| Exact transport plus GPU offload of EM showers reaches the target (GPU hours count, decision 0002) | about 35% |
| The target is reached only with a shortcut for part of the calorimeter that passes the gate (decision 0003) | about 50% |

If these are right, the most likely end state is: exact transport made several times cheaper, the rest of the
chain inside its budget, and the remaining factor coming from GPU offload or from a shortcut tier whose difference
from the reference is measured and published. The programme is organised so that each of these is
pursued far enough to be decided by evidence, and so that the exact work is useful whichever way that goes.

## Decision gates

Each gate is a measurement that exists or is in progress. The plan after the gate depends on the answer.

**Gate 1: the cost map (WP0, days).**
- EM showers in the ECAL above 50% of CPU: specialised EM tracking, Woodcock tracking for photons in the thin
  layers, a navigator that knows the calorimeter is a regular stack, and EM offload all move to the front.
- Hadrons and neutrons above 30%: neutron handling and hadronic model cost become a work package of their own; GPU
  offload of EM alone is capped below 3 times.
- Hits, truth bookkeeping and output above 20%: replace the Python-driven `ddsim` wrapper with a compiled runner
  before touching transport.
- Field propagation above 20%: an analytic helix stepper where the field is uniform.

**Gate 2: the free-calorimeter floor (issue 1, days).**
- Floor under 10 node-ms: calorimeter-only approaches can reach the goal. Keep all options open.
- Floor between 10 and 25: chain engineering (WP3) is on the critical path and starts now with equal weight.
- Floor above 25: no transport work can reach the goal alone. WP3 leads until the floor is under 10.

**Gate 3: equivalence of the first optimisation round (WP2, days).**
- If the shift comes from the removed muon system or regrouped layers: restore them, measure what speed is left.
- If it comes from the stepping action killing tracks: that part moves to the shortcut tier with its cost stated.
- Either way the first accepted ledger row for Geant4 is the gate-passing subset.

**Gate 4: generation cost (WP0, days).**
- If generation is above 5 node-ms, it gets its own work package: cheaper
matching, reuse of matrix-element events, or a generator budget negotiated against simulation.

**Gate 5: what counts as compute. Decided (decision 0002).** GPU node-hours count the same as CPU node-hours.
WP4 is a main route. A shortcut counts only if it passes the physics gate (decision 0003).

## Idea map

Every idea gets one line here before anyone works on it: expected factor, whether it is exact, the cheapest test.
Speculative entries are marked. Entries move to the literature map or to an issue when someone picks them up.

| Idea | Stage | Exact? | Expected | Cheapest test |
|---|---|---|---|---|
| Fill the node: process and thread packing, pinning, memory per worker | all | yes | up to 2.5 on Geant4 | packing sweep in the benchmark suite |
| Sub-event parallelism (Geant4 11.3) to cut memory per worker | Geant4 | yes | utilisation | one run with the stock example |
| Compiled runner instead of Python `ddsim`; hits passed in memory to reconstruction | Geant4, chain | yes | 1.2 to 2 | perf share of wrapper and I/O in the cost map |
| Drop truth bookkeeping nobody reads | Geant4 | yes for kept outputs | 1.1 to 1.3 | cost map of the particle handler |
| Profile-guided and link-time build, static linking, allocator | Geant4 | yes | 1.2 to 1.5 (seen) | already built; needs the gate |
| G4HepEm tracking manager | Geant4 EM | statistically | 1.2 to 1.4 on EM | switch it on, run the gate |
| Woodcock tracking for photons in Si-W layers | Geant4 EM | statistically | 1.2 to 2 on photons | steps per photon in the cost map |
| Navigator specialised for a regular layer stack | Geant4 | yes | 1.3 to 2 on calorimeter steps | navigation share in perf; geantino benchmark |
| Analytic helix in the uniform field region | Geant4 | within tolerance | 1.1 to 1.3 | field share in perf |
| VecGeom solids and navigation | Geant4 | yes | 1.1 to 1.3 | rebuild and run |
| Batched, data-oriented EM transport on CPU (speculative) | Geant4 EM | statistically | 2 to 4 claimed, GeantV saw less | kernel benchmark on recorded steps |
| EM offload to GPU (AdePT, Celeritas) | Geant4 EM | statistically | large on EM share | run their ODD-like examples; needs Gate 5 |
| Hadronic transport on GPU (speculative, multi-year) | Geant4 | statistically | unknown | literature first |
| Shower library with rotation and translation symmetry of the calorimeter | shortcut tier | no | 3 to 10 on showers | library hit rate on recorded showers |
| Learned calorimeter surrogate | shortcut tier | no | 10 or more on showers | CPU inference time at full granularity (Opus) |
| Absorber range culling and roulette | shortcut tier | no | 2 to 4 on steps | 50-line stepping action (Carbon) |
| One process for the whole chain, no intermediate files | chain | yes | 5 to 8 after Geant4 | prototype on 1,000 events |
| Sampled instead of exhaustive checks | checks | n/a | 40 | statistics of the acceptance tests |
| Compact output written directly; positions from cell IDs; clusters as ranges | disk | yes | 2 to 3 | encoder on the pilot tables |
| Cheaper generation: gridpacks, reuse of hard events (speculative) | generation | depends | unknown | measure first |

## What we will not do

- Call a shortcut "full simulation". Shortcut results live in their own ledger rows with the measured difference.
- Optimise a stage that the cost map has not shown to matter.
- Keep a speedup that fails the gate because it is large.
