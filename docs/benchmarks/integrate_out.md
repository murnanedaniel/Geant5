# Integrating out steps in the calorimeter

WP10, measured on 2026-12-09. Two ideas to remove Geant4 steps without a change to the physics model: neutral
particles that cross the ECal slabs without a step per plane (the slab walk), and electrons that are stopped where
they cannot leave a passive layer (range rejection). We built the first. We dropped the second after a census.
Result files are in `results/integrate-out-2026-12-09/`.

## The slab walk

An ECal stave is a stack of 384 parallel slices (48 layers of 8). A photon or a neutron flies straight between
interactions, so the planes it crosses follow from its position and direction. Stock Geant4 makes one step per plane.

`G5SlabWalkPhysics` (`bench/plugin/src/Geant5SlabWalk.cpp`, option `--slab-walk gamma|neutron|both` of
`stack/ddsim_golden.py`) gives the particle a tracking manager that walks over the slices before each Geant4 step. In
each slice it calls `PostStepGetPhysicalInteractionLength` of the particle's own processes, in the order of Geant4,
with the material of the slice and the path in the slice before. The interaction-length counters and the random
draws are then those of the steps left out. A normal Geant4 step starts at the entry of the first slice in which
the particle interacts, leaves through a side, reaches the end of the stave, or passes the 25 ns limit of decision
[0010](../decisions/0010-readout-window.md). Every interaction, hit and stopped track is made by that step. No patch of
Geant4 is needed. The HCal is left out: its median photon or neutron flight crosses no plane (job 62933122).

### Random numbers at a boundary

We compared the state of the random engine before and after boundary steps that follow a boundary step
(`--range-census`, two events, every fourth track).

| Particle | Boundary steps | Steps that drew | After a process left a zero cross section |
|---|---|---|---|
| photon | 2,883,423 | 0 | 0 |
| neutron | 1,635,925 | 190,517 | 190,517 |

Neutrons draw again when a process with zero cross section in one material reaches a material where it has one. The
walk asks the processes slice by slice, so it repeats these draws in the same order. An earlier census (job 62934276) left
386 photon and 1,801 neutron draws without a reason. That was an error in the census: it compared the engine across
flights that left the calorimeter, interacted outside and came back.

### Same interactions as stock, flight by flight

In the shadow mode Geant4 runs without the walk. For each flight the walk is computed from the state of the run, the state
is restored, and the prediction is compared with what Geant4 then does. The output of this mode is bit-identical to
stock on two events. Eight events with the 25 ns limit:

| | Photons | Neutrons |
|---|---|---|
| Walks | 1,870,544 | 309,539 |
| Planes crossed | 29,451,361 | 7,623,700 |
| Another volume, or another state of the random engine, at the end of the walk | 0 | 0 |
| Interactions predicted / not in the predicted slice | 1,796,951 / 0 | 252,336 / 0 |
| Side exits predicted / not found | 3,729 / 0 | 916 / 0 |
| Largest difference of position | 3.4e-10 mm | 1.8e-10 mm |

### Whole events are not bit-identical

The walk adds one path length where Geant4 sums over steps, so positions differ by rounding, and a shower amplifies
that. In one event the draws of stock and walk agree for the first 208,835 photon points and then differ. As a control
we shifted the start of every photon and neutron in stock Geant4 by one part in 2^52: that run differs after 24,067
points. The walk therefore has to pass the statistical gate.

## Range rejection of electrons: dropped

EGSnrc can stop a charged particle and deposit its energy when its range is below the distance to the nearest region
boundary ([BEAMnrc manual](https://nrc-cnrc.github.io/EGSnrc/doc/pirs509a-beamnrc.pdf), section 6.1). The manual calls
this approximate, because bremsstrahlung is assumed not to leave the region. We counted what it would remove in the passive
layers of the ODD calorimeters, and what the stopped electrons and their secondaries deposit in sensitive layers
(job 62934276, 16 events, no time limit).

| Electrons stopped below | Share of stepping time in those steps | Sensitive calorimeter energy lost |
|---|---|---|
| 0.1 MeV | 2.7% | 0.05% |
| 0.3 MeV | 5.3% | 0.16% |
| 1 MeV | 6.7% | 0.52% |

Below 0.3 MeV these electrons already take one step each (1.00 to 1.01 steps per track), so a rejection replaces one
step by another operation and saves less than the share in the table. At 0.3 MeV the energy loss is above the 0.1% of
decision [0003](../decisions/0003-shortcut-tier.md). For positrons the share is at most 0.4%. We stopped there.
