# Integrating out steps in the calorimeter

WP10, measured on 2026-12-09. Two ideas to remove Geant4 steps without a change to the physics model: neutral
particles that cross the ECal slabs without a step per plane (the slab walk), and electrons that are stopped where
they cannot leave a passive layer (range rejection). We built the first, and its output
is bit-identical to stock Geant4 in all events we tested. We dropped the second after a census.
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

### Same arithmetic as stock

The first version of the walk added one path length where Geant4 sums over steps. Positions then differed by rounding, at
most 3.4e-10 mm, and a shower amplifies that until whole events differ. The present version repeats the floating-point
operations of the Geant4 steps it replaces, in their order:

| Quantity | Operation at every plane |
|---|---|
| Point in the frame of the slice | composed transform of the navigation history: stave, minus layer, minus slice |
| Path in the slice | `DistanceToOut` of the solid of the slice (box or trapezoid) |
| Position | x + path * direction |
| Local and global time | path over velocity added to the local time; the difference of the local times added to the global time |
| Proper time, track length | one addition each |
| Interaction-length counters | the calls of the processes themselves, with that path as the previous step |

The test of the window limit uses the same position and time as the stepping action, so a track stops at the same step.
The vertex, the first touchable and the step number of the track are also kept. The first version changed them.

A slice shorter than 1e-8 mm, the end of a slice within 1e-6 mm of the side of a layer, and tracks almost parallel to the planes
(cosine to the normal below 1e-3) go back to Geant4.

### What the walk assumes

The walk is exact only under these conditions. Those in the first four rows are checked in every run, and the run stops with an
error if one fails.

| Condition | Why |
|---|---|
| No forced process, and only transportation limits a step along its way | a forced process acts on every step |
| The slice and layer volumes have no other placement | the walk recognises a slice by its logical volume |
| No slice sets a maximum track length, a maximum time or a minimum energy for the particle | `G4UserSpecialCuts` reads these from the volume of the track, which the walk changes only at its end. The silicon slices of the ODD set only a maximum step of 5 mm, which needs the step limiter process, and the run stops if a photon or neutron has it |
| After a walk Geant4 locates the slice where the walk stopped | otherwise the step would start in another volume |
| The processes can be asked twice in the slice where the walk stops | the second call has a previous step of 0: no draw, and no change of the counter |
| No action suspends or changes a track on a step without a deposit | such a step is not made |

### Process by process

The walk leaves no discrete process of the particle out, and it keeps no cross section of its own. In every slice it calls the
step-length function of each of them, with the material of that slice. Two things differ from the Geant4 steps. In the slice where
the walk stops, the functions are called a second time, with the same material and energy and a previous step of 0. And
Transportation is not asked for a discrete step length. We read the code of Geant4 11.3.2 for every process in the list of this run
(the run prints the list):

| Process | What its step length depends on | What it keeps between calls | Why the second call changes nothing |
|---|---|---|---|
| `GammaGeneralProc` (photoelectric, Compton, conversion, Rayleigh and photonuclear together, and muon pairs if they are switched on) | the total cross section for the material and its production cuts (the cuts couple) and the energy, from tables | the cross section of the last couple and energy. It is computed again when either changes | neither changes, so the value is kept. The counter loses 0 / mean free path, and a counter that is set draws nothing |
| `nCapture`, `neutronInelastic`, `hadElastic` | the cross section for the material and the energy, taken at every call | the cross section of the last particle, material and energy, and its parts per element | the kept value is returned, and the data sets are not called. As for photons, no draw and no change of the counter |
| `Decay` (neutron) | the momentum and the counter that is drawn at the start of the track. If the decay time was assigned before, the momentum and the proper time | the counter, the mean free path and the remaining life time | the counter changes only for a previous step above 0, and the other two get the same values again. The walk sets the proper time in every slice |
| `nKiller` | the global time and the energy | nothing | the walk sets the global time in every slice |
| `UserSpecialCut` | the user limits of the volume | nothing | the run stops if a slice limits the track length, the time or the energy |
| Transportation, discrete part | nothing: it returns the largest number | a flag that is set to the same value in every call | not called by the walk |

Cases in which a process is not active, or starts to be:

- A process with a cross section of zero returns the largest number and clears its counter, and it draws
  again in the next material where the cross section is positive. This happens inside the functions that the walk calls, slice
  by slice, so the draw comes at the same place.
