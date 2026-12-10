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

Two modes share every random number of the early tracks. With the limit, late tracks are stopped. With
`--late-defer` they are put aside and followed after all others, so nothing is left out. Whatever the window keeps
must be the same in both. We ran 16 golden events in each mode, one thread, with the window applied to both
(`bench/window/same_window.py`; job 62936092 and login node):

| Inside the window, 16 events | Number | Only with the limit | Only with late tracks followed |
|---|---|---|---|
| tracker hits | 51,072 | 0 | 0 |
| muon hits | 26,212 | 0 | 0 |
| calorimeter cells | 494,389 | 0 | 0 |
| calorimeter contributions, with their particle | 2,941,770 | 1 | 1 |
| truth particles | 85,133 | 0 | 1 |

Hits, cells and energies are bit-identical in all 16 events. In one event a particle stays in the second mode for a
contribution of one of its secondaries, as described under the keep rule, and that contribution is linked to it
instead of its parent. The end points of 236 particles differ, since the limit ends those tracks earlier.

This comparison has a blind spot. Both modes act on the same tracks at the same step, so a fault in the choice of
what is stopped would be the same on both sides. An earlier version of the limit had such a fault
([neutron page](neutrons.md)). The comparison with the stock reference below covers it.

## Gate

### Was the limit on?

A gate compares two samples and does not say how they were made. If the option never reaches Geant4, the candidate
is the plain build and no quantity fails. `bench/window/limit_check.py` therefore runs before a verdict is read, in
the job and again in the evaluation, and without its pass there is no verdict. For every run it needs:

| Where | Candidate | Reference |
|---|---|---|
| log of Geant4 | `G5_WINDOW limit_ns=25.5` with the numbers of stopped tracks and of late births above zero | no limit, clean end |
| tracker hits past 25 ns in the output of Geant4, before the window | below 1% | above 3% |

The stepping action records the limit it used, so the log line does not repeat the option. The second row does not
depend on the log at all. `bench/window/test_limit_check.py` tests each way to fail, the plain build as a
candidate among them.

@@GATE@@

## Time

Build: the full stack of the [build-level page](build_level.md), with and without `--late-limit 25.5`. The cost of
the stepping and stacking actions is included in every number.

| Paired one-thread screen, job 62936092 | Value |
|---|---|
| paired events | 224 |
| CPU of the event loop against the full stack, ratio of sums | 0.783 |
| mean log ratio (standard error) | -0.253 (0.005) |

Long run in the ledger layout (16 x 8 threads), one build per node, job 62936784:

| Build | Events per node-hour, outer | node-ms per event | CPU-s per event (loop) | Peak of the summed worker RSS (GiB) | Output (MB per event) |
|---|---|---|---|---|---|
| full stack | 19,620 | 183.5 | 22.20 | 65.5 | 6.33 |
| full stack with the limit | 25,427 | 141.6 | 16.95 | 59.9 | 4.98 |

| With the limit against without, same job | Change |
|---|---|
| node-ms per event | -22.8% |
| CPU per event in the loop | -23.6% |

It is one run per build on one node each, so the difference between two nodes is part of the result. The ledger
value of the full stack from job 62928027 is 185.5.

The shadow run of the [neutron page](neutrons.md) put 24.9% of the step CPU past a limit of 25 ns, on the combined
exact build and without the cost of the new actions.

@@FILTER@@

## What changes in the dataset

@@DATASET@@
