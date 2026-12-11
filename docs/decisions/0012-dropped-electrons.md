# 0012: Low-energy electrons made in absorber plates may be dropped

Status: in force for new productions from 2026-12-11. Decided by: Daniel Murnane (PI), under the condition that nothing fails in the full gate. The project lead switched the option on after the result of the gate was reported.

## The question and the answer

The PI was asked on 2026-12-11: "Do you accept this loss of HCal cells, so that I can run the full physics test of the dropped electrons together with the late-hits rule, and switch the option on for new productions if nothing fails?"

The PI answered "Yes, I accept it. But of course comprehensively document it, and try to tune that to reduce the impact as much as possible."

## What is dropped

The ECal and the HCal are stacks of absorber plates and sensitive layers. The plates are tungsten in the ECal and steel in the HCal, and they are not read out. Photons and charged particles make many electrons of low energy inside them. Most of these electrons stop in the
plate where they are made.

The setting for new productions is called `safe03`. A secondary electron is removed before its first step if all of this is true:

- it is made in an absorber plate of the ECal or the HCal
- it has less than 0.3 MeV
- its range is shorter than the distance to the nearest surface of the plate.

All other electrons are tracked as before. Primary particles and positrons are never removed. The range is the one in the tables of Geant4. It is calculated from the mean energy loss, so a single electron can go a little further, and it can radiate a photon that leaves the plate. The marked electrons below show how much signal is lost in this way.

