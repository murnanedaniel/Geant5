# Lab handbook

## Acceptance (the physics gate)

A change to the simulation or reconstruction is accepted only if one of these holds against the reference build:

1. Bit identity. Same seeds, same threads: every hit, deposit and particle is identical, event by event.
2. Statistical equivalence. Where bit identity is impossible by construction (for example a different random
   stream), the agreed downstream quantities move by less than 0.1%, on a sample large enough to resolve 0.1%.
   The validation report states the statistical power. "No visible difference on 16 events" is not a pass.

Approximate methods (fast simulation, biasing, learned surrogates) are a separate track. They never replace the
reference; they are scored against it with the same quantities, and the size of the difference is the result.

## How we work

- One issue per question. One branch and one pull request per answer.
- A pull request states: the question, the method, the command, the result, what was not checked.
- Every pull request gets a review from a group member who did not write it. Reviews look for wrong claims first.
- Benchmarks run on whole nodes and report events per node-hour, peak memory and the gate result together.
- Small, reversible steps. If a result is surprising, the first hypothesis is a mistake in the measurement.
- Documentation is part of the change. A result that is not in `docs/` or the ledger does not exist.

## Decision records

Choices that shape the programme (a pivot, a dropped direction, a new gate) go in `docs/decisions/` as short
numbered records: context, decision, what would change our mind.

## Compute

Perlmutter, account m4958. Interactive and debug queues for measurements. Every job script lives in the repository
and writes its Slurm job id into the result it produces.

## Review tiers and turnaround

Measured on the interview (same five questions): Astra answered in about 1 minute, Neon in about 2, Carbon in about
11. So reviews run in two tiers.

1. Triage, minutes: Neon reads every pull request first; Astra checks every throughput number; Opus checks the
   statistics of every gate report.
2. Depth, tens of minutes: Carbon reviews design questions and gate reports that passed triage. Carbon is asked one
   focused question per request, with the diff and nothing else, in a conversation that already holds the repository
   context. Requests to Carbon run in the background with a one-hour limit and their answers are posted as comments.
   Nothing waits for Carbon except the final sign-off on a ledger row.

Carbon's effort setting, timed on one short physics question (2026-12-08): low 8 s, medium 75 s, high 656 s. All
three named the same two observables and the same directions. Default for Carbon is medium. High is kept for the
sign-off on a ledger row and for design reviews.

## The ledger

`ledger/hill_climb.csv` has one row per accepted measurement. The conventions are in
[the hill climb page](../hill_climb.md#the-ledger-convention). In short: the headline column is outer throughput on
a long run (at least 1,024 events per worker, start-up and exit included), the in-loop rate has its own column,
short runs never fill the headline, and memory is in GiB. A row states its timing boundary in the `config` field
when it is not obvious, for example whether input staging is inside.

## Citations and figures from group members

Every reference and every quoted number that a group member writes from memory is checked against the source before
it enters `docs/`. The check records the link and the workload and hardware behind each figure. Observed on
2026-12-08: a literature draft had 5 citations that did not exist as cited and 6 figures that appeared in no source.

## Ledger rules (set while reviewing pull request 30)

1. A ledger row needs a verified identity check against its reference. Unverified layouts stay in the benchmark page,
   labelled unverified, until the check is done.
2. Runs with fewer than 1,024 events per worker get no headline figure; only the in-loop column is filled.
3. Every row of one study uses one timing convention, the one its report script computes, and the page says which.
