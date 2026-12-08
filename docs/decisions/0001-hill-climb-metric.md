# 0001: The hill-climb metric

Date: 2026-12-08

**Context.** We need one number that cannot be gamed by moving cost between stages or by quietly changing physics.

**Decision.** The metric is golden events per CPU node-hour for the whole chain (generation, Geant4, digitisation,
tracking, particle flow, table writing), measured on a full Perlmutter CPU node, with the physics gate passed.
The target is 100,000. Disk is tracked beside it with a target of 1 MB per event.

**What would change our mind.** If GPU nodes become part of the allocation, the metric becomes cost-weighted
node-hours with the exchange rate stated in a new record. The target of 1B events in the allocation stays.
