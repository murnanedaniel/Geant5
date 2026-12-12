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
| below the cut of the joint table (pions 0.29, protons 0.22, kaons 0.20, neutrons 0.02, other 0.50) | 1.23 |
| total | 15.0 |

The time of a step holds all of its work: the step lengths that every process proposes, transport, the interaction and the secondaries.

By model, with the source of each estimate. The rows overlap and come from different runs, so they do not add up to 15.0: elastic steps
hold the elastic model code, and the hadronic cross sections hold those of capture.

| Part | node-ms per event | Source |
|---|---|---|
| Bertini | about 7.5, an estimate | W = 7.96 in the official run. Neutrons take 82.6% of it and pions 12.8% in the call sample, photons 0.1%. In the cost map, 94% of the time of inelastic steps is in the calorimeters; if Bertini time is spread the same way, its calorimeter part is about 7.5. The inelastic steps and pion captures in the calorimeters take 8.38 in the cost map, which also holds the other work of these steps |
| FTF, with the de-excitation of its residual nuclei | 0.8 to 1.1, uncertain | perf: string code 0.05 and pre-compound 0.85, of which 85% lies under FTF where the stack shows a model. The official stacks give FTF 0.14 of the Bertini samples. Only 37% of the cascade stacks unwound in that profile, and the share depends on the process ([step 1](bertini_capture.md)), so both ratios may be biased |
| neutron steps without an inelastic interaction | 2.92 | cost map: elastic 1.89, of which 1.41 in the ECal, and transport only 1.03 |
| neutron capture | about 0.2 | cost map: capture steps 0.02; perf: self time of the capture cross sections 0.18, all regions |
| elastic model code | 0.33 | perf self time, all regions |
| hadronic cross sections and step lengths | 1.54 | perf self time, all regions; spread over all steps |

An elastic step of a neutron costs 6.6 to 6.8 µs in the ECal and 2.0 µs in the HCal.

## Navigation and field by region, official run

The context pass of job 63035880 tags every sample with the particle and the subdetector of its step. A sample counts as field if a frame of
its stack is field propagation (`G4PropagatorInField::ComputeStep`, the zero- and constant-field drivers, chord finder, steppers); else as
navigation if a frame is transportation, the navigator, safety, the path finder or the slab walk, or its innermost function is navigation
code (`bench/telemetry/nav_regions.py`). Inside the slab walk, the step lengths of the processes are physics and do not count, and neither do
the samples of the stepping action that writes the tags. Node-ms are shares of the unwound samples times 80, the event loop of the
official run of that time.

| Class | Navigation | Field | Together | Share of the class |
|---|---|---|---|---|
| calorimeter EM | 9.33 | 4.36 | 13.69 | 29.5% |
| calorimeter non-EM | 1.60 | 0.41 | 2.01 | 12.1% |
| tracker EM | 2.91 | 1.92 | 4.83 | 82.4% |
| tracker non-EM | 0.54 | 0.51 | 1.05 | 62.4% |
| other EM (world, solenoid, muon system) | 1.53 | 0.58 | 2.11 | 61.6% |
| other non-EM | 0.22 | 0.09 | 0.30 | 44.7% |
| outside tracks | 0.78 | 0 | 0.78 | 14.6% |
| all | 16.91 | 7.87 | 24.78 | 31.0% |

The largest parts by particle:

| Particle and region | Navigation | Field |
|---|---|---|
| photons, calorimeters | 5.04 | 0.03 |
| e-, calorimeters | 3.27 | 3.28 |
| photons, tracker | 2.41 | 0 |
| e-, tracker | 0.44 | 1.75 |
| neutrons, calorimeters | 1.16 | 0 |
| e+, calorimeters | 1.02 | 1.05 |

The share depends on the definition. Counting whole stacks under a transport frame gives 25.5% of the calorimeter e- and e+ samples. The
[step parts](step_parts.md) page gives 18.9%: it sorts by a frame in the stack first and then by the innermost function, so allocation, maths
and table lookups that transport calls go to other groups, and so do some transportation frames and touchable getters. The script of that page
as checked in gives 15.8% on the same file; its pattern for frames in an anonymous namespace has one escape too many, and 18.9% comes back
with it removed.

