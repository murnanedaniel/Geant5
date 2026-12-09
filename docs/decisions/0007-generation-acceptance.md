# 0007: Acceptance rule for generation changes

Date: 2026-12-09. Decided by: Daniel Murnane (PI).

## Context

A change to event generation (a rebuilt process, a split of the integration channels) gives new events. No event
of the new sample corresponds to an event of the old one, so the paired test of decision 0005 cannot be made.
Unpaired, the 0.1% gate needs about 5 million events per side for the best quantity.

## Decision

A generation change is accepted when no gate quantity differs from the reference by more than two standard
errors, with the sample sizes and the standard errors stated next to the result. This applies to generation only.
Changes to Geant4 and to the stages after it keep the 0.1% gate.

## Consequences

The packed generation rows can leave "pending" on the unpaired result of the gate reference. We keep looking for a
way to pair generation samples, and for differences at higher statistics, as research that does not block
production (tracked in an issue).
