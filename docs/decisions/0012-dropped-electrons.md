# 0012: Low-energy electrons made in absorber plates may be dropped

Status: accepted in principle on 2026-12-11. The option is off until the final gate below has passed. Decided by: Daniel Murnane (PI).

## The question and the answer

The PI was asked on 2026-12-11: "Do you accept this loss of HCal cells, so that I can run the full physics test of the dropped electrons together with the late-hits rule, and switch the option on for new productions if nothing fails?"

The PI answered "Yes, I accept it. But of course comprehensively document it, and try to tune that to reduce the impact as much as possible."

## What is dropped

The ECal and the HCal are stacks of absorber plates and sensitive layers. The plates are tungsten in the ECal and steel in the HCal, and they are not read out. Photons and charged particles make many electrons of low energy inside them. Most of these electrons stop in the
plate where they are made.

The setting that was measured is called `born2`. A secondary electron that is made in a plate with less than 0.3 MeV is removed before its first step. All other electrons are tracked as before. Primary particles and positrons are never removed.

We do it for the time. `born2` saves 5.1 ± 0.4% of the CPU time of Geant4.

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

The acceptance covers these sizes. A larger loss, or another quantity that fails, goes back to the PI.

## What has to happen before it is switched on

1. The setting is tuned to lose less, with a rule that is committed before the result is seen ([plan](../benchmarks/em_settings.md)).
2. The tuned setting passes one full gate of 80 runs without a failing quantity, together with the rule for late hits of decision [0011](0011-late-track-limit.md). The two together have not been tested yet.
3. The result is reported before the option is switched on.

## Limits

- The digitisation thresholds are 50 keV in the ECal and 250 keV in the HCal. The loss was judged with these. A study with a lower HCal threshold would see a larger part of it.
- 50 of the 66 quantities of the gate are not resolved to 0.1%. Among them are most of the tracker hit counts and the energy of most single calorimeter parts.
- The HCal barrel at pileup 200 is not tested to 0.1% either.
- Only ttbar events were tested, in the Open Data Detector.

## Who should not use it

- Studies of the HCal below 250 keV per cell, for example of a lower threshold or of noise.
- Studies of the Geant4 output before digitisation, where the missing cells are present in stock Geant4.
- Studies of the energy left in the absorber plates. The energy of a dropped electron is not recorded anywhere.

## How to switch it off

It is off unless `stack/ddsim_golden.py` gets the option `--em-settings` with a limit. Existing datasets don't change.
