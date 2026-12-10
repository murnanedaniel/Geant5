# Standard settings that reduce steps

WP9, measured on 2026-12-10. Electrons, positrons and photons in the calorimeters make 81% of the steps
([what is left](what_is_left.md)). Geant4 has standard settings that lower this number. They are settings of full simulation: every particle that is
tracked is still transported by Geant4, with fewer and larger steps or fewer secondaries of low energy. They change the physics, so each needs the gate of decision 0003.

Nothing on this page is switched on.

## Result

| Idea | Arm | CPU time | Steps | Energy sum, shift in % | Outcome |
|---|---|---|---|---|---|
| P07 | `apply` | 0.857 ± 0.003 | 0.772 | -1.43 ± 0.31 | fails on energy and cells |
| P07 | `apply_small` | 1.022 ± 0.004 | 0.983 | +0.58 ± 0.33 | slower |
| P07 with P08 | `apply_cut1` | 0.828 ± 0.004 | 0.740 | -2.71 ± 0.30 | fails |
| P08 | `cut1` | 0.991 ± 0.003 | 0.988 | -0.19 ± 0.29 | saves less than 3% |
| P08 | `cut2` | 0.974 ± 0.004 | 0.971 | -0.62 ± 0.31 | saves less than 3% |
| P09 | `msc1` | 1.000 ± 0.004 | 0.998 | -0.23 ± 0.32 | no saving |
| P09 | `msc2` | 0.999 ± 0.003 | 1.003 | -0.10 ± 0.30 | no saving |
| P16 | `floor1` | 1.006 ± 0.004 | 0.989 | +0.35 ± 0.30 | no saving |
| P16 | `floor2` | 0.989 ± 0.003 | 0.976 | +0.08 ± 0.29 | saves less than 3% |
| P16, added later | `born1` | 0.978 ± 0.004 | 0.952 | +0.05 ± 0.32 | saves less than 3% |
| P16, added later | `born2` | 0.949 ± 0.004 | 0.901 | +0.07 ± 0.30 | not failed with 30,720 events, goes to the gate |
| P16 with P08, added later | `born2_cut2` | 0.930 ± 0.003 | 0.864 | -0.47 ± 0.29 | fails with 10,240 events |
| all | `strong` | 0.797 ± 0.004 | 0.687 | -5.95 ± 0.35 | fails |

Every row has 256 golden events, against a reference on the same node (jobs 62961587 and 62962861). The arms are explained below. The ratios are CPU time of the event loop in one-thread
processes, so they aren't yet a saving in node time.

- The whole class can save about 20% at most with these values, and that costs 6% of the sampled energy.
- The largest single saving comes from cuts on the photon processes. It also removes real signal: electrons made in a plate that would have reached the silicon.
- The step limit of multiple scattering has nothing to give. With range factor 0.2 it limits 10,800 steps per event in the steel plates instead of 30,700, so it did act. But these are 1% of the electron steps.
- `split`, the test with the values of today, is bit-identical on the 256 events, at a CPU ratio of 1.000 ± 0.001.
- `own_msc` has a CPU ratio of 1.003 ± 0.003 and no shift beyond three errors.

### Physics screen

Shifts in %, jobs 62964074 and 62964849. The look at 20,480 events is in the results and did not fail either.

| Quantity | `born2_cut2`, 10,240 events | `born2`, 10,240 events | `born2`, 30,720 events |
|---|---|---|---|
| energy | -0.71 ± 0.05 | +0.043 ± 0.051 | +0.006 ± 0.029 |
| energy ECalBarrel | -0.71 ± 0.11 | -0.192 ± 0.106 | -0.081 ± 0.062 |
| energy ECalEndcap | -1.05 ± 0.17 | +0.194 ± 0.176 | +0.108 ± 0.099 |
| energy HCalBarrel | -0.89 ± 0.29 | +0.402 ± 0.289 | +0.079 ± 0.168 |
| energy HCalEndcap | +0.04 ± 0.19 | +0.074 ± 0.194 | -0.057 ± 0.110 |
| cells | -0.35 ± 0.06 | +0.028 ± 0.064 | -0.008 ± 0.037 |
| cells ECalBarrel | -0.20 ± 0.09 | -0.116 ± 0.093 | -0.057 ± 0.054 |
| cells ECalEndcap | -0.41 ± 0.14 | +0.175 ± 0.134 | +0.118 ± 0.078 |
| cells HCalBarrel | -0.93 ± 0.19 | +0.093 ± 0.192 | -0.118 ± 0.112 |
| cells HCalEndcap | -0.48 ± 0.12 | -0.033 ± 0.123 | -0.286 ± 0.071 |
| energy per cell | -0.37 ± 0.04 | +0.015 ± 0.042 | +0.015 ± 0.024 |
| HCal share | +0.55 ± 0.19 | +0.105 ± 0.195 | -0.033 ± 0.111 |
| tracker hits | -0.01 ± 0.11 | -0.037 ± 0.112 | -0.115 ± 0.065 |
| particles | -0.12 ± 0.14 | +0.069 ± 0.142 | +0.031 ± 0.081 |

