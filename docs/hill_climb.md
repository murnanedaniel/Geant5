# The hill climb

**Goal: 1B golden events in 10,000 CPU node-hours and 1 PB.** Everything else in this repository serves it.

## Budget per event

- 10,000 node-hours / 1e9 events = 36 node-ms per event = 100,000 events per node-hour.
- A Perlmutter CPU node has 128 cores, so 36 node-ms is about 4.6 core-seconds.
- 1 PB / 1e9 events = 1 MB per event.

## Where we start

Generation and Geant4 as shipped are measured by the benchmark suite of this repository
([baseline](benchmarks/baseline.md), [generation](benchmarks/generation.md)), by the ledger convention below. The
other rows are imported from earlier ColliderML studies, with the timing conventions of those studies, and stay
`imported` until the suite reproduces them.

| Stage | node-ms per event | Status | Note |
|---|---|---|---|
| Event generation (MadGraph NLO + Pythia) | 411 | measured | 8,759 events per node-hour, tarball staging included; the node is 3% busy |
| Geant4, as shipped | 258 | measured | 13,963 events per node-hour, 16 x 8 threads, long run, start-up and exit included |
| Geant4, as shipped (earlier figure) | 552 | imported | 6,517 events per node-hour in a run of 32 events per process, see issue #12 |
| Geant4, first optimisation round | 165 | imported | 21,846 events per node-hour; a short run as well, and not yet shown equivalent to stock |
| Digitisation and tracking | 69 | imported | I/O bound: about 8 node-ms of CPU |
| Pandora particle flow | 47 | imported | memory bound: about 7 node-ms of CPU |
| Table writing and packaging | 49 | imported | |

The two measured rows sum to 669 node-ms per event. With the three imported downstream rows the chain as shipped
is about 834 node-ms per event, 23 times the budget. That sum mixes conventions: the imported rows were not
measured as outer throughput on long runs, and it leaves out the HepMC splitting after generation. The earlier
last line of this table ("about 330, 9 times over budget, before generation") rested on the imported optimisation
row, which failed the physics gate and was measured on a short run. What replaces it is a decision for the
ledger's owner (issue #12).

Disk: 1.76 MB per event as written today, about 1.0 MB as a lossless compact copy.

## The ledger convention

Decided by the lab lead on 2026-12-08, after the review of the first measured rows.

- `events_per_node_hour` is the headline. It is outer throughput on a long run: all events divided by the time
  from the first process start to the last process exit, with start-up, exit and the wait for the last worker
  included, and at least 1,024 events per worker, because production pays for all of it.
- `events_per_node_hour_in_loop` is the rate over the event loops alone. It is the figure to compare builds with,
  and it is never the headline.
- Short-run figures do not go in the headline column. A short run can have a row with the in-loop column only.
- `node_ms_per_event` is 3,600,000 divided by the headline.
- `peak_rss_gib_per_node` is the largest sum of resident memory over the workers of a node, in GiB (2^30 bytes).
  It is filled for measured rows only. Imported memory figures stay in `peak_rss_per_node_as_imported`, as the
  source study wrote them ("GB", without a statement whether binary or decimal). No conversion is applied.
- Rows imported from earlier studies keep their original figures and conventions and say `imported`.
- A `bound` row is a measurement of a deliberately changed configuration that limits what a class of changes can
  reach, for example the chain with the calorimeters killed. It follows the same timing convention as a measured
  row, is outside the physics gate by construction, and is never a result to climb on.

## How a number gets into the ledger

1. It is produced by `bench/` on a whole node, on the golden unit, from a tagged commit.
2. The physics gate passes (handbook, section "Acceptance").
3. The pull request that adds the row links the job logs and the validation report.

The ledger never loses rows. A result that is later withdrawn gets a `withdrawn` row with the reason.
