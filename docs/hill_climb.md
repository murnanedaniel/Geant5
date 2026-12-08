# The hill climb

**Goal: 1B golden events in 10,000 CPU node-hours and 1 PB.** Everything else in this repository serves it.

## Budget per event

- 10,000 node-hours / 1e9 events = 36 node-ms per event = 100,000 events per node-hour.
- A Perlmutter CPU node has 128 cores (AMD EPYC 7763, 256 threads, 512 GB), so 36 node-ms is about 4.6 core-seconds.
- 1 PB / 1e9 events = 1 MB per event.

## Where we start

Imported from earlier ColliderML studies. Each row will be reproduced by the harness in this repository before it
counts; until then it is marked `imported` in the ledger.

| Stage | node-ms per event | Note |
|---|---|---|
| Event generation (MadGraph NLO + Pythia) | not measured | first thing to measure |
| Geant4, out of the box | 552 | 6,517 events per node-hour |
| Geant4, first optimisation round | 165 | 21,846 events per node-hour; not yet shown equivalent to stock |
| Digitisation and tracking | 69 | I/O bound: about 8 node-ms of CPU |
| Pandora particle flow | 47 | memory bound: about 7 node-ms of CPU |
| Table writing and packaging | 49 | |
| **Whole chain, best case today** | **about 330** | **9 times over budget, before generation** |

Disk: 1.76 MB per event as written today, about 1.0 MB as a lossless compact copy.

## How a number gets into the ledger

1. It is produced by `bench/` on a whole node, on the golden unit, from a tagged commit.
2. The physics gate passes (handbook, section "Acceptance").
3. The pull request that adds the row links the job logs and the validation report.

The ledger never loses rows. A result that is later withdrawn gets a `withdrawn` row with the reason.