`born2_cut2` fails: the energy sum is off by seven times the limit, at 14 errors. We stopped it after the first look.

`born2` has not failed after the last look, in this list or in the layers. That isn't a pass. The energy sum agrees with today's to 0.03%, but single calorimeters are less precise than the limit.
One number is close to a fail:

- The HCal endcap has 0.29% fewer cells, four errors from zero. The stop rule asks for a shift of 0.1% plus three errors, so it is just inside.
- We think this loss is real. Low-energy cells in layer 1 drop in both HCal parts, by 0.4% and 0.5% at three to four errors.
- The lost cells are below the digitisation threshold. Above it, the HCal endcap differs by -0.06 ± 0.08%. So the published cells should not see it, but only the gate can show that.

The errors came out a little smaller than planned (0.029% on the energy sum instead of 0.033%). `born2` goes to the 80-run gate.
In the single particles the response of `born2` agrees with today's within two and a half errors at all eight points, for 50 GeV electrons to better than 0.1%. The widths agree within two and a half
errors as well.

### Could a new calibration repair the cuts on photon processes?

`apply` stays failed under decision 0003. This section is information for the PI, since it has the largest saving. We took one scale factor per calorimeter and looked at what is left. Single particles
show it best: 8,000 per point, summed over both calorimeters with one fixed weight for the HCal (job 62963177).

| Particle | Shift in the barrel, % | after the factors from ttbar, % | Shift in the endcap, % | after the factors from ttbar, % |
|---|---|---|---|---|
| e-, 5 GeV | -2.96 ± 0.10 | -0.97 | -2.75 ± 0.10 | -1.56 |
| e-, 50 GeV | -2.73 ± 0.03 | -0.74 | -2.76 ± 0.04 | -1.58 |
| pi+, 10 GeV | -1.04 ± 0.26 | +0.76 | -0.74 ± 0.30 | +0.23 |
| pi+, 50 GeV | -0.98 ± 0.13 | +0.76 | -0.90 ± 0.14 | +0.02 |

- Electrons lose almost three times as much as pions. So a factor taken from ttbar events is a compromise. In the barrel it fits neither, in the endcap only the pions.
- Factors set on 50 GeV electrons and pions match those two points by construction. The points at lower energy then agree within two errors, except for electrons in the barrel (-0.23 ± 0.10%).
- The cells do not come back. After the ttbar factor the ECal barrel still has 3.2 ± 0.6% fewer cells above threshold, and the energy per cell is too high by about as much. The endcap
  agrees with this.
- In layer 1 of the ECal, cells below twice the threshold drop by about 12%.
- We see no clear change of the resolution. The pion widths agree within 1%. The electrons in the barrel are 2% wider, at two errors. At 50 GeV in the endcap
  they are 4% narrower, at three errors, and we have no explanation for that.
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
| all | `strong` | `apply`, `cut2`, `msc2` and `floor2` together, as the upper limit of this class |
| test | `split` | plates in regions of their own with the values of today, must be bit-identical |
| test | `own_msc` | second Urban model for the steel plates with the values of today |

The plates are tungsten of 1.9 mm in the ECal and steel of 30 mm in the HCal. Positrons are not stopped by the floor, because they would not annihilate.
The detector description has no region for the plates alone, so `bench/plugin/src/Geant5EmSettings.cpp` makes one for each kind.

`own_msc` is not bit-identical, although Geant4 prints the same parameters for both models. We did not find the reason.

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

`floor1` and `floor2` use the energy limit of Geant4, which needs one step to stop an electron: 511,000 such steps per event at 0.3 MeV. They measure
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
- The files of the one-thread runs hold every event twice (issue 5). We use one copy and check that the two agree.
- Only two values of each setting were tried.

## Reproduce

| Step | Script |
|---|---|
| Arms and values | `bench/jobs/em_screen_arms.sh` |
| Cost screen, one group of four arms per node | `bench/jobs/em_screen_node.sh`, `bench/em_screen.py report` |
| Physics screen, one or more input files per node | `bench/jobs/em_physics_node.sh`, `bench/em_screen.py physics` |
| Layers and single particles | `bench/jobs/em_layers_node.sh`, `bench/em_layers.py` |
| Recalibration | `results/em-settings-2026-12-10/layers_62963177/recalibration.py` |

All tables are in `results/em-settings-2026-12-10/`.
