# 0002: GPU node-hours count the same as CPU node-hours

Date: 2026-12-08. Decided by: Daniel Murnane (PI).

**Context.** The allocation was stated as 10,000 CPU node-hours. Decision 0001 left open how GPU time would count.

**Decision.** One Perlmutter GPU node-hour (4 A100, 64 cores) counts as one node-hour against the 10,000, the same as
a CPU node-hour. The metric is golden events per node-hour, whatever mix of nodes produces them. A run that uses
both node types counts the node-hours of both.

**Consequences.** GPU transport (WP4) moves from a long research line to a main route. A GPU node also brings 64 CPU
cores, so a hybrid design, with EM showers on the GPUs and the rest on the host cores, is measured as one node.

**What would change our mind.** A change in how NERSC charges GPU time against the allocation.