For the run without calorimeter EM, an estimate with the same cost of navigation per step everywhere gives about 3.8 node-ms of navigation
and field for calorimeter non-EM. It uses the navigation share of 28.4% from the [rest of Geant4](rest_of_geant4.md); its other
share, 26.2%, gives 3.5. The context pass gives 2.0 in the official run, and 3.1 when the step lengths of the neutron processes inside
the walk count as navigation.

## Calorimeter photons and the slab jump

A first version of this page gave calorimeter photons 6.63 node-ms of navigation. The slab jump (PR 124) replaced 64% of the process calls
in photon walks, and three pairs resolved no saving. By frame (`bench/telemetry/nav_frames.py`), the 6.62 of photons split as:

| Part | node-ms | Where |
|---|---|---|
| walk, step lengths of the processes | 1.55 | ECal: `G4GammaGeneralProcess` 1.41 with its cross sections, `G4UserSpecialCuts` 0.14 |
| slab walk manager, geometry | 3.18 | ECal 2.91, HCal 0.27: the loop of the walk 1.24, touchable and volume getters, translations, slab distances, the touchable at the end of a walk; 1.11 of it outside the frame of the walk |
| Geant4 steps, step to boundary | 0.91 | HCal 0.51, ECal 0.41 |
| Geant4 steps, locate after the step | 0.75 | HCal 0.54, ECal 0.21 |
| Geant4 steps, other | 0.22 | transport along the step, touchable getters |

The 1.55 is physics, and this page no longer counts it as navigation. The slab jump replaced calls only there. Its rule 3 left the walk
geometry and the Geant4 steps out of its scope.

How much of the 1.55 the jump could save, from the fenced timing of the [slab jump](slab_jump.md) page:

| Process | Mean call, ticks | Predicted call, ticks | Replaced calls |
|---|---|---|---|
| `G4GammaGeneralProcess` | 230 | 173 | 64% |
| `G4UserSpecialCuts` | 89 | 85 | 64% |

So the replaced calls hold about half of the call time, about 0.77 node-ms here. The arithmetic that replaces them takes 20% to 30% of a predicted call in
the same timing, which leaves about 0.6 node-ms, from fenced times. The three pairs measured a gain of 0.13 ± 0.19 node-ms, 0.15% of the loop.
The two differ by about 2.5 standard errors. The replacement may cost more than its fenced arithmetic, for example through the cache per walk
and the flags per slab, or the pairs fell low; this analysis cannot tell which.