- `GammaGeneralProc` itself decides which interactions are possible at an energy, for example no conversion below its threshold. The walk does not treat any energy in a special way. Geant4 chooses the kind of interaction in the step
  that follows the walk, with the couple and the energy of the last call.
- For charged particles `G4HadronicProcess` can keep a cross section until the energy has
  dropped by a factor 0.8. This rule is off for particles without charge: the neutron processes take the cross section at every call.
  The photonuclear reaction is not a process of its own here. The energy of a photon or neutron does not change during a walk either.
- The list has no fission process. One that is added would be called like the others.

A process list other than this one needs the same check.


In the shadow mode Geant4 makes all its steps. For each flight the walk is computed first, the state is restored, and the
prediction is compared with what Geant4 then does. The restored state is the motion, the random engine and the counters of the
processes. The cross sections that the processes keep are not restored: Geant4 computes them again from the same material and energy. Every number is compared bit by bit: position, direction, energy,
global, local and proper time, track length, velocity, previous step, interaction-length counters, mean free paths, state of
the random engine, volume and transform. Golden events 0 to 7, image build (job 62943620):

| | Photons | Neutrons | Photons, 25.5 ns limit | Neutrons, 25.5 ns limit |
|---|---|---|---|---|
| Walks | 2,228,776 | 1,314,883 | 1,893,816 | 315,053 |
| Planes crossed | 34,615,513 | 23,176,147 | 29,809,605 | 7,782,014 |
| Walks with a difference in any number | 0 | 0 | 0 | 0 |
| Interactions predicted / not found | 2,125,212 / 0 | 1,222,581 / 0 | 1,820,713 / 0 | 258,430 / 0 |
| Side exits predicted / not found | 49,473 / 0 | 34,636 / 0 | 35,500 / 0 | 11,970 / 0 |
| Stops at the limit predicted / not found | | | 43 / 0 | 26,669 / 0 |

The shadow mode does not test how the walk hands the track back to Geant4. Whole events do.

### Whole events

Whole events with the walk are bit-identical to the same build without it, in all 37 collections and in the stored order
(`bench/gate/bitwise.py`). For each event of the first row we tested the walk of photons, of neutrons and of both.

| Build | Threads | Time limit | Events | Events that differ | Job |
|---|---|---|---|---|---|
| image | 1 | none and 25.5 ns | 8 | 0 | 62943620 |
| image | 1 | none | 256 | 0 | 62943622 |
| image | 1 | 25.5 ns | 256 | 0 | 62943622 |
| combined | 16 processes x 16 | 25.5 ns | 256 | 0 | 62943622 |
| full stack | 1 | none | 256 | 0 | 62943622 |
| full stack | 1 | 25.5 ns | 256 | 0 | 62943622 |
| full stack | 16 processes x 16 | none | 256 | 0 | 62943622 |
| full stack | 16 processes x 16 | 25.5 ns | 256 | 0 | 62943622 |

The full stack is the profile-guided build of PR 55. With the limit we also tested it with the photon walk alone. The
combined build takes the place of the image build in the threaded test, because the image has no DD4hep with a seed per event.

A walk that is switched off by mistake would also be identical, so the jobs save the counts of every run. The walk was on in every
candidate run and off in every reference run. In the 256 events with one thread and the limit:

| | Photons | Neutrons |
|---|---|---|
| Walks | 76,691,398 | 10,723,983 |
| Planes crossed | 1,200,079,264 | 263,464,089 |

The window limit stopped 3,067,415 tracks, with the walk and without it. The image build and the full stack give the same counts.

A rare case can be missed in 256 events. In another speedup a process was wrongly left out. A test of every step in 16 events did
not show it, and in whole events it changed 4 of 256. So we also ran the merged walk (plugin built from `main` at `bc8c796`) on 4,096 events that are not
among the 1,024 golden events. This is the full stack at 16 processes x 16, with against without the walk of photons and neutrons
(`bench/jobs/large_identity_node.sh`, job 62945839):

| Time limit | Events | Events that differ | Planes crossed, photons | Planes crossed, neutrons | Tracks that the walk gave to Geant4 at the limit |
|---|---|---|---|---|---|
| none | 4,096 | 0 | 22,655,758,933 | 12,843,431,766 | 0 |
| 25.5 ns | 4,096 | 0 | 20,090,775,714 | 4,335,475,405 | 16,622,470 |

