# Subtrees that leave no trace

WP9, measured on 2026-12-11 (job 63037134). Stopped. More than half of the time of all tracks is in subtrees that leave no hit and no truth record, but a rule that can be checked at the birth of a track reaches 0.02% of it. Result files are in `results/invisible-2026-12-11/`.

Where the code is: the code measured on this page is at the tag `stop/invisible-subtrees` (c678a60). On main the plugin does not build `src/Geant5InvisibleCensus.cpp`, and `Geant5SlabWalk.cpp` is main's, without the distance functions the census needs. The CMake option `G5_STOP_RECORDS` is off by default and stops the configuration with a pointer to the tag. `--invisible-census` and `--kill-shadow` exit with a message when the plugin lacks the census, so the job scripts of this page stop at their first pool with that option. To repeat a measurement, check out the tag.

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
| of which an electron rule could know at birth, range | 0.02% | 0.02 |
| of which an electron rule could know at birth, twice the range | 0.02% | 0.02 |

The rule rows count only the roots of maximal invisible subtrees, so an electron inside a larger invisible subtree is not counted again.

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

Photons and neutrons hold 41.8% of all track time, 77% of the invisible 54.5%. Neither has a distance it cannot cross: a photon of a few MeV in tungsten or steel reaches the next active layer with a chance of order one, and a neutron can cross the calorimeter. So no bound from interaction lengths or ranges can show at birth that such a subtree stays invisible. That has to be decided by sampling its history, which is the simulation itself.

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

The census of `results/invisible-2026-12-11/` and the model run of `results/invisible-model-2026-12-11/` also subtracted the time of the end-of-track callback twice, so their track times are short by that callback. The code is fixed at this head; those results are not rerun.

### Result of the learned decision

Job 63040348 (`results/invisible-model-2026-12-11/`), snapshot 9537c3e. It ran 128 events of run 1187: the models were trained on the even event numbers and tested on the odd ones. A second test set is 32 events of run 1186 with another seed. Run 1188 does not exist in the input area, so the prediction's "run 1188" became run 1186. The census pool is bit-identical to the official one. In both test sets 54.0% of track time sits in invisible subtrees.

A point of a curve is accepted only if all six losses stay under the limit: the energy in the readout window of each of the four calorimeters, the deposit steps in the tracker and muon system, and the tracks the truth record keeps or could keep. Net node-ms is the removed time minus the estimated cost of the decision in C++, against 83.6 node-ms:

| Model, tracks it runs on | 0.001% | 0.01% | 0.03% |
|---|---|---|---|
| Table, all tracks, test 1187 | +0.19 | +1.62 | +2.75 |
| Table, all tracks, run 1186 | +0.13 | +1.53 | +2.81 |
| GBT, 20 trees, best pre-filter, test 1187 | -0.05 | -0.05 | -0.04 |
| GBT, 200 trees, best pre-filter, test 1187 | -0.64 | -0.64 | -0.64 |
| MLP 32x32, best pre-filter, test 1187 | -0.31 | -0.31 | -0.30 |

The table is particle, region, energy bin and distance to the nearest sensitive layer, scored by the invisible share of the subtree time in its cell on the train half. On test 1187 at 0.01%:

| Quantity | Table |
|---|---|
| Tracks killed per event | about 100,000 |
| Removed share of track time | 2.1% |
| Truth tracks lost | 20 of 511,133 |
| Removed share with the calorimeter limits alone | 5.6% (+4.4 node-ms) |

The trees and the MLP rank tracks by the probability that a track is invisible. Among the tracks with the highest scores a lost truth track or deposit comes early, so on the pre-filtered tracks of test 1187 the removed time stays below 0.5% of track time, with a net loss. The MLP on all tracks is the exception. On test 1187 it removes 1.95% of track time at the 0.01% limit. At 0.03% it removes 3.19%. Its estimated cost is larger than either, so the net is a loss. Pre-filters on test 1187 (`model.txt`):

