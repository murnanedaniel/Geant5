# Remaining CPU and the next exact targets

WP10, measured on 2026-12-09. The stack is the profile-guided build with Geant4 preloaded, the bit-identical slab walk for
photons and neutrons, the 25.5 ns limit on tracks and the null field in the calorimeters and the muon system, at 16
processes of 16 threads on one Perlmutter CPU node. Only changes that keep the output bit-identical are considered here.

## Result

- No single row holds more than 10% of the event-loop CPU. The largest are the Bertini cascade (9.7%) and electron
  scattering (9.2%).
- The two targets we recommend are the truth handler with dense arrays (bound 7.3%) and a tracking manager for e- and e+
  with exact slab distances in the ECals (bound about 11%).
- The expected savings are in the table of targets. They are estimates, neither change is prototyped.
- The stack takes 91 node-ms per event in the short pools of job 62943469. Both targets together would bring it to roughly
  81 to 86 node-ms. The goal is 36.

## Method

| Pass | Job | Events | What it gives |
|---|---|---|---|
| Call stacks | 62944075 | 1,024 | user-space cycles at 17 Hz per thread, unwound without frame pointers, 342,930 samples in the window where all 16 processes are in their event loop |
| Call stacks with the step log | 62944498 | 1,024 | the same samples joined to the particle and subdetector of the current step |
| Step counts | 62944075 | 512 | steps and stepping time by particle, subdetector and step-limiting process |

Each sample is in exactly one row of the ranked table, so the shares add up to 100%. The counting error is at most 0.05
points per row (one standard deviation, samples taken as independent). The table covers user-space CPU only: kernel time, start-up and idle threads are outside it.

In the second pass 19% of the samples have no event-loop frame, against 0.9% in the first. 94% of them come from 48 of the
256 threads, in which no sample reaches the event loop; we do not know why. The particle mix of the lost samples agrees with
the rest within 2 points, apart from time outside tracks (17% against 13%). We did not test the mix of functions. Shares by particle below are normalised to the
samples that do have the frame. The step log itself adds about 1.5 points to the stepping actions and 1.2 to the end of
tracks in that pass, so the ranked table comes from the first.

## Ranked table

| Row | % of event-loop CPU | Cumulative |
|---|---|---|
| hadronic: Bertini cascade | 9.68 | 9.68 |
| e-, e+: multiple scattering, scattering | 9.23 | 18.91 |
| stepping loop itself | 6.94 | 25.85 |
| navigation: locate and touchables | 6.92 | 32.76 |
| navigation: ComputeStep | 5.78 | 38.55 |
| truth handler: start and end of every track | 5.30 | 43.84 |
| charged: energy loss along the step, fluctuations | 4.42 | 48.27 |
| charged: energy loss, step length | 4.40 | 52.66 |
| e-, e+: multiple scattering, step limit | 4.22 | 56.89 |
| slab walk: geometry and bookkeeping | 4.03 | 60.92 |
| slab walk: cross sections and processes | 3.23 | 64.15 |
| transportation, other | 2.89 | 67.05 |
| field propagation: integration | 2.68 | 69.72 |
| photons: interactions | 2.52 | 72.24 |
| hadronic: cross sections | 2.38 | 74.62 |
| hits: sensitive detectors | 2.35 | 76.97 |
| charged: energy loss along the step, other | 2.18 | 79.15 |
| hadronic: other final states | 2.06 | 81.21 |
| truth handler: end of event | 1.99 | 83.20 |
| navigation: safety for multiple scattering | 1.73 | 84.93 |
| charged: delta electrons and bremsstrahlung | 1.60 | 86.53 |
| field propagation: field value | 1.49 | 88.02 |
| track start and end | 1.46 | 89.48 |
| user stepping actions | 1.41 | 90.89 |
| event loop and track loop | 1.39 | 92.28 |
| other electromagnetic processes | 1.33 | 93.62 |
| output | 1.16 | 94.78 |
| no event-loop frame | 0.94 | 95.72 |
| field propagation: navigation | 0.92 | 96.64 |
| other user actions | 0.84 | 97.48 |
| navigation: safety, other | 0.83 | 98.30 |
| photons: step length | 0.78 | 99.08 |
| step limiter and user cuts | 0.53 | 99.62 |
| stacking | 0.30 | 99.91 |
| decay | 0.09 | 100.00 |

