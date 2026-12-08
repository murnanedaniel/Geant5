# Lab handbook

## Acceptance (the physics gate)

A change to the simulation or reconstruction is accepted only if one of these holds against the reference build:

1. **Bit identity.** Same seeds, same threads: every hit, deposit and particle is identical, event by event.
2. **Statistical equivalence.** Where bit identity is impossible by construction (for example a different random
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