| Pre-filter | Share of tracks | Invisible time of the roots it passes, share of all track time |
|---|---|---|
| Photons and neutrons above 1 MeV | 12.5% | 31.0% |
| Photons, neutrons and electrons above 1 MeV | 23.0% | 35.8% |
| Photons and neutrons above 3 MeV | 6.4% | 20.7% |
| Any track above 10 MeV | 5.7% | 11.9% |

On test 1187 the trees remove at most 0.03% of track time. On run 1186 the full tree removes 1.17% at the 0.03% limit, with a net loss of 11.4 node-ms. The decision costs in C++ are assumed operation counts (`invisible_model.py`, about 1 ns per comparison), not timings.

The loss sits in all three thirds of depth and in all four calorimeters. At 0.01% the largest share of a third (2e-4 in one third on run 1186) is above the limit that holds for the whole calorimeter, so a limit per layer would be stricter. The net gain of the table is the same on both test sets within 0.1 node-ms.

Against the prediction: the gain comes from the table, and the tree gives none. On test 1187 the full tree removes at most 0.01% of track time at any limit. The prediction was 1% to 12%. The decision cost of the tree (1.6 µs per track, 200 trees of depth 8) is larger than predicted.

Breakdown of the 54.1% of `cells.txt` by the birth of the track (`cells.txt`), as shares of all track time:

| Group | Invisible share |
|---|---|
| Electrons, photons, neutrons | 22.0%, 19.7%, 7.8% |
| ECal, HCal | 34.0%, 14.0% |
| Tungsten, PCB mix, steel | 24.0%, 10.8%, 9.5% |
| Energy 0.3 to 3 MeV | 30.6% |
| Born between 10 and 25.5 ns | 34.8% |
| Born after 25.5 ns | 2.0% |
| Born within 2 mm of a sensitive layer, outside it | 29.5% |
| In cells of at least 1000 tracks whose time is at least 99% invisible | 10.9% |

### Review by Astra 6.3

Full text: `Geant5_work/reviews/invisible_model/astra.txt` in the lab area, outside this repository. Astra read the code at 9537c3e on GitHub; its shell could not run, so it took the numbers from the prompt. Its view:

- The table is worth one more measurement, the trees and the MLP are not. The score ranks by the invisible share and ignores how large a loss is when it happens; a score of expected subtree time over expected weighted loss is a better choice, first as a table with a minimum count per cell.
- No error in the marking: an independent version agreed with `curve()` and `ancestors_max()` on 3,000 random forests.
- Leakage: the operating point is read on each test curve, so the compliance with the limit holds by selection. The threshold must be fixed on train or calibration events and then applied once to fresh events.
- The marking is exact for its proxies. For the official output it is close but different: the census uses the time and position at the end of the step, the readout the stored contribution time and the cell. The truth count is a proxy for the record. The 0.029% of decision 0012 was a shift of cell counts below threshold, a different quantity from lost energy.
- The decision cost of 5 ns per lookup leaves out the features (region, transform, slab search). The census timing may subtract the end-of-track callback twice. In the table the bin of births inside a sensitive layer is merged with births below 0.5 mm.
- Next: a frozen table at the stacking action in shadow mode (no kill), with the cell-level marking of the electron drop census (`Geant5DropCensus.cpp`), on 512 to 1024 fresh events, to measure the loss in cells, hits above threshold and truth, and the event-to-event scatter that sets how many events a gate needs.

## Shadow run of a frozen table

Astra's next step, agreed with the coordinator. The table and its thresholds are frozen on run 1187 only (`bench/gate/invisible_freeze.py`, job 63059582): the cells come from the even events, and the 0.01% and 0.03% points from the odd ones. Each cell needs at least 1000 tracks, and it is selected as a whole. Two scores compete per point: the invisible share of the subtree time, and the subtree time over the weighted loss. The frozen table is then applied once, with no change, to 512 fresh events of each of runs 1184 and 1185 (`bench/jobs/kill_shadow_node.sh`). The test result is this one application. At the stacking action every new secondary gets the cell of the census records; the actions in `Geant5InvisibleCensus.cpp` (G5KillShadow) tag a selected track and its descendants, and kill nothing. The pools must be bit-identical to official ones.

### What counts as lost

