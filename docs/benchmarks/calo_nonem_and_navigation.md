# Calorimeter non-EM time and navigation by region

WP6, 2026-12-12. Analysis only, from profiles that exist: no new job. Two questions:

1. Where do the 15.0 node-ms per event of calorimeter non-EM go, which the [rest of Geant4](rest_of_geant4.md) measured in the pass without
   calorimeter EM (job 63064978)?
2. How much of the official run is navigation and field propagation, by region and by particle class?

## Sources

| Source | What it gives | Run |
|---|---|---|
| Step profiler (cost map, pass C of job 63064978) | time of each step by subdetector, particle and the process that ended the step | without calorimeter EM, one-thread workers |
| perf self time by symbol (pass P of job 63064978) | time by function, all regions | without calorimeter EM, 16 x 16 |
| Bertini capture (job 63038485, [step 1](bertini_capture.md)) | thread CPU inside `G4CascadeInterface::ApplyYourself`, W = 7.96 node-ms per event, and a uniform sample of 10,000 calls | official, 16 x 16 |
| Call stacks of the official pool (job 63038485) | model frames above a sample, where the stack was unwound | official, 16 x 16 |
| Context pass of [step parts](step_parts.md) (job 63035880) | call stacks with the particle and subdetector of each sample, 97.4% unwound | official options and build with frame pointers, main 48cbfd7, 16 x 16 |

The sources differ in run, in threads and in how they cut the time, so the numbers below are added only within one source.

## Calorimeter non-EM, 15.0 node-ms

The cost map gives the calorimeter non-EM steps 65.0% of the profiled event cycle, which reproduces the 15.0.
By the process that ended the step, from the joint table of subdetector, particle and process, whose entries cover 91.8%:

| Steps | node-ms per event |
|---|---|
| neutron, inelastic | 6.36 |
| neutron, elastic | 1.89 |
| neutron, transport only | 1.03 |
| pi+-, inelastic | 1.26 |
| pi+-, transport only | 0.88 |
| pi-, capture at rest | 0.27 |
| proton and ion, ionisation | 1.25 |
| proton, transport only | 0.35 |
| proton, inelastic | 0.08 |
| kaon, inelastic | 0.41 |
| below the cut of the joint table (pions 0.29, protons 0.22, kaons 0.20, other 0.50) | 1.23 |
| total | 15.0 |

The time of a step holds all of its work: the step lengths that every process proposes, transport, the interaction and the secondaries.

By model, with the source of each estimate:

| Part | node-ms per event | Source |
|---|---|---|
| Bertini | about 7.5 | W = 7.96 in the official run. Neutrons take 82.6% of it and pions 12.8% in the call sample, photons 0.1%. At least 94% of the time of inelastic steps is in the calorimeters, which gives 7.5 to 7.96. The inelastic steps and pion captures in the calorimeters take 8.38, which gives 7.3 to 7.6 after FTF |
| FTF, with the de-excitation of its residual nuclei | 0.8 to 1.1 | perf: string code 0.05 and pre-compound 0.85, of which 85% lies under FTF where the stack shows a model. The official stacks give FTF 0.14 of the Bertini samples |
| neutron steps without an inelastic interaction | 2.92 | cost map: elastic 1.89, of which 1.41 in the ECal, and transport only 1.03 |
| neutron capture | about 0.2 | cost map: capture steps 0.02; perf: capture cross sections asked at every neutron step 0.18, all regions |
| elastic model code | 0.33 | perf self time, all regions |
| hadronic cross sections and step lengths | 1.54 | perf self time, all regions; spread over all steps |

An elastic step of a neutron costs 6.6 to 6.8 µs in the ECal and 2.0 µs in the HCal.

## Navigation and field by region, official run

The context pass of job 63035880 tags every sample with the particle and the subdetector of its step. A sample counts as field if a frame of
its stack is field propagation (`G4PropagatorInField::ComputeStep`, the zero- and constant-field drivers, chord finder, steppers); else as
navigation if a frame is transportation, the navigator, safety, the path finder or the photon slab walk, or its innermost function is
navigation code (`bench/telemetry/nav_regions.py`). Node-ms are shares of the unwound samples times 80, the event loop of the official run
of that time.

| Class | Navigation | Field | Together | Share of the class |
|---|---|---|---|---|
| calorimeter EM | 11.01 | 4.36 | 15.37 | 33.2% |
| calorimeter non-EM | 2.71 | 0.41 | 3.12 | 18.8% |
| tracker EM | 2.91 | 1.92 | 4.83 | 82.5% |
| tracker non-EM | 0.54 | 0.51 | 1.05 | 62.4% |
| other EM (world, solenoid, muon system) | 1.53 | 0.58 | 2.11 | 61.8% |
| other non-EM | 0.22 | 0.09 | 0.31 | 44.8% |
| outside tracks | 0.81 | 0 | 0.81 | 15.0% |
| all | 19.73 | 7.87 | 27.60 | 34.5% |

The largest parts by particle:

| Particle and region | Navigation | Field |
|---|---|---|
| photons, calorimeters | 6.63 | 0.03 |
| e-, calorimeters | 3.34 | 3.28 |
| neutrons, calorimeters | 2.27 | 0 |
| photons, tracker | 2.41 | 0 |
| e-, tracker | 0.44 | 1.75 |
| e+, calorimeters | 1.04 | 1.05 |

The share depends on the definition. Counting whole stacks under a transport frame gives 25.7% of the calorimeter e- and e+ samples. The
[step parts](step_parts.md) page sorts by the innermost function and gives 18.9%. The first counts the allocation, maths and table lookups that
transport calls; the second does not.

For the run without calorimeter EM, an estimate with the same cost of navigation per step everywhere gave about 3.5 node-ms of navigation and
field for calorimeter non-EM. The context pass gives 3.12 in the official run.

## Limits

- The context pass ran the build with frame pointers, on main 48cbfd7. Since then the e- and e+ step code of the electron manager changed
  (PR 132), and the official run moved from 83.6 to 85.3 node-ms per event ([rest of Geant4](rest_of_geant4.md)). The cost of the frame
  pointers themselves was not measured.
- The tag of a sample is the subdetector of the step's start point, written at the end of the step before. A step that crosses into another
  subdetector is charged to the first.
- Field time includes the navigation that field propagation calls to find the crossing of a boundary.
- The scale of 80 node-ms is the event loop of the official figure at that time (83.6).

## Reproduce

```
python3 bench/telemetry/nav_regions.py results/step-parts-2026-12-11/63035880/stacks_ctx.tsv.gz 80
```
