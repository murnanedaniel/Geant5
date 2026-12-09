# The 25 ns readout window

WP6. Decision [0010](../decisions/0010-readout-window.md) sets one readout window for every detector: 25 ns after
time of flight. This page states the rule item by item, describes the tool that applies it, and gives the gate and
the cost of the matching track limit in Geant4. The search that led to this limit is on the
[neutron page](neutrons.md).

## The rule

The retarded time of a point is `t - |x| / c`, with `x` from the detector origin and `t` the global time.
`bench/window/readout_window` applies the rule to the EDM4hep file of Geant4, before any other stage.

| Item | Time | Position | Kept when |
|---|---|---|---|
| tracker or muon hit | stored hit time, the energy-weighted mean of the merged steps | stored hit position, the same mean | retarded time at most 25 ns |
| calorimeter contribution | stored time, the end of the step | the cell, since the file stores no step position | retarded time at most 25 ns |
| calorimeter cell | | | it keeps at least one contribution; its energy is the sum of those kept |
| truth particle | birth time | birth vertex | retarded time at most 25 ns, and the keep rule below |

The calorimeter digitisation still applies its own 10 ns window to what is left.

### Particles that were kept for a late hit

DD4hep writes a truth particle when it has enough energy or when it made a hit. Some particles born inside the
window are in the file only because of a hit past it. With the hit gone they have no reason to stay, and a
simulation that stops late tracks would not have written them. The tool therefore applies the keep rule of DD4hep
again, with the hits inside the window:

| Particle made in the simulation | Kept when |
|---|---|
| any | it made a tracker or muon hit inside the window itself |
| born in the tracker volume (r at most 1,080 mm, \|z\| at most 3,030 mm) | it has a calorimeter contribution inside the window, or more than 100 MeV |
| born outside that volume | it has a calorimeter contribution inside the window and more than 100 MeV |

Generator particles born inside the window always stay. This second step follows from applying the window to the
hits, but decision 0010 does not spell it out. `--birth-only` switches it off.

The file does not say whether a contribution is the particle's own or comes from a secondary that was not written.
The tool counts both, so a few particles stay that the simulation would have left out. The proof below gives their
number.

### Links

- A kept particle whose parents were all removed is linked to the nearest kept ancestors.
- A kept hit or contribution of a removed particle goes to the nearest kept ancestor, as DD4hep does for particles
  it does not write.
- The retarded time does not decrease from parent to child, so a hit inside the window cannot belong to a particle
  born past it. The tool counts such hits (`hits_of_late_particles`).
- A kept hit without a kept ancestor stops the tool with an error.
- End points, end times and status bits of the particles are copied unchanged. The end of a particle can therefore
  lie past the window.

`bench/window/test_readout_window.py` tests each of these rules on small events.

## The limit in Geant4

`stack/ddsim_golden.py --late-limit 25.5` stops a track at the end of the step that takes it past the limit, and
drops a track born past it before its first step (`bench/plugin/src/Geant5Window.cpp`). Retarded time does not
decrease along a track or from a track to its secondaries, so such a track cannot contribute inside the limit any
more. The limit is 0.5 ns wider than the window, because the window uses the cell position and Geant4 the position
of the step. The margin covers the distance between the two. The energy of a stopped track is
not deposited.

## Use

| Where | How |
|---|---|
| production chain and gate | `G5_WINDOW=25 G5_WINDOW_BIN=<program>` for `bench/gate/reference_chain.sh`: every Geant4 file passes the window before the tracking starts |
| Geant4 | `--late-limit 25.5` for `stack/ddsim_golden.py` or `bench/bench.py`; `G5_STEERING_ARGS` for the gate sample |
| build | `bench/window/build.sh <dir>` in the image |

The reference and the candidate of a gate pass the same program with the same setting.

## Is the limit exact inside the window?

@@PROOF@@

## Gate

@@GATE@@

## Time

@@TIME@@

## What changes in the dataset

@@DATASET@@