The marking runs at the end of the event, before the readout window, and applies the window rule of `Geant5Readout.cpp` (retarded time of the stored contribution or hit and of the cell or hit position, 25 ns).

- Calorimeters: per cell, the float sum of the contributions in the window, with and without those of tagged tracks. A cell is lost if all its contributions in the window are tagged. Energy, cells and cells above threshold (50 keV in the ECal, 250 keV in the HCal) are counted per calorimeter and per layer group of the physics gate, `bench/em_layers.py`.
- Tracker and muon hits: a hit in the window is lost if its track is tagged.
- Truth: a particle of the DDG4 record (after the particle handler has chosen what to keep, before the readout window) is lost if it was made by Geant4 (status SIM_CREATED), is not a primary, passes the window, and its Geant4 track (originalG4ID) is tagged. Primaries are never selected, since the decision only looks at secondaries. Generator entries (documentation lines, gluons, quarks) are not tracks, so no decision touches them. After DDG4 renumbers the record, the key of the particle map is not the Geant4 track id; a first version used the key and counted generator entries as lost.

The census proxy of the curve above counted about 8,000 tracks per event that the record keeps or could keep (511,133 in 64 events). The denominator of the truth loss is every particle of the record that passes the window, generator entries and primaries included, about 7,400 per event; only simulated non-primary particles can be in the numerator.

A check against a real kill comes with the run: on 64 events of run 1184, the same table kills every new secondary whose cell has a rank of at most R (all supported cells are ranked by the score). R is the smallest rank at which the marking loses 3% of the energy of a calorimeter, so that the loss stands above the noise of a real kill. A kill changes the random numbers that follow, so the rest of the event is a new sample. The loss in the published output, official minus kill per event, must agree with the marked loss within 2 standard errors for the calorimeter energies, cells, tracker hits and simulated MCParticles. If it does not, the marking is wrong and the shadow numbers do not count.

A curve over all thresholds of the rank is also written. It is a diagnostic chosen after seeing the data, and the result stays the frozen points.

### The frozen table

Job 63059582 (`results/invisible-freeze-2026-12-12/`). The score of subtree time over weighted loss removes more time than the invisible share at both points, so both policies use it:

| Policy | Cells selected | Removed share of track time on the calibration events | Tracks killed per event | Truth tracks lost (census proxy) |
|---|---|---|---|---|
| 0.01% | 56 | 2.80% | 138,625 | 17 of 511,133 |
| 0.03% | 60 | 5.09% | 219,968 | 72 of 511,133 |

The file lists the cells each policy selects and a rank for every cell with support, for the diagnostic.

### Committed before the shadow run

Written on 2026-12-12, after the table was frozen and before the shadow job ran.

- The pools with marking are bit-identical to the official ones.
- Calorimeter energy at the 0.01% policy: 0.3 to 1.5 times the calibration loss, so 2e-5 to 1e-4 per calorimeter. At least one calorimeter in one of the two runs goes above 1e-4, since the point was chosen at the limit on the calibration events.
- Cells that vanish: 1e-4 to 5e-4 of all cells, mostly below threshold; cells above threshold 1e-5 to 1e-4. Layer 1 and the last group carry the largest shares.
- Truth, with the real record: a particle is kept when it made a hit, so a subtree the census calls invisible holds none. The lost particles come from subtrees with a deposit that the table selects by mistake. The loose test table of the dry run lost 1.0% of the particles where it lost 0.4% of the ECal barrel energy. So the truth loss is 2 to 3 times the energy loss: 1e-4 to 3e-4 at the 0.01% policy. It likely fails a 0.01% limit on truth.
- Tracker and muon hits: below 1e-4.
- Cost of the decisions, with the features: 50 to 150 ns each, on about 1.75 million new secondaries per event (more than the tracks, since the stack also holds tracks that other actions kill). The paired CPU change of the loop is +0.4% to +1.3%. The 0.01% policy removes 2.8% of track time, 2.2 node-ms; net of the decisions, 1.1 to 1.9 node-ms.
- Real-kill check: all quantities agree within 2 standard errors.

