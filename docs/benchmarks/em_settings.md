# Standard settings that reduce steps

WP9, measured on 2026-12-10. Electrons, positrons and photons in the calorimeters make 81% of the steps
([what is left](what_is_left.md)). Geant4 has standard settings that lower this number. They are settings of full simulation: every particle that is
tracked is still transported by Geant4, with fewer and larger steps or fewer secondaries of low energy. They change the physics, so each needs the gate of decision 0003.

One setting on this page is in force for new productions from 2026-12-11: `safe03`, under decision [0012](../decisions/0012-dropped-electrons.md). It was chosen in the [tuning](#result-of-the-tuning), where the loss of cells is much smaller than with `born2`, and no quantity fails in its [final gate](#result-of-the-final-gate). All other settings stay off.

## Result

| Idea | Arm | CPU time | Steps | Energy sum, shift in % | Outcome |
|---|---|---|---|---|---|
| P07 | `apply` | 0.857 ± 0.002 | 0.772 | -1.43 ± 0.30 | fails on energy and cells |
| P07 | `apply_small` | 1.022 ± 0.004 | 0.983 | +0.58 ± 0.33 | slower |
| P07 with P08 | `apply_cut1` | 0.828 ± 0.003 | 0.740 | -2.71 ± 0.28 | fails |
| P08 | `cut1` | 0.991 ± 0.003 | 0.988 | -0.19 ± 0.29 | saves less than 3% |
| P08 | `cut2` | 0.974 ± 0.004 | 0.971 | -0.62 ± 0.31 | saves less than 3% |
| P09 | `msc1` | 1.000 ± 0.004 | 0.998 | -0.23 ± 0.32 | no saving |
| P09 | `msc2` | 0.999 ± 0.003 | 1.003 | -0.10 ± 0.30 | no saving |
| P16 | `floor1` | 1.006 ± 0.004 | 0.989 | +0.35 ± 0.30 | no saving |
| P16 | `floor2` | 0.989 ± 0.003 | 0.976 | +0.08 ± 0.29 | saves less than 3% |
| P16, added later | `born1` | 0.978 ± 0.003 | 0.952 | +0.05 ± 0.32 | saves less than 3% |
| P16, added later | `born2` | 0.949 ± 0.004 | 0.901 | +0.07 ± 0.30 | gate: no quantity fails, most are unresolved; fails on HCal endcap cells, mostly through cells below the digitisation threshold ([gate run](#result-of-the-gate-run)) |
| P16 with P08, added later | `born2_cut2` | 0.930 ± 0.003 | 0.864 | -0.47 ± 0.29 | fails with 10,240 events |
| all | `strong` | 0.797 ± 0.003 | 0.687 | -5.95 ± 0.30 | fails |

Every row has 256 golden events, against a reference on the same node (jobs 62961587 and 62962861). The arms are explained below. The ratios are CPU time of the event loop in one-thread
processes, so they aren't yet a saving in node time.

- The most we saw is 20%, with `strong`, at a cost of 6% of the sampled energy.
- The largest single saving comes from cuts on the photon processes. We think the lost energy is that of electrons made in a plate that would have reached the silicon, but no run isolates this.
- The step limit of multiple scattering gave no saving, in arms that also changed the model above 100 MeV (see the settings below). With range factor 0.2 it limits 10,800 steps per event in the steel plates instead of 30,700, so it did act. But these are 1% of the electron steps.
- `split`, the test with the values of today, is bit-identical on the 256 events, at a CPU ratio of 1.000 ± 0.001.
- `own_msc` has a CPU ratio of 1.003 ± 0.003 and no shift beyond three errors.

### Result of the gate run

We ran the 80-run gate on `born2`, with the [plan](#the-gate-run-of-the-drop-limit) committed before. It has 102,400 paired events (jobs 62972480 and 62988859).

| Check | Outcome |
|---|---|
| Gate, 66 quantities after the chain, limit 0.1% | 16 pass, 0 fail, 50 unresolved |
| Energy above the digitisation threshold in 20 groups of layers | no group fails |
| Cells of low energy in layer 1 | the HCal endcap fails |
| Number of HCal endcap cells in the Geant4 output | fails |
| HCal cells and energy above the threshold at pileup 200 | no quantity fails at 8,000 crossings, a small loss in the endcap is possible |

Both failures come mostly from cells below the digitisation threshold of 250 keV. Of the 11.4 cells per event that the endcap loses, 9.8 are below it. Whether their loss is acceptable is the PI's decision.

#### The gate

Unresolved isn't agreement. Only 24 of the 66 quantities have an error small enough to pass at all. The shift with the most errors is the energy of particle-flow photons, +0.17 ± 0.07%. One
shift of 2.6 errors among 66 quantities is not unusual.

The test sample also has the 25.5 ns limit and the slab walk, so the gate measures the three changes together. A comparison that was not in the plan uses the earlier sample with the time limit alone as the reference, so the walk and `born2` remain. The count is the same, and the largest shift is 2.2 errors.

#### Layers of the calorimeters

The energy above the threshold has errors from 0.05% to 0.59% per group, as expected. The largest shift is -0.38 ± 0.15%, in layers 21 and up of the HCal endcap. So this check can't show agreement to 0.1%.

Two quantities of the HCal endcap are outside 0.1% by four errors:

| HCal endcap | Shift in % |
|---|---|
| all cells in the Geant4 output | -0.28 ± 0.04 |
| cells of layer 1 below twice the threshold | -0.37 ± 0.07 |

The second one was committed for the drop arms before their physics screen, so `born2` fails that rule. It fails narrowly: the shift minus four errors is 0.101%. The same quantity in the HCal barrel is just inside, with 0.095%. The first one is also outside the three-error rule of the screen, which it had not failed with 30,720 events.

We then split the cells of layer 1 at the threshold. This split was made after seeing the result. Below the threshold the shift is -0.49 ± 0.07%. Between one and two thresholds it is +0.02 ± 0.09%.

#### Below the threshold

This loss was found after seeing the data of the screen. It is reported next to the verdict and isn't part of it. The lost energy is given as a share of all sampled energy in that calorimeter.

| HCal, shift in % | Cells below | Their energy | Lost cells per event | Lost energy, share in % | Cells above |
|---|---|---|---|---|---|
| barrel | -0.36 ± 0.06 | -0.50 ± 0.06 | 2.3 | 0.019 | +0.09 ± 0.06 |
| endcap | -0.60 ± 0.04 | -0.82 ± 0.04 | 9.8 | 0.022 | -0.07 ± 0.04 |

In the ECal we see no such loss beyond two and a half errors.

#### Gate sample at pileup 200

The control passed first: the reference against itself, with other random numbers, over 1,000 crossings (job 62968594). Its largest shift in errors is the endcap energy, -0.104 ± 0.066%. The large shift of the 49 crossings did not come back.
Nothing failed in the first look, so we went on to the second one (jobs 62979054 and 62999525).

| HCal above the threshold, shift in % | Control, 1,000 | `born2`, 4,000 | `born2`, 8,000 |
|---|---|---|---|
| cells, barrel | +0.025 ± 0.138 | +0.044 ± 0.069 | -0.007 ± 0.050 |
| energy, barrel | -0.086 ± 0.177 | +0.093 ± 0.090 | +0.055 ± 0.065 |
| cells, endcap | +0.003 ± 0.050 | -0.051 ± 0.024 | -0.050 ± 0.017 |
| energy, endcap | -0.104 ± 0.066 | -0.069 ± 0.032 | -0.056 ± 0.023 |

- No quantity fails. Not failing isn't a pass.
- A small real loss in the endcap is possible. The cells are 2.9 errors below zero and the energy 2.4 errors. The two share the same cells, so they are not independent, and the 8,000 crossings contain the first 4,000.
- An interval of two errors was not in the plan. With it the endcap cells stay inside 0.1%. The endcap energy reaches just beyond it, to -0.102%. The barrel errors are larger: the cells reach -0.107% and the energy +0.185%.
- For the barrel energy the events are too few to test 0.1%. That would need about 41,000 crossings.

Below the threshold the loss remains with pileup. It was not part of the rule.

| HCal below the threshold, 8,000 crossings, shift in % | Cells | Their energy | Lost cells per crossing |
|---|---|---|---|
| barrel | -0.46 ± 0.05 | -0.58 ± 0.05 | 19 |
| endcap | -0.45 ± 0.02 | -0.62 ± 0.02 | 121 |

#### Limits of this run

- Both samples use `--keep-rule`: particles that stock Geant4 records only for a hit past the window are removed from the reference as well. Their loss was accepted in [decision 0011](../decisions/0011-late-track-limit.md).
- The time limit is used without `--late-finish hit`, which decision 0011 asks for in new productions. `born2` together with that rule has no gate.
- In the pileup comparison the signal has the stock reference, so its part holds all three changes. The pileup events have the limit and the slab walk on both sides.
- One batch of six runs stopped when a container could not start, because of a file system error. We repeated the whole batch. An earlier attempt at the gate (job 62968557) declared the wrong truth rule in its setup, and its check stopped it before any comparison.

The gate, the control, the pools and the comparisons took 46 node-hours, including 2.2 for the failed and cancelled tasks (from `sacct`, jobs in `results/em-settings-2026-12-10/gate_born2/jobs.txt`).

### Physics screen

Shifts in %, jobs 62964074 and 62964849. The look at 20,480 events is in the results and did not fail either.

| Quantity | `born2_cut2`, 10,240 events | `born2`, 10,240 events | `born2`, 30,720 events |
|---|---|---|---|
| energy | -0.71 ± 0.05 | +0.043 ± 0.051 | +0.006 ± 0.029 |
| energy ECalBarrel | -0.71 ± 0.10 | -0.192 ± 0.106 | -0.081 ± 0.062 |
| energy ECalEndcap | -1.05 ± 0.17 | +0.194 ± 0.177 | +0.108 ± 0.099 |
| energy HCalBarrel | -0.89 ± 0.28 | +0.402 ± 0.289 | +0.079 ± 0.168 |
| energy HCalEndcap | +0.04 ± 0.19 | +0.074 ± 0.194 | -0.057 ± 0.110 |
| cells | -0.35 ± 0.06 | +0.028 ± 0.064 | -0.008 ± 0.037 |
| cells ECalBarrel | -0.20 ± 0.09 | -0.116 ± 0.092 | -0.057 ± 0.054 |
| cells ECalEndcap | -0.41 ± 0.14 | +0.175 ± 0.135 | +0.118 ± 0.078 |
| cells HCalBarrel | -0.93 ± 0.19 | +0.093 ± 0.192 | -0.118 ± 0.111 |
| cells HCalEndcap | -0.48 ± 0.12 | -0.033 ± 0.123 | -0.286 ± 0.071 |
| energy per cell | -0.37 ± 0.04 | +0.015 ± 0.042 | +0.015 ± 0.024 |
| HCal share | +0.55 ± 0.19 | +0.105 ± 0.195 | -0.033 ± 0.111 |
| tracker hits | -0.01 ± 0.11 | -0.037 ± 0.112 | -0.115 ± 0.065 |
| particles | -0.12 ± 0.14 | +0.069 ± 0.143 | +0.031 ± 0.081 |

`born2_cut2` fails: the energy sum is off by seven times the limit, at 14 errors. We stopped it after the first look.

`born2` has not failed the rule after the last look, in this list or in the layers we could test. That isn't a pass: the energy sum agrees with today's with an error of 0.03%, but single calorimeters are less precise than the limit.

The open point is the HCal. Its endcap has 0.29% fewer cells, just inside the rule (0.1% plus three errors). We then split the cells at the digitisation threshold of 250 keV:

| Cells, `born2`, 30,720 events, shift in % | below the threshold | above the threshold |
|---|---|---|
| HCal barrel | -0.38 ± 0.11 | +0.08 ± 0.12 |
| HCal endcap | -0.62 ± 0.07 | -0.06 ± 0.08 |

- The loss in the endcap is real, and clearly outside 0.1%. About 40% of the HCal cells in the Geant4 output are below the threshold.
- We added this split after we had seen the data, so it isn't part of the stop rule. If cells below the threshold have to be kept to 0.1%, `born2` fails.
- Above the threshold we see no shift, at an error of 0.1%. The published cells have passed the digitisation, and the 80-run gate counts those. It would not show the loss below the threshold.

One committed quantity is missing: the energy above the threshold in each group of layers. The tables hold the energy of all cells per group, and the energy above the threshold only per calorimeter, where `born2` has no
shift beyond two errors. The Geant4 files were on the nodes and are gone, so we measured it in the [gate run](#result-of-the-gate-run). Below the threshold lies 0.3% of the energy in the ECal and about 3% in the HCal.

The 80-run gate was run as a measurement ([plan](#the-gate-run-of-the-drop-limit), [result](#result-of-the-gate-run)). Whether the loss below the threshold is acceptable is decided separately.

In the single particles the response of `born2` agrees with today's within two and a half errors at all eight points. The widths agree within two errors.

### Could a new calibration repair the cuts on photon processes?

`apply` stays failed under decision 0003. This section is information for the PI, since it has the largest saving. We took one scale factor per calorimeter and looked at what is left. Single particles
show it best: 8,000 per point, summed over both calorimeters with one fixed weight for the HCal (job 62963177).

| Particle | Shift in the barrel, % | after the factors from ttbar, % | Shift in the endcap, % | after the factors from ttbar, % |
|---|---|---|---|---|
| e-, 5 GeV | -2.96 ± 0.10 | -0.97 ± 0.10 | -2.75 ± 0.11 | -1.56 ± 0.12 |
| e-, 50 GeV | -2.73 ± 0.04 | -0.74 ± 0.04 | -2.76 ± 0.04 | -1.58 ± 0.04 |
| pi+, 10 GeV | -1.04 ± 0.29 | +0.76 ± 0.29 | -0.74 ± 0.31 | +0.23 ± 0.31 |
| pi+, 50 GeV | -0.98 ± 0.13 | +0.76 ± 0.13 | -0.90 ± 0.14 | +0.02 ± 0.14 |

- Electrons lose almost three times as much as pions. So a factor taken from ttbar events is a compromise. In the barrel it fits neither, in the endcap only the pions.
- Factors set on 50 GeV electrons and pions match those two points by construction. The points at lower energy then agree within two errors, except for electrons in the barrel (-0.23 ± 0.10%).
- The cells do not come back. After the ttbar factor the ECal barrel still has 3.2 ± 0.5% fewer cells above threshold, and the energy per cell is too high by about as much. The endcap
  agrees with this.
- In layer 1 of the ECal, cells below twice the threshold drop by about 12%.
- We see no clear change of the resolution, measured as the width of the central 98% of the events. All widths agree within two errors, and those errors are 1% to 2%. A change in the tails would not show.
- The errors in the table do not include those of the factors themselves.
- The share of energy in each group of layers doesn't move beyond two errors, but with 256 events those errors are 1% to 3% in the ECal. This says little.

So a recalibrated production would keep the energy scale only with factors fitted to single particles, and would still have about 3% fewer ECal cells. Whether particle flow and the trained models
accept that was not tested.

## The plan

The rest of the page was committed before the runs it describes: the first part before any run, the drop arms after the first cost screen.

## What is set today

Read at run time from Geant4 (`--em-settings print`), not from the steering file. The detector description sets no cut for its calorimeter regions, and DDSim gives one value to all.

| Setting | Today |
|---|---|
| Range cut of e-, e+, photons and protons | 0.7 mm in every region, plates, silicon and scintillator alike |
| the same as an energy, for electrons | tungsten 1.56 MeV, steel 0.95 MeV, silicon 0.42 MeV, scintillator 0.28 MeV |
| the same as an energy, for photons | tungsten 95 keV, steel 17 keV, silicon 5.9 keV, scintillator 2.1 keV |
| Cuts applied to secondaries of photon processes | no |
| Multiple scattering of e- and e+ below 100 MeV | Urban model, step limit "use safety", range factor 0.04 |
| Energy at which a tracked electron is stopped | 1 keV |
| Step limit in silicon and scintillator | 5 mm |

So a photon that scatters or is absorbed in a plate can still make an electron of any energy, which is then tracked down to 1 keV.

## Settings under test

| Idea | Arm | Value |
|---|---|---|
| P07 | `apply` | cuts applied to the photon processes everywhere, cut as today |
| P07 | `apply_small` | the same, with a cut of 0.1 mm in all regions |
| P07 with P08 | `apply_cut1` | the same, with the cuts of `cut1` |
| P08 | `cut1` | 1 mm in the tungsten plates, 3 mm in the steel plates |
| P08 | `cut2` | 2 mm and 10 mm |
| P09 | `msc1` | range factor 0.2 in the steel plates |
| P09 | `msc2` | step limit "minimal" in the steel plates |
| P16 | `floor1` | electrons below 0.1 MeV stop in both kinds of plates and leave their energy there |
| P16 | `floor2` | below 0.3 MeV |
| all | `strong` | `apply`, `cut2`, `msc2` and `floor2` together, as the strongest combination we tried |
| test | `split` | plates in regions of their own with the values of today, must be bit-identical |
| test | `own_msc` | second Urban model for the steel plates with the values of today |

The plates are tungsten of 1.9 mm in the ECal and steel of 30 mm in the HCal. Positrons are not stopped by the floor, because they would not annihilate.
The detector description has no region for the plates alone, so `bench/plugin/src/Geant5EmSettings.cpp` makes one for each kind.

The arms with a model of their own (`msc1`, `msc2`, `own_msc`, `strong`) changed more than planned. The second Urban model was meant for energies below 100 MeV. A check added later shows that Geant4 also uses it above
100 MeV in the steel plates, in place of the WentzelVI model. That probably explains why `own_msc` is not bit-identical. We did not repeat these arms with a corrected model.

## Criteria

1. Cost. 256 golden events per arm, four arms side by side on one node, one of them always the reference, 32 one-thread processes each. All arms have the 25.5 ns limit,
   the 25 ns readout window, the slab walk, the lean electron loop and the zero-field driver. The figure is the CPU time of the event loops as a ratio of sums. Step counts come from a
   second pass with 128 of these events. An arm that saves less than 3% stops here.
2. Physics. Each remaining arm is compared with the reference on paired events, quantities in this order:
    - sampled energy in each of the four calorimeter collections, and their sum
    - number of cells, and energy per cell
    - HCal share of the sampled energy
    - hits in the tracker and particles in the truth record
3. Stop rule. A setting fails as soon as one quantity has a shift of more than 0.1% by at least three standard errors, that is |shift| - 3 x error > 0.1%. The rule also holds
   for the 256 events of the cost screen.
4. Only a setting that has not failed after the last look goes to the 80-run gate. Not failing here is not a pass.

## Added after the cost screen

Committed on 2026-12-10 after job 62961587 and before the runs of these arms. The criteria are the same.

`floor1` and `floor2` use the energy limit of Geant4, which needs one step to stop an electron: 511,000 such steps per event at 0.3 MeV. We think they measure
this implementation more than the setting. Three arms therefore apply the limit when a secondary electron is made, at no step. Electrons that slow down below the limit are tracked to the end as today.

| Idea | Arm | Value |
|---|---|---|
| P16 | `born1` | secondary electrons made in a plate below 0.1 MeV are not tracked |
| P16 | `born2` | below 0.3 MeV |
| P16 with P08 | `born2_cut2` | `born2` with the cuts of `cut2` |

What happens to a dropped electron:

- Its energy. Geant4 removes the track before its first step, and no code records its energy. With the energy limit of Geant4 the energy is deposited in the plate. The output is the
  same in both cases, because the plates are not read out: what is deposited there is not written today either. A sum over all deposits that includes the plates would be too low.
- The signal it would have made. An electron made close to the surface of a plate can leave it and reach the silicon or the scintillator. That part is lost. It is the main risk of this setting.
- Bremsstrahlung. A dropped electron radiates no photons, and none are added in their place.
- Positrons are never dropped, at any energy. They are tracked until they annihilate, and the two photons are made as today.
- Primary particles are never dropped, nor are electrons made in any other material.

More quantities for the drop arms, committed before their physics run, per calorimeter:

- energy and cells above the digitisation threshold, in five groups of layers that start with layer 1 alone. A plate lies in front of every sensitive layer, so each layer is next to one.
  The threshold is 50 keV in the ECal and 250 keV in the HCal.
- cells of low energy in layer 1, below twice the threshold, and their energy. This is where electrons scattered back from the next plate would be seen.

These are about 50 more numbers per arm. With three errors one of them would often fail by chance, so for them the stop rule asks for four errors. The rule for the first list stays.

## The gate run of the drop limit

Committed on 2026-12-10, before any event of this section was simulated with `born2`. The 80-run gate is run as a measurement. Nothing is switched on, whatever it shows. Decision 0003 asks about
quantities after the chain, so the loss of cells below the digitisation threshold does not stop the gate. Whether that loss is acceptable is the PI's decision.

### Two checks of the code before it

| Question | Check | Result |
|---|---|---|
| Do the plate regions lose a setting of the regions they come from? | the plugin now stops if a source region has limits, a field, fast simulation, a stepping action or cuts of its own, and checks all 168 plates on every thread | no such setting today, all plates in place (job 62966758) |
| Is the scattering model in effect on the worker threads? | every thread prints the model that Geant4 selects in each calorimeter material and its parameters | the same on all 16 threads, in the reference and in `born2`; the control `msc2` differs in the steel only, and showed a fault of the P09 arms |
| Does a worker drop the same electrons as a one-thread run? | 32 events with the same random numbers per event, with 1 and with 16 threads, all fields compared | bit-identical, and as many electrons dropped, 14.6 million |

With 16 threads the plate regions alone also give the same bits as the reference, and so do the lean electron loop and the zero-field driver with `born2`. The gate leaves those two
out. On these 32 events that makes no difference.

DD4hep also attaches an information object to every region. The plate regions don't have it. Its class is private to one file of DD4hep, which never reads it.

### What is measured

1. The gate: 80 runs with the quantities and the rule of the [physics gate](physics_gate.md), and the 25 ns window on both sides. The reference is the stock one.
2. The committed check that was missing: energy above the digitisation threshold in five groups of layers, on the same 102,400 pairs. It keeps its stop rule: a shift that lies outside 0.1% by four errors fails.
3. The loss below the threshold, as a number of cells and as energy. This was found after seeing the data. It is reported next to the verdict and is not part of it.
4. HCal cells at pileup 200.

The expected errors of the layer check, from the spread seen in the physics screen:

| Energy in the group of layers, expected error in % | ECal barrel | ECal endcap | HCal barrel | HCal endcap |
|---|---|---|---|---|
| layer 1 | 0.08 | 0.12 | 0.13 | 0.13 |
| layers 2 to 5 | 0.06 | 0.07 | 0.12 | 0.11 |
| layers 6 to 10 | 0.05 | 0.07 | 0.17 | 0.13 |
| layers 11 to 20 | 0.06 | 0.07 | 0.27 | 0.14 |
| layers 21 and up | 0.08 | 0.10 | 0.58 | 0.15 |

So a shift of 0.3% to 0.7% would show in most groups, and 2.4% in the last one of the HCal barrel. It can't show agreement to 0.1% in any of them.

### Pileup 200

With pileup the small deposits of several collisions add up in one cell before the threshold is applied. A lost deposit can then also move a cell from above the threshold to below it. `bench/pileup_overlay.py` builds the crossings from
single collisions: one ttbar event and a Poisson number of minimum-bias events with mean 200, deposits summed per cell, then the threshold of 250 keV.

- Both sides get the same events in every crossing, with the same vertices, and no event is used twice. So the crossings are independent and the error comes from their paired differences.
- `born2` is used for the signal and for the pileup.
- The quantities are cells and energy above the threshold, for barrel and endcap. They use the 0.1% rule at three errors. Below the threshold both are reported only.
- The digitiser's own 10 ns window, its smearing and noise are left out.

We measured the noise with the reference against itself with other random numbers, 49 crossings, without any `born2` event. Expected errors with all signal events of the gate:

| HCal quantity above the threshold | 4,000 crossings | 8,000 crossings | Crossings for an error of 0.033% |
|---|---|---|---|
| cells, endcap | 0.022% | 0.016% | 1,800 |
| energy, endcap | 0.033% | 0.023% | 4,000 |
| cells, barrel | 0.067% | 0.048% | 18,000 |
| energy, barrel | 0.093% | 0.067% | 41,000 |

We run 4,000 crossings, look, and go on to 8,000 if nothing has failed. That is 1.6 million pileup events per side. A quantity fails if it lies outside 0.1% by three errors. At 8,000 crossings that needs a shift of:

| HCal quantity above the threshold | Told apart from zero, three errors | Fails, 0.1% plus three errors |
|---|---|---|
| cells, endcap | 0.05% | 0.15% |
| energy, endcap | 0.07% | 0.17% |
| cells, barrel | 0.14% | 0.24% |
| energy, barrel | 0.20% | 0.30% |

So in the barrel a shift of 0.1% can stay unseen. That is a limit of the result. The sample of 10 million pileup events would allow 0.1% for the barrel too, for about 120 node-hours. With four quantities and two
looks there are several chances to fail by accident, and we did not calibrate the combined rate.

In the 49 crossings the reference against itself differs by 2.9 errors for the barrel cells, where the true shift is zero. It may be chance. So there is a control: for 1,000 crossings, the reference is compared with the reference
simulated again with other random numbers, on the same generated events. `born2` is not in it, and its true shift is zero. If one of the four quantities of this control is beyond three errors, the comparison is not used until the reason is found.

## Tuning of the drop limit

Committed on 2026-12-11, before the samples of this section were run. Daniel Murnane (PI) accepted the loss of `born2` and asked to reduce it as far as possible. We choose a setting here, and then test that one setting in one full gate.

### How the loss is measured

A dropped electron takes away its own deposits and those of everything it would have made. The other tracks keep their distribution. So an ordinary run can tell what a rule would remove, and the comparison doesn't need two runs with
different random numbers.

The plugin marks every secondary electron below 3 MeV that is made in a plate, and all its descendants (`--drop-census`, `bench/plugin/src/Geant5DropCensus.cpp`). At the end of each event it writes the cells with their energy, and how much of it belongs to which marked electron.
`bench/drop_census.py` applies a rule to these electrons and counts the cells that are left. One sample serves for all rules. The census leaves the output bit-identical on two events.

We check the method against the gate: it has to give the losses of `born2` that the 102,400 pairs showed, within their errors.

### Rules under test

| Arm | ECal plates | HCal plates |
|---|---|---|
| `all03` | below 0.3 MeV, as `born2` | below 0.3 MeV |
| `ecal03` | below 0.3 MeV | nothing dropped |
| `ecal03_h01` | below 0.3 MeV | below 0.1 MeV |
| `safe03` | below 0.3 MeV and only if its range is shorter than the distance to the surface of its plate | the same |
| `safe1` | the same below 1 MeV | the same |
| `safe3` | the same below 3 MeV | the same |
| `ecal_safe1` | below 1 MeV, only with the same condition on the range | nothing dropped |
| `ecal03_h_safe1` | below 0.3 MeV | below 1 MeV, only with the same condition on the range |
| `ecal_safe3_h_safe03` | below 3 MeV, only with the same condition on the range | below 0.3 MeV, only with the same condition on the range |

The condition on the range: it has to be shorter than the distance to the nearest face of the plate. The range is the one of the Geant4 tables, from the mean energy loss. A single electron can go further than that, and photons that it would have radiated can get out. Both are part of the measured loss.

### Selection rule

1. The loss of an arm is the largest shift, in either direction, among 16 numbers: cells and energy, above and below the digitisation threshold, in each of the four calorimeters. It comes from the census.
2. The saving is the CPU time of the event loop against a reference that runs on the same node at the same time.
3. Only arms that save at least 3.5% are eligible. This is about two thirds of the 5.1% of `born2`.
4. Of these, the arm with the smallest loss is chosen. Losses that differ by less than 0.005 percentage points count as equal, and then the larger saving decides.
5. If no arm saves 3.5%, nothing is chosen and the result goes back to the PI.

We added this on 2026-12-11, after the first timing on run 1184. Two arms, `safe03` and `ecal03_h01`, are too close to the limit to be judged by one run. We measure both again on runs 1185 and 1186, together with `all03`, with
the arms on other cores of the node. The mean of the three runs, with equal weights, is then the saving in point 3. Nothing else in the rule changes, and the result of the repeat counts whichever way it goes.

**Change on 2026-12-11, after the first timing was seen and before the two repeats were read.** The limit in point 3 is now 3.0% instead of 3.5%. This was decided by the project lead. The PI wasn't asked. The 3.5% was the project lead's own suggestion, and it has no basis in the
physics or in the computing budget. The PI asked for the smallest possible impact, and 0.1 or 0.2% of CPU time doesn't justify an arm with four times the loss. Point 5 also uses 3.0%. Run 1184 was used for the first look, so we quote two savings for the chosen arm: the mean of the three runs, and the mean of the two repeats alone.

The events are runs 1180 to 1187 of the same generator production. None of them is in the 80 gate runs, so the choice does not bias the final gate. The golden events are not used, because they are the first 1,024 events of gate run 1000.

### Pileup 200 with marked events

The errors of the pileup comparison for `born2` start at 0.017%, so it can't show a loss of about 0.03%. The census can. We simulate 40,000 minimum-bias events with the marks, from files 165 to 168, which weren't used before. With ttbar events of run 1180 they give about 200 crossings.
Each crossing is evaluated with and without the marked deposits: the energies of a cell are summed over all collisions, and then the thresholds are applied (`drop_census.py pileup`). Both sides are the same simulated events, so there is no noise from a second simulation.

Committed on 2026-12-11, before any marked minimum-bias event was made:

1. For the chosen arm, cells and energy above the threshold are tested in all four calorimeters. A quantity fails if its loss is larger than 0.1% by three errors. The numbers below the threshold are reported.
2. The method has to give the result of `born2` at 8,000 crossings for the rule `all03`, within three combined errors, for the eight HCal numbers that were measured there.

What this can't show:

- The random sequence after a dropped electron is another one in a real run. The marks don't change it.
- Anything outside the calorimeters. The 80-run gate covers these two points at pileup 0.
- The 10 ns window of the digitiser, its smearing and its noise, which are left out as before.

### Samples

All arms have the official options, including `--late-finish hit`. Before this was committed we had seen the census of two events, in a test of the code. In those two events most of the lost HCal energy came from electrons made closer to the surface than half their range.

### Result of the tuning

The rule gives `safe03`: an electron below 0.3 MeV is dropped only if its range is shorter than the distance to the surface of its plate. It saves 3.64 ± 0.11% of the CPU time, as the mean of three runs. The two repeats alone give 3.60 ± 0.12%. It would also have passed the first limit of 3.5%.

| Arm | Loss: largest of the 16 shifts | Where | CPU time saved, run 1184 | Mean of three runs | Eligible |
|---|---|---|---|---|---|
| **`safe03`** | 0.029% | ECal endcap, cells below | 3.73 ± 0.24% | 3.64 ± 0.11% | yes, chosen |
| `ecal03` | 0.066% | ECal endcap, cells below | 3.06 ± 0.18% | | yes |
| `ecal03_h01` | 0.111% | HCal endcap, cells below | 3.51 ± 0.19% | 3.56 ± 0.11% | yes |
| `ecal03_h_safe1` | 0.144% | HCal endcap, cells below | 4.83 ± 0.22% | | yes |
| `ecal_safe1` | 0.275% | ECal endcap, cells below | 2.06 ± 0.21% | | no |
| `safe1` | 0.279% | ECal endcap, cells below | 5.16 ± 0.23% | | yes |
| `ecal_safe3_h_safe03` | 0.423% | ECal endcap, energy below | 4.50 ± 0.19% | | yes |
| `safe3` | 0.780% | HCal endcap, cells below | 5.83 ± 0.26% | | yes |
| `all03`, as `born2` | 0.788% | HCal endcap, energy below | 5.07 ± 0.22% | 5.01 ± 0.12% | yes |

"Below" means below the digitisation threshold. The losses come from 5,120 ttbar events of runs 1180 to 1183 (job 63011701). Their statistical errors are 0.006% or less. The times are from 32 pairs of processes per run. The jobs are in `results/em-tuning-2026-12-11/jobs.txt`.
They are CPU time of one-thread processes, and not node time.

| Lost cells per ttbar event | ECal barrel | ECal endcap | HCal barrel | HCal endcap |
|---|---|---|---|---|
| `all03`, all cells | 1.07 | 1.54 | 3.28 | 10.40 |
| `safe03`, all cells | 0.51 | 0.54 | 0.11 | 0.36 |
| `all03`, above the threshold | 0.34 | 0.63 | 0.20 | 0.77 |
| `safe03`, above the threshold | 0.14 | 0.15 | less than 0.001 | 0.003 |

#### Where the saving comes from

| Electrons dropped by `all03` in the plates of | Share of the tracking time in the census run | Scaled to the measured saving |
|---|---|---|
| ECal barrel | 2.3% | 1.3% |
| ECal endcap | 2.6% | 1.5% |
| HCal barrel | 0.7% | 0.4% |
| HCal endcap | 2.9% | 1.7% |
| all | 8.5% | 5.0% |

The share of the tracking time is larger than the saving. One reason is that the census reads a clock for every track. So the split is approximate. The timing agrees with it: `ecal03`, which drops nothing in the HCal, keeps 3.1% of the 5.0%.

#### Where the loss comes from

- For `all03`, 99% of the lost HCal energy belongs to electrons that were made closer to the surface than half their range.
- Nearly all of these electrons come from Compton scattering and the photoelectric effect.
- About 90% of the lost HCal energy is from electrons between 0.1 and 0.3 MeV.
- The loss is largest in the first layers. In the HCal endcap 0.69 cells per event are missing in the first layer and 0.12 in the last one.

With `safe03` few of the dropped electrons could have reached the surface. We think that most of what is left comes from photons that they would have radiated, but the census doesn't separate the two. This rest is larger in the ECal than in the HCal.
The same rule with a higher limit saves more CPU time, but the loss in the ECal grows. It is 0.28% at 1 MeV.

#### Check against the gate

The census has to give the losses that the gate of `born2` measured with 102,400 pairs:

| Shift in % | Census, `all03` | Gate, `born2` |
|---|---|---|
| HCal endcap, all cells | -0.256 | -0.284 ± 0.039 |
| HCal endcap, layer 1 below twice the threshold | -0.455 | -0.366 ± 0.066 |
| HCal endcap, cells below | -0.584 | -0.60 ± 0.04 |
| HCal endcap, energy below | -0.788 | -0.82 ± 0.04 |
| HCal barrel, cells below | -0.489 | -0.36 ± 0.06 |
| HCal barrel, energy below | -0.634 | -0.50 ± 0.06 |

They agree within 2.3 errors. The two largest differences are in the HCal barrel and concern the same cells.

#### The chosen setting at pileup 200

196 crossings from 39,386 marked minimum-bias events (job 63013039) and ttbar events of run 1180. Both committed conditions are met: no quantity fails, and the method gives the result of `born2`.

| Loss with `safe03`, shift in % | Cells above the threshold | Energy above | Cells below | Their energy |
|---|---|---|---|---|
| ECal barrel | -0.0009 | -0.0002 | -0.025 | -0.021 |
| ECal endcap | -0.0008 | -0.0002 | -0.024 | -0.022 |
| HCal barrel | 0.0000 | less than 0.0001 | -0.016 | -0.003 |
| HCal endcap | -0.0001 | -0.0002 | -0.015 | -0.003 |

The statistical errors are at most 0.0015%. They are so small because both sides are the same simulated events. A crossing loses 4 HCal endcap cells with `safe03`, and 139 with `all03`.

| HCal at pileup 200, shift in % | Marked events, `all03`, 196 crossings | Two simulations, `born2`, 8,000 crossings |
|---|---|---|
| barrel, cells above | -0.020 ± 0.001 | -0.007 ± 0.050 |
| barrel, energy above | -0.008 ± 0.001 | +0.055 ± 0.065 |
| barrel, cells below | -0.482 ± 0.009 | -0.463 ± 0.046 |
| barrel, their energy | -0.602 ± 0.012 | -0.582 ± 0.049 |
| endcap, cells above | -0.034 ± 0.001 | -0.050 ± 0.017 |
| endcap, energy above | -0.035 ± 0.001 | -0.056 ± 0.023 |
| endcap, cells below | -0.429 ± 0.003 | -0.446 ± 0.019 |
| endcap, their energy | -0.597 ± 0.005 | -0.621 ± 0.020 |

So the possible loss of `born2` above the threshold in the endcap, which the two simulations couldn't establish, is there in the marked events: about 0.03%. With `safe03` it is 0.0002% or less. The limits of this method are those of its [plan](#pileup-200-with-marked-events).

### Final gate of the chosen setting

Committed on 2026-12-11, before any result of this gate was seen. There are two new samples of 80 runs, with 102,400 events each. Both have all official options: the 25.5 ns limit with `--late-finish hit`, the 25 ns window, the slab walk, the lean step of electrons and positrons and the zero-field driver.
One of them also has `safe03`.

| Comparison | What it tests | Role |
|---|---|---|
| with `safe03` against the same options without it | the drop alone | decides |
| with `safe03` against stock Geant4 with the window | all shortcuts together, as in the gate of `born2` | decides |
| without `safe03` against stock Geant4 with the window | the official options alone | shows where a failure comes from |

1. The 66 quantities after the chain use the 0.1% rule of decision [0003](../decisions/0003-shortcut-tier.md).
2. The checks of the `born2` gate are repeated: energy above the threshold in 20 groups of layers, cells of low energy in layer 1, and the number of cells. A shift outside 0.1% by four errors fails.
3. If nothing fails in the two deciding comparisons, the option can be switched on after the result has been reported. If a quantity fails, the result goes back to the PI. The PI's acceptance covers only the two HCal endcap numbers, up to -0.28% of all cells and -0.37% of the weak cells in layer 1.

The two deciding comparisons share the sample with `safe03`, and the last two share the stock sample. So they aren't independent.

Expected power, from the errors of the `born2` gate with the same number of pairs:

| Two standard errors | Quantities | Examples |
|---|---|---|
| below 0.05% | 12 | tracks, all cells, total calorimeter energy, hits per track |
| 0.05% to 0.1% | 12 | tracker hits, particles, particle-flow energy |
| 0.1% to 0.2% | 35 | hits and energy of single detectors |
| 0.2% to 0.32% | 7 | mean residuals of the track parameters |

Only the first 24 can pass at all. For the other 42 the gate can only find a failure. The gate can't see the loss that the census gives for `safe03`: 0.009% of the HCal endcap cells, with an error of 0.039%. It tests what the census can't see, which is an error in the code and everything that follows from the changed random sequence.

#### A check that was changed after the runs

All 160 simulations of the gate (job 63015064) ended well. Then 12 of the 28 batches stopped in `options_active.py`, which looks for runs where an option didn't reach Geant4. One of its conditions was wrong for the official options.

- The condition: the share of late hits had to be less than a thousandth of the share in stock Geant4. It dates from gates without `--late-finish hit`, where each track stops at the limit.
- With `--late-finish hit` a late track may complete a hit, so some late hits are intended. On average there are 19 in the 64 events that are looked at with the drop, and 18 without it. The same events of stock Geant4 have at least 31,933.
- 16 runs were over the old limit, 7 with the drop and 9 without it. No other condition failed in any of them.

The new condition follows from the rule. A late hit needs a track that completes one, and the log of each run has the number of these tracks, about 2,400 in 1,280 events. Only one twentieth of the events is checked, so the late hits in them may not exceed one twentieth of these tracks, about 120. This assumes at most one late hit per such track. The limit also has to be
in the log of each thread, which wasn't checked before. If one thread had no limit, the run would now fail.

The new condition has a weakness. It compares the late hits of 64 events with the average of the whole run, so a few late hits with another cause can stay below the limit.

Three things about this change have to be known:

- It was made on 2026-12-11 after the runs, and the numbers of late hits had been seen. The largest is 110, in a run where the new condition allows 123. The next one is 69.
- No quantity of the gate had been compared when it was committed. Only in the test of the scripts had we looked at one number, the mean number of tracker hits of run 1000 against stock.
- The failed batches stay in the comparison. They were selected by their late hits, so leaving them out would bias it.

The 12 batches stopped before the later steps. Their tables were only in the memory of the node and are gone. Kept are the logs, the summaries of all events, and the counts of events at the window and in Pandora. From now on a failed check only marks the batch, and the later steps still run.

### Result of the final gate

**No quantity fails in any of the three comparisons, neither in the 66 quantities nor in the layers.** So `safe03` meets the committed condition for new productions. Each comparison has 102,400 pairs of events from 80 runs.

| Comparison | 66 quantities: pass | Fail | Unresolved | Largest shift in units of its error |
|---|---|---|---|---|
| with `safe03` against the same options without it | 18 | 0 | 48 | 1.8 |
| with `safe03` against stock Geant4 with the window | 18 | 0 | 48 | 1.8, cells of one calorimeter part, -0.054 ± 0.029% |
| without `safe03` against stock Geant4 with the window | 21 | 0 | 45 | 2.4, mean polar-angle residual, +0.261 ± 0.110% |

"Pass" means that the whole interval of two errors lies within 0.1%. The 18 that pass are the same in the first two comparisons. They are numbers of tracks, hits, cells, clusters and particle-flow objects, and the total calorimeter energy. For the other 48 a shift of more than 0.1% isn't excluded.
The widest interval in the first comparison reaches 0.56%, for the mean residual of the track curvature.

#### Layers and weak cells

The energy above the digitisation threshold in 20 groups of layers, before digitisation:

| Comparison | Groups that fail | Largest shift in units of its error |
|---|---|---|
| with `safe03` against the same options without it | 0 of 20 | -0.12 ± 0.08%, ECal barrel, layers 21 and up |
| with `safe03` against stock Geant4 with the window | 0 of 20 | -0.16 ± 0.08%, ECal barrel, layer 1 |
| without `safe03` against stock Geant4 with the window | 0 of 20 | -0.19 ± 0.13%, HCal endcap, layer 1 |

The two quantities that failed for `born2` don't fail here:

| HCal endcap, shift in % | `born2` against stock | `safe03` against stock | `safe03` alone |
|---|---|---|---|
| all cells | -0.284 ± 0.039 | -0.005 ± 0.039 | -0.009 ± 0.039 |
| cells of layer 1 below twice the threshold | -0.366 ± 0.066 | +0.057 ± 0.067 | +0.055 ± 0.066 |

So the loss that the PI accepted for `born2` isn't needed for `safe03`. Below the threshold, no number of cells and no energy of a calorimeter moves by more than 2.2 errors.

#### What the gate can't show

- 48 of the 66 quantities stay unresolved. Among them are most single detectors and the mean residuals of the track parameters.
- The errors of the 20 groups of layers go from 0.05% to 0.6%. The largest is in the last layers of the HCal barrel. So the absence of a failure doesn't show agreement to 0.1% there.
- The loss of 0.029% from the marked electrons is too small for this gate. The size of the loss comes from the [marked events](#result-of-the-tuning), and the gate tests everything else.
- The gate ran at pileup 0. At pileup 200 there are only the marked events.

#### The repeated batches

The layer tables of the stopped batches were gone. We simulated these 72 runs again with the same code, build and seeds, for 4.0 node-hours (job 63021674). Before any comparison, 40 records of each repeated run were compared with those that the gate had kept. They include the numbers of dropped and
stopped tracks, the counts at the window and the event numbers. All 72 runs agree in all of them.

We added two checks of the layer tables themselves later:

- The number of cells per event follows the summaries that the gate had kept. The correlation is above 0.999 in all runs, and above 0.99 in each of the four calorimeters.
- The repeat also wrote the single cells of the HCal, with other code. Summed for every event and layer, they are equal to the layer tables in all 72 runs.

The order of the layers in the ECal isn't tested in this way, because the gate has no values per layer and only HCal cells were written. The same loop of `bench/em_layers.py` fills the tables of all four calorimeters.

The 66 quantities come from the first simulation, and 72 of the 160 layer tables from the repeat.

The outputs that were kept of all 160 runs were also checked for truncated files and missing events. There were none.

### The same events with the official build

After the gate the official build changed. It has a new compiler profile and the constant field in the solenoid, and events are handed out to the threads one at a time. All three were shown to be bit-identical without the drop. We tested them again with it, so that the gate also holds for this build.

We simulated 1,024 ttbar events of run 1187 three times on one node, with a seed per event (job 63023788). There were 16 processes with 16 threads each. This run is neither in the gate nor in the samples of the tuning. The fingerprints of all collections were compared event by event.

| With `safe03` | Events that differ from the build and code of the gate |
|---|---|
| official build with the constant field | 0 of 1,024 |
| the same with `/run/eventModulo 1` | 0 of 1,024 |

The same number of electrons was dropped in all three runs. So the result of the gate also applies to the official configuration. The plugin was compiled in the job from the official sources with the stored profile, but the compiler could not use that profile for many of its functions. A profile that is trained with this option follows.

## Events for the physics screen

The random numbers of two arms part after the first changed interaction, so the events are equal only in their generated particles. From the 80-run gate of the null field, where this is also the
case, the error on the total calorimeter energy is 0.018% with 102,400 pairs. It scales with one over the square root of the number.

| Pairs | Error on the energy sum | Smallest shift seen at three errors |
|---|---|---|
| 256 | 0.36% | 1.1% |
| 10,240 | 0.057% | 0.17% |
| 20,480 | 0.040% | 0.12% |
| 30,720 | 0.033% | 0.10% |

We take 30,720 pairs, with looks after 10,240 and 20,480. A shift of 0.1% in the sum is then seen at three errors. One ECal or HCal part alone is two to five times less precise, and the stop
rule needs a shift beyond 0.1% by three errors, so it answers a shift of about 0.2% in the sum. Smaller ones are left to the gate.

## Limits

- The energy of a cell is what Geant4 gives, before digitisation and without its time window. No track or particle-flow object was made.
- The single particles of `born2_cut2` are missing: job 62963177 reached its time limit in this last arm. All other arms are complete.
- The files of the one-thread runs hold every event twice (issue 5). We use one copy. For the tables here only the event totals of the two were compared, the script now compares every cell.
- The reference ran on the same cores of the node in every job. A fixed difference between cores would enter the cost ratios. `split` shows none at 0.1%, for the cores it had.
- The errors of the first version of this page came from a less suitable formula. They were recomputed, and no decision changed.
- Only two values of each setting were tried.

## Reproduce

| Step | Script |
|---|---|
| Arms and values | `bench/jobs/em_screen_arms.sh` |
| Cost screen, one group of four arms per node, the drop arms with `G5_SCREEN_GROUPS=4` | `bench/jobs/em_screen_node.sh`, `bench/em_screen.py report` |
| Physics screen, one or more input files per node | `bench/jobs/em_physics_node.sh`, `bench/em_screen.py physics` |
| Layers and single particles | `bench/jobs/em_layers_node.sh`, `bench/em_layers.py` |
| Recalibration | `results/em-settings-2026-12-10/layers_62963177/recalibration.py` |
| Gate run: launchers, verdict, layers, checks per batch | `results/em-settings-2026-12-10/gate_born2/` |
| Pileup 200 | `bench/jobs/em_pileup_node.sh`, `bench/pileup_overlay.py`, launchers in the same folder |
| Tuning: census, timing | `bench/jobs/em_tune_node.sh`, `bench/drop_census.py`, launcher and results in `results/em-tuning-2026-12-11/` |
| Final gate | variants `official` and `official-drop` of `bench/jobs/buildopt_variants.sh`, launcher in the same folder, verdicts in its `gate_final/` |
| Identity with the official build | `bench/jobs/drop_switch_node.sh`, records in `results/em-tuning-2026-12-11/identity_63023788/` |
| Repeat of the layer tables | `bench/jobs/gate_layers_repeat_node.sh`, `bench/gate/same_repeat.py` |

All other tables are in `results/em-settings-2026-12-10/`.
