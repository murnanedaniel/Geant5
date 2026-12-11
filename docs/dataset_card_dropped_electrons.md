# Dataset card text for productions with dropped electrons

This is the text for the card of a production that drops electrons of low energy in the absorber plates ([decision 0012](decisions/0012-dropped-electrons.md)). It comes in addition to the [text for the late limit](dataset_card_late_limit.md). The option is on for new productions from 2026-12-11, so their cards need this text. Productions made before that don't have the drop. The text starts below the line.

***

## Electrons of low energy in the absorber plates

The calorimeters of this detector are stacks of absorber plates and sensitive layers. The plates are made of tungsten in the ECal and of steel in the HCal, and they aren't read out. To save computing time, the simulation didn't follow some electrons of low energy that were made inside a plate. An electron was left out
if it had less than 0.3 MeV when it was made and its range was shorter than the distance to the surface of the plate. Most of these electrons would have stopped inside the plate. Primary particles, positrons and all electrons outside the plates were followed.

The range is an average, so a few of them would have left the plate. Some would have radiated a photon that leaves it. So a few very small signals are missing. We measured this with 5,120 ttbar events, by marking the electrons and removing what they and their descendants left in the calorimeters:

| Loss in % of the cells | ECal barrel | ECal endcap | HCal barrel | HCal endcap |
|---|---|---|---|---|
| cells above the digitisation threshold | 0.001 | 0.001 | less than 0.001 | less than 0.001 |
| cells below the threshold | 0.025 | 0.029 | 0.017 | 0.021 |

The thresholds are 50 keV in the ECal and 250 keV in the HCal. In bunch crossings with 200 pileup collisions the losses aren't larger.

We also compared two samples of 102,400 events, with and without these electrons, after digitisation and reconstruction. We looked at 66 quantities of tracks, calorimeter cells, clusters and particle-flow objects, of which 18 agree within 0.1%. None of the other 48 shows a clear change, but for them the samples are too small to exclude 0.1%.

Don't use this dataset for:

- studies of calorimeter cells below these thresholds, if an effect of some 0.01% matters
- the energy left in the absorber plates. The energy of an electron that was left out isn't recorded.

The options of the simulation are written in every event of the Geant4 output, as the parameter `G5_options`.