Three groups cut across these rows and must not be added to them: random numbers 4.0%, libm 2.6%, allocation 1.4%.

## Steps

There are 4.89 million steps per event in 1.34 million tracks. The 5.5 million planes crossed inside the walk are not
counted as steps.

| Particle | % of steps | % of stepping time |
|---|---|---|
| e- | 51.0 | 44.7 |
| photon | 29.2 | 21.9 |
| e+ | 11.3 | 10.3 |
| neutron | 3.7 | 13.4 |
| charged pion | 1.8 | 4.8 |
| proton | 1.2 | 2.0 |
| neutrino | 0.9 | 0.25 |

| Subdetector | % of steps | % of stepping time |
|---|---|---|
| ECal barrel | 34.0 | 33.9 |
| ECal endcaps | 28.1 | 28.5 |
| HCal endcaps | 19.0 | 14.6 |
| HCal barrel | 7.2 | 6.0 |
| Muon endcaps | 3.0 | 1.7 |
| Short strips | 2.5 | 5.2 |
| Long strips | 2.3 | 3.6 |
| World | 2.0 | 3.3 |
| Pixels | 0.9 | 2.3 |
| Solenoid | 0.65 | 0.69 |

| Step-limiting process | % of steps | % of stepping time |
|---|---|---|
| multiple scattering | 27.1 | 21.0 |
| Transportation | 24.7 | 22.2 |
| ionisation, e- and e+ | 20.8 | 18.4 |
| Compton | 9.4 | 7.0 |
| photoelectric | 6.6 | 5.4 |
| bremsstrahlung | 5.6 | 6.1 |
| hadron elastic | 1.4 | 2.8 |
| hadron inelastic | 0.28 | 11.6 |

The step timer has its own cost per step, so the time columns favour short steps slightly. The full table is in
`results/next-targets-2026-12-09/62944075/steps.csv`.

## Targets, with the bound of each

The bound is the whole share of the code that the change touches, if all other work stays the same. The saving is smaller, because some of that work has to
remain. The bounds overlap and do not add up.

| Id | Target | Bound, % of loop | Expected, % |
|---|---|---|---|
| X25, X23, X24, X31 | Tracking manager for e- and e+, with slab distances in the ECals | about 11 | 3 to 5.5 |
| X19 | Truth handler with dense arrays by track id | 7.3 | 3 to 5 |
| X30 | CLHEP built with the same profile-guided flags, engine pointer kept per thread | 5.6 | 1 to 2 |
| X29 | Faster candidate search in the voxel navigation, for neutral particles in the tracker | 3.1 | 1 to 2.5 |
| X28 | Walk extended to the HCal | 1.9 | 1 to 1.5 |
| X33 | Safety computed once per point | 2.3 | under 1 |
| X24 | Stepping actions called only where they have work | 1.4 | 0.5 to 1 |
| X27 | Photon cross section kept per material inside one walk | 1.2 | 0.5 to 0.7 |
| X31 | Hadronic step-length calls of e- and e+ | 1.1 | 0.5 to 1 |
| X32 | Particle type lookup in the Bertini cascade | 0.7 | 0.5 |
| X26 | Volume id index | 0.5 | 0.4 |
| X22 | Bertini target set-up cached | 0.3 | under 0.3 |

What the profile says about the questions we started from:

- Walk in other layers: Photon Transportation steps take 7.7% of the stepping time and nearly all of them are outside
  the ECals. The HCal has 1.7% and neutrons add 0.8% there. Stepping is 77% of the loop, so this is 1.9% of the loop. The walk takes
  7.3% of the loop for 5.5 million planes, and at that cost 0.4 points would remain. The muon endcaps have 1.0%, and we have not checked whether their layers are slab stacks.