We do it for the time. `safe03` saves 3.64 ± 0.11% of the CPU time of Geant4 ([tuning](../benchmarks/em_settings.md#result-of-the-tuning)). In the official layout of 16 processes with 16 threads, with a compiler profile trained with the drop, it saved 4.3 node-ms per event side by side ([timing](../benchmarks/drop_profile.md)).

The question to the PI was about an earlier setting, `born2`. It removed every secondary electron below 0.3 MeV in a plate, also those close to the surface. It saves 5.0%, but it loses far more cells. `safe03` is the result of the tuning that the PI asked for.

## The accepted loss

An electron that is made close to the surface of a plate can leave it and reach a sensitive layer. If it is dropped, this small signal is missing. The PI was told these numbers for `born2`, from 102,400 ttbar events without pileup ([gate run](../benchmarks/em_settings.md#result-of-the-gate-run)):

| HCal endcap, cells in the Geant4 output | Shift in % |
|---|---|
| all cells | -0.28 ± 0.04 |
| cells of layer 1 below twice the digitisation threshold | -0.37 ± 0.07 |

| HCal, cells below the digitisation threshold | Cells, shift in % | Lost per ttbar event | Lost per crossing at pileup 200 |
|---|---|---|---|
| barrel | -0.36 ± 0.06 | 2.3 | 19 |
| endcap | -0.60 ± 0.04 | 9.8 | 121 |

Above the threshold a loss of about 0.05% of the HCal endcap cells is possible at pileup 200. It is not established.

### What is left of the loss with the chosen setting

| Lost cells per ttbar event | ECal barrel | ECal endcap | HCal barrel | HCal endcap |
|---|---|---|---|---|
| `born2` | 1.07 | 1.54 | 3.28 | 10.40 |
| `safe03` | 0.51 | 0.54 | 0.11 | 0.36 |

These numbers come from marked electrons in 5,120 ttbar events. For `safe03` the largest shift among cells and energy, above and below the threshold in all four calorimeters, is 0.029%. It is in the cells below the threshold of the ECal endcap. At pileup 200 it is 0.025%, and no cell count or energy above the threshold
changes by more than 0.001%.

In the final gate the two HCal endcap quantities that failed for `born2` don't fail:

| HCal endcap, shift in % against stock Geant4 with the window | `born2` | `safe03` |
|---|---|---|
| all cells | -0.28 ± 0.04 | -0.005 ± 0.039 |
| cells of layer 1 below twice the digitisation threshold | -0.37 ± 0.07 | +0.057 ± 0.067 |

So the loss that the PI accepted for `born2` was not needed for the chosen setting. The acceptance isn't a reason to use a setting with a larger loss. Such a change goes back to the PI.

## The conditions, and what was found

| Condition | Result |
|---|---|
| The setting is tuned to lose less, with a rule that is committed before the result is seen | met: `safe03` ([tuning](../benchmarks/em_settings.md#result-of-the-tuning)) |
| One full gate of 80 runs without a failing quantity, together with the rule for late hits of decision [0011](0011-late-track-limit.md) | met: no failure in the 66 quantities or in the layers ([gate](../benchmarks/em_settings.md#result-of-the-final-gate)) |
| No failure at pileup 200 | met in 196 crossings with marked electrons ([pileup](../benchmarks/em_settings.md#the-chosen-setting-at-pileup-200)) |
| The result is reported before the option is switched on | met on 2026-12-11 |
| The official build gives the same events as the build of the gate | met: 0 of 1,024 events differ ([test](../benchmarks/em_settings.md#the-same-events-with-the-official-build)) |

## Two rules that were changed during the study

Both changes were made on 2026-12-11. The times are those of the commits, in Pacific time.

| Rule | Change | What was known at that time |
|---|---|---|
| A setting has to save at least 3.5% of the CPU time | 3.0%, at 03:25, by the project lead. The PI wasn't asked | the losses and the first timing of all settings, but not the repeated timing. `safe03` also passes the first limit |
| A run of the gate is stopped if its share of late hits is above a thousandth of that in stock Geant4 | at 07:37: the late hits may not exceed the number that the late tracks can complete | all runs had ended, and 16 of 160 were over the old limit. Their late hits had been seen, but no quantity of the gate had been compared |

The reasons are on the page of the study, for the [saving](../benchmarks/em_settings.md#selection-rule) and for the [late hits](../benchmarks/em_settings.md#a-check-that-was-changed-after-the-runs).

## Limits

- The digitisation thresholds are 50 keV in the ECal and 250 keV in the HCal. The loss was judged with these. A study with a lower threshold would see a larger part of it.
- The loss was measured by taking the marked electrons out of an ordinary simulation. This doesn't show what follows from the changed sequence of random numbers. The gate covers it, with larger errors.
- 48 of the 66 quantities of the final gate are not resolved to 0.1%. Among them are most single detectors and the mean residuals of the track parameters. For these the gate shows only that there is no clear failure.
- The energy in groups of layers has errors from 0.05% to 0.6%, so agreement to 0.1% isn't shown there.
- The loss itself, 0.029% at most, is too small for the gate. Its size comes from the marked electrons alone.
- The gate can't exclude a few late hits from another cause than the rule of decision 0011. The check on late hits has a limit, and such hits can stay below it.
- At pileup 200 the digitiser's own time window, its smearing and its noise were left out.
- Only ttbar events were tested, in the Open Data Detector.

## Who should not use it

- Studies of cells below the digitisation thresholds, for example of a lower threshold or of noise, if an effect of some 0.01% matters.
- Studies of the Geant4 output before digitisation, where the missing cells are present in stock Geant4.
- Studies of the energy left in the absorber plates. The energy of a dropped electron is not recorded anywhere.

## How to switch it off

The official command on the [hill-climb page](../hill_climb.md) has the option. Leave out `--steering-arg=--em-settings` and the argument after it, and every electron is tracked. `stack/ddsim_golden.py` itself doesn't drop anything unless it gets the option
`--em-settings deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3`. The four limits are in MeV, for barrel (`b`) and endcap (`e`) of the ECal (`e`) and the HCal (`h`). A calorimeter that is left out of the list, or has the value 0, is simulated without the drop. Existing datasets don't change.

Every event of the Geant4 output has the options of its simulation in the string parameter `G5_options`. A file without `em_settings` in it was made without the drop, if it has this parameter at all. Older files don't have it. We compared two events with and without the parameter, and everything else in the file was the same apart from the time stamp. The parameter is in the output of Geant4 only. The published tables don't carry it, so their card has to name the setting. A production with the drop carries the [text for the dataset card](../dataset_card_dropped_electrons.md).
