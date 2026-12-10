# Standard settings that reduce steps

WP9, plan committed on 2026-12-10 before any timing or physics run. Electrons, positrons and photons in the calorimeters make 81% of the steps
(profile of WP10, branch `wp10/ranking`). Geant4 has standard settings that lower this number. They are settings of full simulation: every particle is
still transported by Geant4, with fewer and larger steps or fewer secondaries of low energy. They change the physics, so each needs the gate of decision 0003.

Nothing on this page is switched on.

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

`own_msc` is not bit-identical on two events, although Geant4 prints the same parameters for both models. We did not find the reason. `split` is.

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