- Neutral particles in the tracker: Photons make 183,000 Transportation steps per event in the three tracker subdetectors and
  the world volume, at 4.3% of the stepping time. The voxel navigation is the largest part, at 3.1% of the loop. These volumes are
  not slab stacks, so the walk does not apply, and the search itself is the target.
- Cross sections repeated for the same material and energy: the energy is constant only for neutral particles, so this
  helps in the walk: a photon walk crosses 15.5 planes on average and one ECal layer has six materials.
  `G4GammaGeneralProcess` also stores the photoelectric part for the later sampling, and a cache has to restore it.
- The step-action overhead is 1.4% in total, of which 0.3% is our own time-limit action.
- Volume id decoding is 0.5%, smaller than the earlier estimate for X26.
- Random engine: 4.0% is in functions of the engine and the distributions, of which `getTheEngine` has 0.9%. CLHEP comes prebuilt from the
  image and is outside the profile-guided build.
- Navigation of charged particles in the tracker is 1.4%, and the field propagation is 5.1%. We found no exact change
  with a clear gain there yet.

## Recommendation

### 1. Truth handler with dense arrays

This is X19. Geant4 numbers the tracks of an event consecutively, so the ancestor of each track fits in one integer array, and the
stored particles in an array of pointers. At present both are `std::map`. The start and end of every track take 5.3% and the
end of the event 2.0%. In the function that ends a track, at least 57 of 91 samples of a small test run sit in loops that descend
these trees. The particle record and the order of its entries do not depend on the container.

- The bound is 7.3%. We expect about 3 to 5 node-ms per event from it. The work is about one week.
- Risk: suspended tracks, and code that reads the public map type of `Geant4ParticleMap`. We keep that type at the interface.
- Identity test: all collections bit-identical on 256 golden events with one thread and at 16 x 16, on the plain build and
  on the stack, then with every 20th secondary suspended once, as for the path compression
  ([page](exact_truth_handler.md)). In a debug build both containers run side by side and are compared after every event.
- Not covered by these tests alone: this change together with target 2, with suspended e- and e+. That pair needs its own run.

### 2. Tracking manager for e- and e+

This is X25 with X23. e- and e+ make 62% of the steps. The manager calls the same processes in the same order with the same random numbers, and
removes the work around them. The parts of the bound are:

| Part | % of loop |
|---|---|
| Stepping loop itself | 4.5 |
| Navigation and safety in the ECals | 4.0 |
| Hadronic step-length calls | 1.1 |
| Stepping actions, the share of e- and e+ estimated from their time | 0.9 |
| Step limiter and user cuts | 0.4 |

- The bound is about 11%. We expect about 3 to 5 node-ms per event from it. The work is two to three weeks.
- Build it in two stages: first the loop with the stock navigator, then the slab distances and safeties from the layer table
  of the walk. Stop after the first stage if it gives less than 1%.
- Risk: the safety enters the step limit of multiple scattering, so the slab safety has to equal the stock value to the last
  bit, including the choice of voxel. If it does not, stage two fails.
- Identity test: stage two first compares distance, safety and next volume with the stock navigator on every e- and e+ step
  of 16 events, with zero differences allowed. Both stages then need all collections bit-identical on 256 golden events with
  one thread and at 16 x 16, with and without the walk, the time limit and the null field.

We would start with the truth handler: its bound is measured directly, and its risk is lower.

## Reproduce

`bench/jobs/profile_stack_node.sh` runs the passes on a node, `bench/telemetry/fold_stacks.py` folds the samples,
`bench/telemetry/remaining.py` makes the ranked table and `bench/telemetry/step_table.py` the step tables. The two jobs and
one failed join used 0.35 node-hours. Results are in `results/next-targets-2026-12-09/`.
