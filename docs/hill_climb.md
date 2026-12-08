# The hill climb

**Goal: 1B golden events in 10,000 CPU node-hours and 1 PB.** Everything else in this repository serves it.

## Budget per event

- 10,000 node-hours / 1e9 events = 36 node-ms per event = 100,000 events per node-hour.
- A Perlmutter CPU node has 128 cores, so 36 node-ms is about 4.6 core-seconds.
- 1 PB / 1e9 events = 1 MB per event.

## Where we start

Generation and Geant4 as shipped are measured by the benchmark suite of this repository
([baseline](benchmarks/baseline.md), [generation](benchmarks/generation.md)). The other rows are imported from
earlier ColliderML studies and are marked `imported` in the ledger until the suite reproduces them.

| Stage | node-ms per event | Status | Note |
|---|---|---|---|
| Event generation (MadGraph NLO + Pythia) | 407 | measured | 8,848 events per node-hour; the node is 3% busy, 3.2 CPU-s per event |
| Geant4, as shipped | 250 | measured | 14,379 events per node-hour, 16 x 8 threads, long run |
| Geant4, as shipped (earlier figure) | 552 | imported | 6,517 events per node-hour; a 32-event-per-process run, see issue #12 |
| Geant4, first optimisation round | 165 | imported | 21,846 events per node-hour; a short run as well, and not yet shown equivalent to stock |
| Digitisation and tracking | 69 | imported | I/O bound: about 8 node-ms of CPU |
| Pandora particle flow | 47 | imported | memory bound: about 7 node-ms of CPU |
| Table writing and packaging | 49 | imported | |

With the measured rows, the chain as shipped sums to about 820 node-ms per event, 23 times the budget. The earlier line of this table ("about 330, 9 times over budget, before generation") rested on the
imported optimisation row, which failed the physics gate and was measured on a short run. What replaces it is a
decision for the ledger's owner (issue #12).

Disk: 1.76 MB per event as written today, about 1.0 MB as a lossless compact copy.

## How a number gets into the ledger

1. It is produced by `bench/` on a whole node, on the golden unit, from a tagged commit.
2. The physics gate passes (handbook, section "Acceptance").
3. The pull request that adds the row links the job logs and the validation report.

The ledger never loses rows. A result that is later withdrawn gets a `withdrawn` row with the reason.
