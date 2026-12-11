# 0012: Low-energy electrons made in absorber plates may be dropped

Status: accepted in principle on 2026-12-11. The option is off until the final gate below has passed. Decided by: Daniel Murnane (PI).

## The question and the answer

The PI was asked on 2026-12-11: "Do you accept this loss of HCal cells, so that I can run the full physics test of the dropped electrons together with the late-hits rule, and switch the option on for new productions if nothing fails?"

The PI answered "Yes, I accept it. But of course comprehensively document it, and try to tune that to reduce the impact as much as possible."

## What is dropped

The ECal and the HCal are stacks of absorber plates and sensitive layers. The plates are tungsten in the ECal and steel in the HCal, and they are not read out. Photons and charged particles make many electrons of low energy inside them. Most of these electrons stop in the
plate where they are made.

The setting for new productions is called `safe03`. A secondary electron is removed before its first step if all of this is true:

- it is made in an absorber plate of the ECal or the HCal
- it has less than 0.3 MeV
- its range is shorter than the distance to the nearest surface of the plate, so it can't leave the plate.

All other electrons are tracked as before. Primary particles and positrons are never removed. The range is the one in the tables of Geant4.

We do it for the time. `safe03` saves 3.64 ± 0.11% of the CPU time of Geant4 ([tuning](../benchmarks/em_settings.md#result-of-the-tuning)).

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

The acceptance covers these sizes. A larger loss, or another quantity that fails, goes back to the PI.

## What has to happen before it is switched on

| Condition | State |
|---|---|
| The setting is tuned to lose less, with a rule that is committed before the result is seen | done on 2026-12-11. The limit on the saving was changed once, before the repeated timing was read. It made no difference to the choice |
| One full gate of 80 runs without a failing quantity, together with the rule for late hits of decision [0011](0011-late-track-limit.md) | running |
| The result is reported before the option is switched on | open |

## Limits

- The digitisation thresholds are 50 keV in the ECal and 250 keV in the HCal. The loss was judged with these. A study with a lower threshold would see a larger part of it.
- The loss was measured by taking the marked electrons out of an ordinary simulation. This doesn't show what follows from the changed sequence of random numbers. The gate covers it, with larger errors.
- 50 of the 66 quantities of the `born2` gate are not resolved to 0.1%. Among them are most of the tracker hit counts and the energy of most single calorimeter parts.
- At pileup 200 the digitiser's own time window, its smearing and its noise were left out.
- Only ttbar events were tested, in the Open Data Detector.

## Who should not use it

- Studies of cells below the digitisation thresholds, for example of a lower threshold or of noise, if an effect of some 0.01% matters.
- Studies of the Geant4 output before digitisation, where the missing cells are present in stock Geant4.
- Studies of the energy left in the absorber plates. The energy of a dropped electron is not recorded anywhere.

## How to switch it off

It is off unless `stack/ddsim_golden.py` gets the option `--em-settings` with a limit. `safe03` is `--em-settings deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3`. A calorimeter that is left out of this list, or has the value 0, is simulated without the drop. Existing datasets don't change.

Every event of the Geant4 output has the options of its simulation in the string parameter `G5_options`. A file without `em_settings` in it was made without the drop, if it has this parameter at all. Older files don't have it. We compared two events with and without the parameter, and everything else in the file was the same apart from the time stamp. The parameter is in the output of Geant4 only. The published tables don't carry it, so their card has to name the setting. A production with the drop carries the [text for the dataset card](../dataset_card_dropped_electrons.md).