If the truth loss fails, a rule that is aware of truth needs more than a new label: the census label already counts any hit at any time. The model needs features that separate subtrees that touch a sensitive volume at all, for example a bound on how far the subtree can reach (range of an electron, a few attenuation lengths of a photon) against the distance to the nearest sensitive layer in all directions, and never to select a track whose parent made a kept particle in the same volume.

### Result of the shadow run

Verdict: STOP. Job 63062476 used 1 node for 29 minutes (`jobs.txt`). The frozen 0.01% point holds every loss except the cells that vanish (all their deposit in the window removed, at any energy). Net of the decisions, it saves about 0.4 node-ms. The 0.03% point would save more and fails on ECal cells above threshold.

| Run | Value |
|---|---|
| Job | 63062476, snapshot d54a4b3 |
| Use | 1 node, 29 minutes, 0.49 node-hours |
| Files | `results/kill-shadow-2026-12-12/` |
| Events with marking | 512 of run 1184, 512 of run 1185, both bit-identical to the official pools |

The marking passes its check. The real kill ran at rank 165 on 64 events of run 1184. All ten quantities agree with the marking within 2 standard errors:

| Quantity | Marked loss | Official minus kill |
|---|---|---|
| ECal barrel energy | 3.68% | 2.12% ± 1.09% |
| ECal endcap energy | 3.39% | 1.87% ± 1.58% |
| HCal barrel energy | 1.42% | 4.03% ± 3.10% |
| HCal endcap energy | 0.72% | 1.68% ± 1.74% |
| ECal barrel cells | 14.4% | 13.6% ± 1.2% |
| ECal endcap cells | 12.2% | 10.5% ± 1.9% |
| HCal barrel cells | 4.89% | 4.93% ± 2.25% |
| HCal endcap cells | 3.63% | 3.70% ± 1.3% |
| Simulated MCParticles | 1.16% | -1.27% ± 1.82% |
| Tracker and muon hits | 1.27% | -2.97% ± 3.05% |

The cells test the marking well, the energies less so. For truth and the tracker the error is larger than the marked loss, so the check cannot tell a right marking from none there.

The losses at the frozen points below are fractions of the official total over all 1024 events, with the standard error of the ratio over events. The scatter from event to event is about 32 times that error.

| Quantity | 0.01% point | 0.03% point |
|---|---|---|
| ECal barrel energy | 5.4e-5 ± 0.7e-5 | 1.48e-4 ± 0.07e-4 |
| ECal endcap energy | 4.6e-5 ± 0.7e-5 | 1.74e-4 ± 0.07e-4 |
| HCal barrel energy | 6.8e-5 ± 3.1e-5 | 0.91e-4 ± 0.31e-4 |
| HCal endcap energy | 5.2e-5 ± 1.0e-5 | 1.11e-4 ± 0.10e-4 |
| ECal barrel cells above threshold | 8.3e-5 ± 0.9e-5 | 3.67e-4 ± 0.10e-4 |
| ECal endcap cells above threshold | 8.0e-5 ± 0.6e-5 | 4.33e-4 ± 0.08e-4 |
| HCal barrel cells above threshold | 3.4e-5 ± 1.1e-5 | 0.65e-4 ± 0.13e-4 |
| HCal endcap cells above threshold | 3.9e-5 ± 0.7e-5 | 1.61e-4 ± 0.10e-4 |
| Cells that vanish, lowest to highest calorimeter | 1.2e-4 to 3.2e-4 | 4.6e-4 to 9.1e-4 |
| Tracker and muon hits | 1.4e-5 ± 0.2e-5 | 1.02e-4 ± 0.05e-4 |
| Truth, particles of the record in the window | 2.8e-5 ± 0.3e-5 | 1.02e-4 ± 0.05e-4 |
| Truth particles lost, of 7.58 million | 214 | 775 |
| Tracks selected per event | 134,000 | 214,000 |

The two runs agree within two combined errors on every line. These are point estimates: a value under the limit does not put the loss under the limit within its error. The HCal barrel energy at the 0.01% point, 6.8e-5 ± 3.1e-5, is the clearest case.

In the ECal the last layer group holds the largest loss; the groups before it do not rise in order. At the 0.01% point, energy lost per layer group:

| Layers | ECal barrel | ECal endcap |
|---|---|---|
| 1 | 3.1e-5 ± 0.9e-5 | 1.9e-5 ± 0.6e-5 |
| 2 to 5 | 2.5e-5 ± 0.6e-5 | 3.5e-5 ± 1.4e-5 |
| 6 to 10 | 4.6e-5 ± 1.0e-5 | 3.4e-5 ± 1.0e-5 |
| 11 to 20 | 4.4e-5 ± 0.9e-5 | 3.2e-5 ± 0.9e-5 |
| 21 and above | 9.0e-5 ± 1.6e-5 | 6.3e-5 ± 1.2e-5 |

In the HCal the layer groups agree within their errors. The middle group of the barrel is the exception, at 3.1e-4 ± 2.0e-4, with an error almost as large as the value. All groups and both points are in `shadow_loss.txt`.

The lost truth particles, summed over both runs from `shadow_loss.json.gz` (the combined entry keeps only the 15 most frequent kinds, and the text summary prints eight):

| Lost truth particles | 0.01% point | 0.03% point |
|---|---|---|
| Electrons with a tracker hit | 63 | 581 |
| Charged pions with a calorimeter hit | 75 | 75 |
| Photons with a tracker hit | 24 | 67 |
| Electrons and positrons with a calorimeter hit | 24 | 24 |
| Muons with a calorimeter hit | 22 | 22 |
| Other | 6 | 6 |
| All | 214 | 775 |

At the 0.01% point no kind holds most of the loss; at the 0.03% point electrons with a tracker hit hold three quarters. Lost tracker and muon hits:

| Lost hits | 0.01% point | 0.03% point |
|---|---|---|
| Long strips, barrel and endcap | 28 | 316 |
| Short strips, barrel and endcap | 34 | 278 |
| Muon system | 35 | 90 |
| Pixels | 0 | 6 |
| All | 97 | 690 |

The cost of the decisions comes from three pairs of pools on run 1184, official against decisions only, with no marking. Loop CPU goes up by 2.17%, the same in all three pairs; loop node-ms, from the wall time of the pools, go up by 2.52% ± 0.42%. With about 1.0 million decisions per event, that is about 430 ns per decision. The removed share of track time was measured on the calibration events of run 1187 with the census timer, which reads high on short calls (see the slab jump page). No pool was timed with the kill, so the net numbers are estimates.

| | 0.01% point | 0.03% point |
|---|---|---|
| Removed share of track time | 2.80% | 5.09% |
| Removed share of the loop, tracks at 95% of it | 2.66% | 4.83% |
| Cost of the decisions, share of the loop | 2.17% | 2.17% |
| Net share of the loop | 0.5% | 2.7% |
| Net node-ms, of 83.6 | 0.4 | 2.2 |

Against the prediction:

| Item | Predicted | Measured |
|---|---|---|
| Bit identity, real-kill check | both pass | both pass |
| Calorimeter energy, 0.01% point | 2e-5 to 1e-4, one above 1e-4 | 4.6e-5 to 6.8e-5, none above 1e-4 |
| Cells that vanish | 1e-4 to 5e-4 | 1.2e-4 to 3.2e-4 |
| Cells above threshold | 1e-5 to 1e-4 | 3.4e-5 to 8.3e-5 |
| Largest share by depth | layer 1 and the last group | the last group; layer 1 is not among the largest |
| Truth, 0.01% point | 1e-4 to 3e-4, likely failing | 2.8e-5, passing |
| Tracker | below 1e-4 | 1.4e-5 |
| Cost of the decisions | +0.4% to +1.3% | +2.17% |
| Net node-ms | 1.1 to 1.9 | about 0.4 |

The truth loss is about half the energy loss, where the prediction expected 2 to 3 times. The loose test table that set the prediction selected far more than the frozen one, so its ratio did not carry over.

If the idea is taken up again, the decision has to cost much less than 430 ns. One option is to decide from the region and energy alone and compute the distance to the sensitive layers only for tracks in the cells near the threshold. Even a decision that costs nothing removes only 2.8% of the track time at the 0.01% point.
