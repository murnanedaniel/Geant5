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

### Test against nudged stock: different by the rule set before

We ran 64 further events alone in three ways: stock, walk, and stock with the nudge (job 62940264). We follow how far the
positions are apart while the random draws are still the same, and compare the jumps of that distance. The rule is in
`bench/telemetry/slab_walk_jumps.py` and was committed before the job. The walk counts as different if one p value is below
0.0125.

| Test | p value |
|---|---|
| rate of jumps | 0.31 |
| size of jumps | 0.018 |
| kind of jump | 0.0007 |
| first process that differs | 0.97 |

The kind of jump differs, so the walk did not pass this test. The excess is in one class: the same photon, from below 1e-9 mm
to above 1e-7 mm in a flight that ends in a Compton scatter. There are 160 of these for the walk and 69 for the nudge.

The absolute check passed. A flight of the walk that starts exactly where that of stock starts ends within 9.8e-9 mm of it,
and the limit was 1e-7 mm. The cause of the excess is open. The records do not hold how many flights started at each
distance, so a larger rounding error in the walk than in the nudge is not separated from a defect.

### Time

Both arms use the stack of PR 55 with the time limit on tracks (job 62937065). They run the same 256 events on one node,
with one thread per process. The ratio is the CPU time of the event loop over that of the stack with the limit only.

| Walk | CPU time ratio | Mean log ratio |
|---|---|---|
| photons | 0.896 | -0.110 ± 0.003 |
| photons and neutrons | 0.869 | -0.142 ± 0.004 |
| both, against photons only | 0.970 | -0.032 ± 0.003 |

This is a screen of 8 events per
process. We have no long run with a full node yet, so these ratios are not node-milliseconds per event.

### Gate on 8 runs

The candidate has both walks and the limit, the reference is stock Geant4. The readout window is applied to both after
Geant4. The sample has 10,240 events (jobs 62937543 and 62938030).

| Verdict at the threshold of decision 0003 | Quantities |
|---|---|
| fail | 0 |
| pass | 2 |
| unresolved | 64 |

Only 4 quantities have the precision to pass with this sample. This is not a pass of the gate.

A candidate that ran without its options would be stock and would look good here. `bench/gate/options_active.py`
therefore checks every run, and the gate job fails without it. In all 8 runs:

- The logs count at least 397 million photon walks and 54 million neutron walks.
- In the first 64 events no tracker hit is later than the limit by more than 0.5 ns. The same events of stock have more
  than 33,000 such hits.
- The Geant4-level quantities differ from stock in at least 1,278 of 1,280 events.

### Walk against limit only

The readout window study has the same 8 runs with the limit and without the walk (job 62936784). That separates the two
changes:

| Comparison | Quantities beyond 2 s.e. (of 66) | Calorimeter cells | Calorimeter energy | Photon PFOs |
|---|---|---|---|---|
| walk and limit, against stock | 4 | -0.11 ± 0.07% | -0.04 ± 0.06% | -0.28 ± 0.13% |
| limit only, against stock | 0 | +0.03 ± 0.07% | +0.06 ± 0.06% | -0.04 ± 0.13% |
| walk and limit, against limit only | 6 | -0.14 ± 0.07% | -0.11 ± 0.06% | -0.25 ± 0.12% |

The shifts of about 2 standard errors come with the walk. The 66 quantities are correlated, so 6 of them can be one
fluctuation. A small bias is not excluded at this size of sample.

### Rule for the next 72 runs

Written on 2026-12-09, before any of these runs was made. The first 8 runs suggested the question, so the answer comes
from the 72 new runs alone.

- The quantities are `calo_cells` and `pfos_photon`, walk and limit against limit only, paired by event. The other 64 are
  reported and do not enter this decision.
- A shift is found if it is more than 2.24 standard errors from zero. This is a two-sided 5% for the pair of tests.
- The interval is the shift ± 2.24 standard errors. Inside ±0.1% the walk is acceptable for this quantity, also
  if a shift is found, and the page states the shift. Completely outside ±0.1% the walk fails. Anything else is unresolved.
- The precision expected from the first 8 runs is 0.023% for the cells and 0.040% for the photon PFOs.
- The usual 66 quantities against stock are evaluated for the 72 runs and for all 80, in separate tables. The
  values of these two quantities for all 80 runs carry the selection of the first 8 and are marked so.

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
