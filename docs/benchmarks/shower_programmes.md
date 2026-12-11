# Recurring step sequences in the calorimeters

WP9, started on 2026-12-11. Idea 6 of the moonshot list of Astra 6.3: record short step sequences of calorimeter tracks that recur, and run a new track through a stored sequence when a check with its own random numbers shows that it takes the same branches. The continuous outputs are computed again from the new inputs, so nothing of an earlier track is reused.

## Committed before the measurement

Written on 2026-12-11, before the census of this page ran.

What is measured, for e- and e+ in the lean step loop of the official configuration (`--electron-manager lean`), which is where the calorimeter steps are:

- the share of the event loop in sequences of 4 to 16 steps of e- and e+ in the calorimeters that recur, with a sequence defined by particle, material, the process that ended each step, how the step ended, the number of secondaries and the status of the track;
- how many distinct sequences hold 50% and 90% of that time;
- the share of the time of a stored sequence in events that were not used to store it;
- the parts of a stock step: the step lengths of the processes and of the geometry, which a check of the branches has to compute; the continuous and discrete changes, which have to be computed again; the relocation; and the rest.

The definition of a sequence above leaves out the branches inside a process, for example inside the multiple scattering. So the measured recurrence is an upper bound.

Prediction:

- e- and e+ in the calorimeters take 35% to 45% of the event loop, and recurring sequences hold half of that or less: 15% to 25% of the event loop.
- Covering half of it needs more than 10,000 distinct sequences.
- The step lengths, which the check needs, take 35% to 50% of a stock step, and the changes that have to be computed again another 30% to 40%. What a stored sequence could leave out is at most the relocation and the rest, 15% to 25% of a step.
- The most a stored sequence could save is then below 1.5% of the event loop, about 1.2 node-ms per event.

Rule (from the coordinator, with one addition):

1. Stop if the check costs as much as a stock step, or if recurring sequences hold under 20% of the event loop.
2. Stop also if the most that could be saved, the time of recurring sequences in new events times the share of a step outside the check and the computed changes, is under 1 node-ms per event.
3. Otherwise go, which means a design for review.
