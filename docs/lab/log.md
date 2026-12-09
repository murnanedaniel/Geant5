# Lab log

## 2026-12-08

- Repository, handbook, ledger and research plan set up. Group interviewed and roles assigned (pull request 2).
- Running: WP0 benchmark suite and baseline. Open: issue 1 (free-calorimeter floor).
- From earlier work, still to be reproduced here: the optimised build uses a geometry without the muon system
  and with regrouped calorimeter layers. Both are suspects for the 1.4% energy shift.
- Lesson: reviewer calls launched with an inner `&` finish unnoticed. Launch rule added to the playbook.
- PI decisions: GPU node-hours count like CPU node-hours (0002); a shortcut counts only if it passes the gate (0003).
- WP0 progress: stack pull request 4 open; issues 5 to 8 opened (double write with one thread, no event skipping,
  hosting of the golden input, a hang when a plugin first loads in worker threads).

### Evening, after the outage

Perlmutter compute partitions were down for most of the afternoon and two login nodes were lost. Controllers on
login nodes died with them. Rule kept: after a restart, read `squeue` and `sacct` before trusting any waiter,
because a waiter can watch a job id that no longer exists.

| Item | Job | Result |
|---|---|---|
| Tracking identity, 16 runs x 16 threads against the reference layout, runs 0 to 3 | 62894238 | All column hashes and all ROOT and CSV files identical; 20 parquet files differ only in the file checksum |
| Exact speedups of pull requests 27 to 29 after review fixes | 62906408 | Bit-identical to the control build, single-thread layout and 16 x 8 threads |
| Suspend test of the truth handler | 62906408 | Did not run: a bug in `bench/bench.py`. Rerun in progress |
| Compton final-state sampling, share of the event loop | 62882401 | 0.31% |
| Fermi break-up, share of the event loop | 62882401 | under 0.01% |
| Bertini cascade, share of the event loop | 62882401 | 7.2% |

The two functions translated to GPU by Jha et al. (literature, entry 2) are Compton and Fermi.

PI decisions recorded as 0004 to 0006: research runs are free up to about 500 node-hours; the physics gate uses a
reference of 100k events with common random numbers; no pull requests go to official repositories. The imported
Geant4 ledger rows are withdrawn (issue 12).

Research node-hours since the restart: about 3. The running total is kept here.
