# 0003: A shortcut counts only if its physics effect is negligible

Date: 2026-12-08. Decided by: Daniel Murnane (PI).

**Context.** Several proposed speedups are not exact transport: shower libraries, learned surrogates, range culling
and Russian roulette in absorbers. We needed to know whether such a tier can produce part of the billion.

**Decision.** A shortcut is allowed in the billion only if its physics effect is negligible. Negligible means it passes
the same physics gate as any other change (handbook, "Acceptance"): every agreed downstream quantity moves by less
than 0.1%, on a sample large enough to resolve 0.1%, with the statistical power stated. A shortcut that does not
pass stays a research result and never produces events for the billion.

**Consequences.** WP5 continues, scored on the gate. The list of gate quantities has to be fixed before any shortcut
is tested, so that the gate cannot be tuned to the shortcut. Fixing that list is now the first task of WP5.

**What would change our mind.** A downstream user showing that a quantity outside the gate list moves.