Each row excludes a rate of differing events above 0.073% at 95%, which is one event in 1,370.
The rows use the same generated events, so they do not count as 8,192.

We ran the same tests before the checks of the assumptions were added (jobs 62942751 and 62942752). All comparisons were identical there too.

The identity holds for builds without fused multiply-add. A build for `znver3` that fuses has to be tested again.

### What depends on the number of steps

The walk leaves out calls of the stepping actions and sensitive detectors. We looked for their users in DD4hep and in
the plugin of this repository.

| User | Effect of the walk | In the output |
|---|---|---|
| Hits of the calorimeter | none: the filter `edep0` of DDSim rejects steps without a deposit before the hit is made | yes, identical |
| Step count of the truth handler (`Geant4Particle::steps`) | smaller | no: the EDM4hep writer does not read it |
| Flag "has secondaries" of the truth handler | none: the steps left out have no secondaries | yes, identical |
| Step number of the Geant4 track | none: the walk advances it | no |
| Flags for the first and last step in a volume | can differ | no: only test actions of DD4hep read them |
| Counts and profiles of the benchmark plugin (`--bench-json`, range census) | fewer steps | only in their own files |
| Geant4 count of zero-length steps | none: such a step is left to Geant4 | no |

A new stepping action or a calorimeter without an energy filter has to be checked against this table before use.

### The first version failed its statistical test

Whole events of the first version differed from stock, so it needed a statistical test. As a control we shifted the start of
every photon and neutron in stock Geant4 by one part in 2^52.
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

The absolute check passed: a flight of the walk that starts exactly where that of stock starts ended within 9.8e-9 mm of it,
and the limit was 1e-7 mm. Only the position was required to agree: the direction may already have differed. We did not find the cause of the excess. The present version replaces this
test: it has no rounding difference that a test would have to judge. The code of the first version is commit `b199a57`.

### Time

The reference is the same build without the walk, in the same job. The ratios are for the CPU time of the event loop,
with one thread and 256 events. We measured them in two jobs.

| Build | Walk | Job 62942752 | Job 62943622 |
|---|---|---|---|
| full stack, 25.5 ns limit | photons | 0.902 | 0.899 |
| full stack, 25.5 ns limit | both | 0.877 | 0.874 |
| full stack, no limit | both | 0.860 | 0.859 |
| image, 25.5 ns limit | both | 0.858 | 0.846 |
| image, no limit | both | 0.845 | 0.849 |

The standard error of the mean log ratio is 0.002 to 0.003 in each job. The two jobs differ by up to 1.2 points, so the error within one job is too small.

With 16 processes of 16 threads on a whole node we ran four pools one after the other, in the order limit,
walk, walk, limit. Each pool has 1,024 events (job 62942752):

| Full stack, 25.5 ns limit | CPU s per event | Node-ms per event, steady |
|---|---|---|
| without walk | 27.09, 27.10 | 130.8, 132.2 |
| with walk | 23.74, 23.71 | 115.8, 116.6 |

The walk saves 12.4% of the CPU time and 11.6% of the node time. The first version saved 13.1% in its own one-thread screen, so
the exact arithmetic costs about 0.8 points. These pools are short.

The ledger row comes from long runs without the limit, at 16 x 16 and 1,024 events per worker. The two runs were on two nodes of
one job (62943469). The start and the end of the processes are included:

| Full stack, no limit | Node-ms per event | Events per node-hour |
|---|---|---|
| without walk | 164.9 | 21,826 |
| with walk | 143.9 | 25,016 |

That is 12.8% less node time. In the short pools of the same job, where every node ran both, it is 13.4 ± 0.3%.

### Statistical gate of the first version

The first version with the limit also ran through the gate against stock on 8 runs (jobs 62937543 and 62938030). No quantity
failed, 2 passed and 64 were unresolved. Two quantities moved by about 2 standard errors against the limit alone:

| Quantity | Shift |
|---|---|
| calorimeter cells | -0.14 ± 0.07% |
| photon PFOs | -0.25 ± 0.12% |

We had set a rule for 72 more runs to decide on these two. Those runs were not made, because
a walk that is identical to stock has no shift to measure.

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
