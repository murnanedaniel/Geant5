# Jumping through the ECal slabs

WP9, started on 2026-12-11. Idea 9 of the [moonshot list](../ideas.md) of Astra 6.3: extend the [slab walk](integrate_out.md#the-slab-walk) so that a photon or a neutron finds the slab of its next interaction without asking its processes in every slab on the way.

## What the walk does today

In every slab that a photon or neutron crosses, the walk calls the step length of each of its processes. That is 2 processes for a photon and 6 for a neutron. Each call lowers the number of interaction lengths left by the previous path over the mean free path, then computes the mean free path of the new material.
The energy doesn't change during a walk, and an ECal stave has only a few materials. So after the first slab of each material, the mean free path could come from a small cache, and the count could be lowered with the same arithmetic. The processes would only be called in the first slab of each material, when a random number is drawn, and in the last slab.

## Committed before the measurement

Written on 2026-12-11, before any timing or count of this page was made. The counts per event come from the logs of job 63023788: about 5.1 million photon slabs and 1.1 million neutron slabs per event.

Prediction:

- The calls of the processes inside the walks take 2% to 4% of the CPU time of the event loop.
- A cache reproduces more than 99% of the calls bit for bit, and the rest are draws of a random number or the first slab of a material.
- The arithmetic that replaces a call costs less than a fifth of the call. So the most a jump could save is 1.5% to 3%, or 1.3 to 2.5 node-ms per event.

Rule:

1. The bound is the time of the replaceable calls minus the time of the arithmetic that replaces them, in node-ms per event of the official configuration.
2. Go, which means a design for review, if the bound is at least 1 node-ms and the cache reproduces at least 99% of the replaceable calls bit for bit. Otherwise stop.
3. The bound includes no saving in the geometry of the walk, which stays as it is.

## How it is measured

`--slab-walk-profile time` times every call of a process in one walk out of eight, with the time-stamp counter of the core. The cost of reading the counter is measured and subtracted. `--slab-walk-profile exact` predicts every call from a cache per walk and compares the counters, the mean free path and the step length bit for bit. Neither mode changes what the walk does.