The fenced timer gave 4.48 node-ms for all process calls in walks. This profile gives 2.66 for the same calls (photons 1.55, neutrons 1.10).
The ratio of 1.7 is of the size the [fence microbenchmark](slab_jump.md#what-the-fenced-timer-does-to-short-calls) shows for short calls;
the microbenchmark does not measure the penalty in the simulation.

## Exact navigation targets

From the frame split of e- and e+ (8.63 node-ms in the calorimeters), photons and neutrons:

| Part, calorimeters | e- and e+ | photons | neutrons |
|---|---|---|---|
| propagator in zero field | 4.30 | 0 | 0 |
| locate after the step | 1.43 | 0.75 | 0.23 |
| safety | 1.13 | 0 | 0 |
| step to boundary | 0.78 | 0.91 | 0.17 |
| slab walk manager, geometry | 0 | 3.18 | 0.73 |

1. The propagator in zero field, for e- and e+ in the calorimeters: at most 3.34 node-ms. The zero-field driver keeps the propagator,
   its locator and its copies of the track state. Of the 4.30 in these frames, 0.95 is the navigator and the solids, which a straight step
   still needs; 1.39 of the rest is the zero-field driver itself. The [zero-field study](zero_field_steps.md) gave at most 2.4% of the event
   loop, about 2 node-ms, by innermost function over all zero-field volumes. Both are upper estimates with different counting.
   `G4PropagatorInField::ComputeStep` is not virtual, so this needs a patch in our Geant4 build, and the state kept for short and zero
   steps has to stay the same.
2. The relocation after a step in the calorimeters: at most 2.40 node-ms, the locate row of the table above. That row also holds 0.29 of
   relocation within a volume and the start of tracks, so the part after a boundary is smaller; this profile does not separate it. Between
   two slices of an ECal or HCal stack, the next volume should follow from the stack. The [shadow test of the e- and e+ step](electron_step.md#shadow-test-result)
   found 10,712 of 102.1 million exits through a plane where the volume behind it was not the neighbour of the table, 10,309 of them
   outside the expected classes, with the cause unknown. An exact version needs that cause first. A navigator subclass can choose the volume, but `G4Navigator` keeps the point of the last locate, the blocked volume and the
   entering and exiting flags as private members (Geant4 11.3), and its next step reads them. So the code needs a patch in our Geant4
   build.

Both targets were stopped on 2026-12-12, before any timing:

| Target | Bound on the removable part, node-ms per event | Page |
|---|---|---|
| 1, propagator in zero field | at most 0.68 to 0.80 over all regions: the copies of the field track, of which several have to stay | [design and stop](zero_field_propagator.md) |
| 2, relocation | at most 1.18 over all regions and planes; about 0.5 at ECal planes inside a layer, with two Geant4 functions patched | [misses and design](relocation_misses.md) |

Both bounds come from the saved stacks of job 63038485, with inline frames. The limits above count whole frames, and most of their time is in
code an exact change keeps. For target 2 the cause of the misses was found in 16 events, and the prediction written before that run failed on
both hypotheses.

Why these should not end as the slab jump did (written before the stop):

- Their limits come from unfenced samples of whole frames. The bound of the slab jump came from a fenced timer, which gave 1.7 times the
  sampled time for the same calls. Unfenced samples still give upper limits: a change can save less than the time it removes.
- Both are meant to take out whole calls, while the slab jump put arithmetic in place of each call, at 20% to 30% of its cost. Whether a
  design can do that with the same bits is open for both.
- The first has a related timing: the null field saved 5.6 ± 0.7% of the node time on top of the zero-field driver in paired short runs
  ([field and navigation](field_navigation.md), job 62949489). That covers all charged particles in the calorimeters and the muon system,
  with changed output and earlier options, so it bounds nothing here; it shows that the propagator in zero field is time a whole run can
  lose. The second has no timing beside it.
- The number of pairs should follow from the lower end of the estimate. With the scatter of 0.38% between pairs of the slab jump, a saving
  of 0.5 node-ms (0.6% of the loop) needs about four pairs to stand at three standard errors; the slab jump had three.
- Both arms of such a timing have to be built at the paths of the compiler profile. A plugin built at another path lost the profile in its
  hottest functions and ran 2.5% slower with the same output (job 63066576). That is about 2 node-ms, the size of the savings this page looks for.

The geometry part of photons in the slab walk manager (3.18) is close to the first limit. Of it, 1.11 has no frame of the walk itself; 0.86
of that is translations, solid distances, getters and transforms, which may be walk code without its frame, and the classifier cannot tell.
Of the other 2.07, 1.24 is self time of the walk, which this
profile does not split by operation. No part of it was sized here.

## Limits

- The context pass ran the build with frame pointers, on main 48cbfd7. Since then the e- and e+ step code of the electron manager changed
  (PR 132), and the official run moved from 83.6 to 85.3 node-ms per event ([rest of Geant4](rest_of_geant4.md)). The cost of the frame
  pointers themselves was not measured.
- The tag of a sample is the subdetector of the step's start point, written at the end of the step before. A step that crosses into another
  subdetector is charged to the first.
- Field time includes the navigation that field propagation calls to find the crossing of a boundary.
- The stepping action that writes the tags is not in the official run; its 38,770 unwound samples (2.0%) are left in the total and out of
  navigation. The 80 node-ms scale assumes that the 2.6% of samples with a cut stack are spread like the others.
- The scale of 80 node-ms is the event loop of the official figure at that time (83.6).

## Reproduce

```
python3 bench/telemetry/nav_regions.py results/step-parts-2026-12-11/63035880/stacks_ctx.tsv.gz 80
python3 bench/telemetry/nav_frames.py results/step-parts-2026-12-11/63035880/stacks_ctx.tsv.gz gamma
python3 bench/telemetry/nav_frames.py results/step-parts-2026-12-11/63035880/stacks_ctx.tsv.gz e-,e+
python3 bench/telemetry/nav_frames.py results/step-parts-2026-12-11/63035880/stacks_ctx.tsv.gz neutron
```
