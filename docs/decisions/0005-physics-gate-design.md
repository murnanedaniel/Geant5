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
