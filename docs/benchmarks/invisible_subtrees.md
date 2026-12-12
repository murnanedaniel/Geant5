# Subtrees that leave no trace

WP9, measured on 2026-12-11 (job 63037134). Stopped. More than half of the time of all tracks is in subtrees that leave no hit and no truth record, but a rule that can be checked at the birth of a track reaches 0.02% of it. Result files are in `results/invisible-2026-12-11/`.

Started on 2026-12-11. Idea 7 of the moonshot list of Astra 6.3: do not simulate a particle whose whole history, with all its descendants, deposits nothing in a sensitive volume and leaves no truth record. An earlier census of electron range rejection is in [integrate_out.md](integrate_out.md#range-rejection-of-electrons-dropped); since then the [drop](../decisions/0012-dropped-electrons.md) has removed the electrons below 0.3 MeV that cannot leave their plate.

## Committed before the measurement

Written on 2026-12-11, before the census of this page ran.

Prediction:

- With an oracle that knows the future of every track, the largest subtrees without a hit or a truth record hold 15% to 30% of the time of all tracks. Most of it starts with photons and neutrons in the HCal and ECal absorbers.
- A rule that can be checked at the birth of a track without simulating it reaches less than 1% of the time of all tracks, under 0.8 node-ms per event. The rule: an electron that cannot make a secondary above the production cuts, with its range from the tables shorter than its distance to the surface of a volume without daughters and without a sensitive detector. Photons and neutrons have no such bound, since each can cross any thickness with a small chance.

Rule:

1. The oracle bound is the summed time of those subtrees as a share of the time of all tracks, applied to the event loop of the official configuration.
2. Go, which means a design for review, if the rule above, with the range or twice the range, reaches at least 1 node-ms per event. Otherwise stop, with the oracle bound and its split by particle, place and energy recorded here.

## How it is measured

`--invisible-census DIR` (`bench/plugin/src/Geant5InvisibleCensus.cpp`) runs with the official build and options. A track is visible if it deposits energy in a volume with a sensitive detector, or takes a step there with a charge. It is recorded if it is a primary, or made inside the tracking cylinder above the 0.1 GeV threshold of the truth record, which is the list of particles in the output file; outside the cylinder the record keeps a particle only if it has a hit. The time of a track runs from the end of the track before to its own end, without the time of the census. The census changes no track: the same events without it are compared bit for bit.

The census ran on 256 ttbar events of run 1187, one per thread of a node, with the official build and options.

## Result

| | Share of the time of all tracks | Node-ms per event, at most |
|---|---|---|
| Subtrees without a hit or a truth record, with an oracle | 54.5% | 45.6 |
| of which an electron rule could know at birth, range | 0.00% | 0.00 |
| of which an electron rule could know at birth, twice the range | 0.02% | 0.02 |

The node-ms apply the share to the 83.6 node-ms of the whole Geant4 stage, so they are upper bounds. The tracks hold 95% of the CPU time of the event loop in the same pool. The census adds 4.7% to that CPU time, and its events are bit-identical to those without it.

The rule reaches 0.02 node-ms, far below the 1 node-ms of the rule above. Stop.

The prediction of the oracle bound, 15% to 30%, was too low. The prediction for the rule held: under 1%.

## Where the invisible time is

Per event there are 315,162 such subtrees with 894,305 tracks. By the particle at the root and the place where it starts:

| Root | Share of the time of all tracks | Roots per event | Tracks per root | Time per root, µs |
|---|---|---|---|---|
| photon, ECal | 21.9% | 153,358 | 2.7 | 25 |
| photon, HCal | 8.1% | 50,307 | 3.9 | 28 |
| neutron, ECal | 6.7% | 4,969 | 7.7 | 237 |
| e-, ECal | 4.3% | 28,722 | 1.8 | 27 |
| neutron, HCal | 3.4% | 3,179 | 10.6 | 187 |
| e-, tracker | 2.1% | 12,959 | 1.3 | 28 |
| e+, ECal | 1.6% | 3,484 | 7.6 | 79 |
| e-, HCal | 1.4% | 17,312 | 2.2 | 14 |

By the energy of the root:

| Energy of the root | Share of the time of all tracks |
|---|---|
| below 0.3 MeV | 5.9% |
| 0.3 to 10 MeV | 36.6% |
| 10 to 32 MeV | 7.9% |
| above 32 MeV | 4.1% |

## Why a proof at birth reaches so little

Photons and neutrons hold 41.8% of the 54.5%. Neither has a distance it cannot cross: a photon of a few MeV in tungsten or steel reaches the next active layer with a chance of order one, and a neutron can cross the calorimeter. So no bound from interaction lengths or ranges can show at birth that such a subtree stays invisible. That has to be decided by sampling its history, which is the simulation itself.

For electrons the rule needs no secondary above the production cuts and a range shorter than the way out of a passive volume. After the drop of [decision 0012](../decisions/0012-dropped-electrons.md), the electrons that pass it are almost all gone, as the table above shows. The invisible electron subtrees that are left (8.9%) either start above the cuts, so they can make photons, or start too close to an active layer for the range.

Astra 6.3 also proposed to draw the competing interaction distances of a particle first and to build its trajectory only where a bound does not settle the outcome. For the photon roots above, the first interaction distance is already all that the slab walk computes before the interaction, so that leaves out little more than the walk does.

## Checks

- Events with and without the census are bit-identical (256 events, every collection).
- The census time is removed from the time of each track. What it cannot remove is the cost of its stepping action, one pointer test per step and a store when a charged track or a deposit is in a sensitive volume.
- A track is called visible for a deposit after the readout window too. This makes fewer subtrees invisible, so it can only lower the oracle bound.

## Where the invisible time could be known: breakdown

The coordinator asked to break the 54.5% down before the idea is closed, and to look for a certificate that becomes true later in the life of a track, not at its birth. Every track is a birth inside its subtree, so a census per track, of its own time and of whether its own subtree stays invisible, shows where such a certificate could act.

### Committed before the second census

Written on 2026-12-11, before the second census ran. Bins: particle, region, material, energy and global time at the birth of the track, and its distance along the normal of an ECal or HCal stave to the nearest sensitive layer of that stave.

Prediction:

- More than 90% of the invisible time is in tracks born in the first 10 ns, since the limit at 25.5 ns stops later tracks at once.
- The invisible neutron time is mostly in neutrons born at 0.3 to 10 MeV. A neutron does not thermalise within 25 ns, so a certificate that waits for thermal energy finds almost nothing.
- Most invisible photon time is in tungsten and steel, at less than 5 mm from a sensitive layer in the ECal. The distance does not separate invisible from visible tracks there.
- No bin that holds at least 0.5% of the time of all tracks has more than 99% of its time in invisible subtrees.

## A learned decision at birth, with a measured loss

Daniel asked whether a model could tell at the birth of a track that its subtree is very unlikely to leave a hit or a truth record. This is a decision with a measured loss, like the drop of [decision 0012](../decisions/0012-dropped-electrons.md), and not a surrogate of a shower: a track that the model selects is not simulated at all. Any use in production would go to Daniel as a decision.

The study is offline. The census writes one record per track: features that a stacking action can compute at birth, and what its subtree holds (time, deposits in the readout window per calorimeter and third of depth, deposit steps in other sensitive volumes, tracks the truth record keeps or could keep). Killing a track removes its subtree; if an ancestor is killed too, only the outermost one counts. So for every threshold of a score, the removed time and the lost deposits follow from the records exactly.

### Committed before the run

Written on 2026-12-11, before the census with records ran. Train on half the events of run 1187, test on the other half and on events of run 1188.

Prediction, at a loss of energy of at most 0.01% in every calorimeter:

- A gradient-boosted tree removes 3% to 8% of the time of all tracks, 2.5 to 6.7 node-ms per event. At 0.001% it removes 1% to 3%, at 0.03% 5% to 12%.
- A lookup table by particle, region, energy and distance to a sensitive layer reaches about half of the tree.
- The tree costs about 0.5 µs per track in C++ and runs on about a million tracks per event. That is around 3% of the time of all tracks, so most of what it removes is spent on the decision. A table costs a few ns per track.
- The lost energy sits in the thirds of depth where the killed tracks start, from photons that convert or scatter into a sensitive layer. The loss on run 1188 is within a factor 2 of that on the test half of run 1187.

### Known bias of the timing

The time of a track is the time from the end of the previous track to its own end, minus the census. So the work between two tracks, post-tracking, stacking of the secondaries and the classification of tracks killed in the stack, is charged to the next track that Geant4 takes from the stack (review on PR 123). The stack is last in, first out, so that track is most often a daughter or a sibling in the same subtree, and the sums by subtree move less than the time of single tracks. The curves use subtree sums; any gain read from them goes through a paired timing gate before use.

### Result of the learned decision

Job 63040348 (`results/invisible-model-2026-12-11/`), snapshot 9537c3e. It ran 128 events of run 1187: the models were trained on the even event numbers and tested on the odd ones. A second test set is 32 events of run 1186 with another seed. Run 1188 does not exist in the input area, so the prediction's "run 1188" became run 1186. The census pool is bit-identical to the official one. In both test sets 54.0% of track time sits in invisible subtrees.

A point of a curve is accepted only if all six losses stay under the limit: the energy in the readout window of each of the four calorimeters, the deposit steps in the tracker and muon system, and the tracks the truth record keeps or could keep. Net node-ms is the removed time minus the estimated cost of the decision in C++, against 83.6 node-ms:

| Model, tracks it runs on | 0.001% | 0.01% | 0.03% |
|---|---|---|---|
| Table, all tracks, test 1187 | +0.19 | +1.62 | +2.75 |
| Table, all tracks, run 1186 | +0.13 | +1.53 | +2.81 |
| GBT, 20 trees, best pre-filter | -0.05 | -0.05 | -0.03 |
| GBT, 200 trees, best pre-filter | -0.64 | -0.64 | -0.60 |
| MLP 32x32, best pre-filter | -0.31 | -0.30 | -0.30 |

The table is particle, region, energy bin and distance to the nearest sensitive layer, scored by the invisible share of the subtree time in its cell on the train half. On test 1187 at 0.01%:

| Quantity | Table |
|---|---|
| Tracks killed per event | about 100,000 |
| Removed share of track time | 2.1% |
| Truth tracks lost | 20 of 511,133 |
| Removed share with the calorimeter limits alone | 5.6% (+4.4 node-ms) |

The trees and the MLP rank tracks by the probability that a track is invisible. Among the tracks with the highest scores there is a lost truth track or deposit before any time is removed, so the removed time stays near zero. The pre-filters were photons and neutrons above 1 or 3 MeV, and any track above 10 MeV. They pass between 6% and 23% of tracks. Those tracks are the roots of only 12% to 36% of the invisible time, and the trees still remove nothing.

The loss sits in all three thirds of depth and in all four calorimeters. At 0.01% the largest share of a third (2e-4 in one third on run 1186) is above the limit that holds for the whole calorimeter, so a limit per layer would be stricter. The net gain of the table is the same on both test sets within 0.1 node-ms.

Against the prediction: the gain comes from the table, and the tree gives none. The tree removes nothing at any limit, where 1% to 12% was predicted. The decision cost of the tree (1.6 µs per track, 200 trees of depth 8) is larger than predicted.

Breakdown of the 54.0% by the birth of the track (`cells.txt`), as shares of all track time:

| Group | Invisible share |
|---|---|
| Electrons, photons, neutrons | 22.0%, 19.8%, 7.8% |
| ECal, HCal | 34.0%, 14.0% |
| Tungsten, PCB mix, steel | 24.0%, 10.8%, 9.5% |
| Energy 0.3 to 3 MeV | 30.6% |
| Born between 10 and 25.5 ns | 34.8% |
| Born after 25.5 ns | 2.0% |
| Born within 2 mm of a sensitive layer | 29.5% |
| In cells whose time is at least 99% invisible | 10.9% |

### Review by Astra 6.3

Full text: `reviews/invisible_model/astra.txt`. Astra read the code at 9537c3e on GitHub; its shell could not run, so it took the numbers from the prompt. Its view:

- The table is worth one more measurement, the trees and the MLP are not. The score ranks by the invisible share and ignores how large a loss is when it happens; a score of expected subtree time over expected weighted loss is a better choice, first as a table with a minimum count per cell.
- No error in the marking: an independent version agreed with `curve()` and `ancestors_max()` on 3,000 random forests.
- Leakage: the operating point is read on each test curve, so the compliance with the limit holds by selection. The threshold must be fixed on train or calibration events and then applied once to fresh events.
- The marking is exact for its proxies. For the official output it is close but different: the census uses the time and position at the end of the step, the readout the stored contribution time and the cell. The truth count is a proxy for the record. The 0.029% of decision 0012 was a shift of cell counts below threshold, a different quantity from lost energy.
- The decision cost of 5 ns per lookup leaves out the features (region, transform, slab search). The census timing may subtract the end-of-track callback twice. In the table the bin of births inside a sensitive layer is merged with births below 0.5 mm.
- Next: a frozen table at the stacking action in shadow mode (no kill), with the cell-level marking of the electron drop census (`Geant5DropCensus.cpp`), on 512 to 1024 fresh events, to measure the loss in cells, hits above threshold and truth, and the event-to-event scatter that sets how many events a gate needs.

## Shadow run of a frozen table

Astra's next step, agreed with the coordinator. The table and its thresholds are frozen on run 1187 only (`bench/gate/invisible_freeze.py`, job 63059582): the cells come from the even events, and the 0.01% and 0.03% points from the odd ones. Each cell needs at least 1000 tracks, and it is selected as a whole. Two scores compete per point: the invisible share of the subtree time, and the subtree time over the weighted loss. The frozen table is then applied once, with no change, to 512 fresh events of each of runs 1184 and 1185 (`bench/jobs/kill_shadow_node.sh`). This is the only test result. At the stacking action every new secondary gets the cell of the census records; the actions in `Geant5InvisibleCensus.cpp` (G5KillShadow) tag a selected track and its descendants, and kill nothing. The pools must be bit-identical to official ones.

### What counts as lost

The marking runs at the end of the event, before the readout window, and applies the window rule of `Geant5Readout.cpp` (retarded time of the stored contribution or hit and of the cell or hit position, 25 ns).

- Calorimeters: per cell, the float sum of the contributions in the window, with and without those of tagged tracks. A cell is lost if all its contributions in the window are tagged. Energy, cells and cells above 50 keV (ECal) or 250 keV (HCal) are counted per calorimeter and per layer group of the physics gate (layer 1, 2 to 5, 6 to 10, 11 to 20, 21 and beyond).
- Tracker and muon hits: a hit in the window is lost if its track is tagged.
- Truth: a particle of the DDG4 record (after the particle handler has chosen what to keep, before the readout window) is lost if it was made by Geant4 (status SIM_CREATED), is not a primary, passes the window, and its Geant4 track (originalG4ID) is tagged. Primaries are never selected, since the decision only looks at secondaries. Generator entries (documentation lines, gluons, quarks) are not tracks, so no decision touches them. After DDG4 renumbers the record, the key of the particle map is not the Geant4 track id; a first version used the key and counted generator entries as lost.

The census proxy of the curve above counted about 4,000 kept tracks per event. The real record holds about 14,000 particles per event, of which about 1,000 are generator entries; most of the rest are particles made in the calorimeters with a hit, which the proxy left out unless they also deposited in the window.

A check against a real kill comes with the run: on 64 events of run 1184, the same table kills every new secondary whose cell has a rank of at most R (all supported cells are ranked by the score). R is the smallest rank at which the marking loses 3% of the energy of a calorimeter, so that the loss stands above the noise of a real kill. A kill changes the random numbers that follow, so the rest of the event is a new sample. The loss in the published output, official minus kill per event, must agree with the marked loss within 2 standard errors for the calorimeter energies, cells, tracker hits and simulated MCParticles. If it does not, the marking is wrong and the shadow numbers do not count.

A curve over all thresholds of the rank is also written. It is a diagnostic chosen after seeing the data, not the result.
