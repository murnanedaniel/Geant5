# Recurring step sequences in the calorimeters

WP9, measured on 2026-12-11 (job 63037505). Closed. Recurring sequences of e- and e+ steps hold a quarter of the event loop, but what a stored sequence could leave out of a step does not depend on the sequence recurring. That part, about 1 node-ms per event, belongs to a specialised step loop (idea 3 of the same list) and goes to that work. Result files are in `results/programmes-2026-12-11/`.

The census code of this page now runs in the census mode of the electron manager, together with the step census of [step parts](step_parts.md): `--electron-manager census --electron-programmes DIR`. Job 63037505 ran the same counts under `--electron-manager lean`.

Started on 2026-12-11. Idea 6 of the moonshot list of Astra 6.3: record short step sequences of calorimeter tracks that recur, and run a new track through a stored sequence when a check with its own random numbers shows that it takes the same branches. The continuous outputs are computed again from the new inputs, so nothing of an earlier track is reused.

## Committed before the measurement

Written on 2026-12-11, before the census of this page ran.

What is measured, for e- and e+ in the lean step loop of the official configuration (`--electron-manager lean`), which is where the calorimeter steps are:

- the share of the event loop in sequences of 4 to 16 steps of e- and e+ in the calorimeters that recur, with a sequence defined by particle, material, the process that ended each step, how the step ended, the number of secondaries and the status of the track;
- how many distinct sequences hold 50% and 90% of that time;
- the share of the time of a stored sequence in events that were not used to store it;
- the parts of a stock step: the step lengths of the processes and of the geometry, which a check of the branches has to compute; the continuous and discrete changes, which have to be computed again; the relocation; and the rest.

The definition of a sequence above leaves out the branches inside a process, for example inside the multiple scattering. So the measured recurrence is an upper bound.

Prediction:

- e- and e+ in the calorimeters take 35% to 45% of the event loop. Recurring sequences hold half of that or less, which is 15% to 25% of the event loop.
- Covering half of it needs more than 10,000 distinct sequences.
- The step lengths, which the check needs, take 35% to 50% of a stock step. The changes that have to be computed again take another 30% to 40%. What a stored sequence could leave out is at most the relocation and the rest, 15% to 25% of a step.
- The most a stored sequence could save is then below 1.5% of the event loop, about 1.2 node-ms per event.

Rule (from the coordinator, with one addition):

1. Stop if the check costs as much as a stock step, or if recurring sequences hold under 20% of the event loop.
2. Stop also if the most that could be saved, the time of recurring sequences in new events times the share of a step outside the check and the computed changes, is under 1 node-ms per event.
3. Otherwise go, which means a design for review.

The census ran on 64 ttbar events of run 1187 with the official build and options. The 32 events with an even id store sequences, and the 32 others test them. The census pool is bit-identical to the official one.

## Result

| | Share of the event loop |
|---|---|
| e- and e+ steps in the lean loop | 45.2% |
| calorimeter sequences of 4 to 16 steps | 34.5% |
| sequences seen twice or more in the 32 store events | 24.6% |
| test events, in sequences already stored | 24.7% |
| test events, in sequences stored 10 times or more | 17.6% |

282,150 distinct sequences recur. 5,318 of them hold half of their time. Holding 90% takes 132,458.

Parts of a lean step, from one step in sixteen:

| Part | Share of a step | What a stored sequence does with it |
|---|---|---|
| discrete step lengths | 8.7% | the check computes it |
| continuous step lengths and the geometry | 33.3% | the check computes it |
| continuous changes | 40.3% | computed again |
| relocation | 5.5% | could be left out |
| discrete change | 4.2% | computed again |
| the rest: track length, sensitive detector, user actions | 7.9% | could be left out |

The check is 42.0% of a step, well below a whole step, and recurring sequences hold more than 20% of the event loop. Rule 2 multiplies the time in stored sequences of the test events by the share of a step that could be left out. That bound is 2.8 node-ms per event. So by the rules written before the run, this is a go.

Against the prediction: e- and e+ steps take more of the event loop than predicted, and recurring sequences hold 24.6% (predicted 15% to 25%). Fewer distinct sequences hold half of the time than predicted. The parts of a step are inside the predicted ranges.

## Why it is closed

The 13.4% that a stored sequence could leave out does not depend on the sequence recurring:

- The sensitive detector and the user actions, which hold most of the rest, have to run on every step with a deposit, stored or not.
- The relocation can be left out only where the next volume is known. A table of the slabs, as in the slab walk, gives it for any step in a stave.
- The check needs the step lengths, 42% of a step, in any case.

So a specialised step loop, idea 3 of the list, reaches the same part of a step for every step, without a store, a lookup or a check of the sequence. What is left for a stored sequence is about 1 node-ms or less. The coordinator closed the idea on this reading, and the numbers of this page went to the work on idea 3.

About the timing: the time-stamp counter is read with a fence around each part, which may move time between parts. The node-ms apply the share of the event loop to the 83.6 node-ms of the official configuration; the job wrote 15.8 for the bound because it used its own short pools, which are dominated by the start (`bound.json` has both).
