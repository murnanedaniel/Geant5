# 0005: Physics gate design

Date: 2026-12-08. Decided by: Daniel Murnane (PI).

## Context

The gate asks for less than 0.1% change downstream with the statistical power stated. The first generation
check (PR 32) compared independent samples. Its uncertainties were 0.2% to 0.9%, too coarse for the gate.

## Decision

A change that is not bit-identical is tested against a reference of 100k golden events, about 12 node-hours.
Where the change allows it, the test sample uses the same random numbers as the reference, so that the
difference is measured event by event. The power of each comparison is stated with the result.

## Consequences

The reference is produced once and reused. Ledger rows marked "pending" in the physics gate column, starting with
packed generation, are tested against it.

## Addendum, 2026-12-09

The reference is produced with the DD4hep per-event seeding patch (issue 10), with the seed set to the run number,
so that any run can be produced again alone. Only the per-event summaries are stored. The full Geant4 outputs are
not kept, because they can be produced again from the generator files and the seeds.
