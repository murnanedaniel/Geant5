# Parts of a calorimeter e- and e+ step

WP10, measured on 2026-12-11 (job 63035880, pilot 63035078). This page starts two ideas of the moonshot list of Astra 6.3: a step compiled for the most frequent e- and e+ paths, and decisions in low precision certified by interval bounds. No step code is written yet. Result files are in `results/step-parts-2026-12-11/63035880/`.

## Profile with call stacks

The profile behind [what is left](what_is_left.md) lost 64% to 75% of its call stacks: whole threads, unwound from copies of the stack with the DWARF tables. The pilot ran the official build and options of main 48cbfd7 with the electron drop, at 16 x 16 x 8 events:

| perf record | Samples without an event-loop frame | Threads lost |
|---|---|---|
| 16 KiB of stack, pinned | 43% | 66 of 140 |
| 64 KiB of stack, pinned | 69% | 90 of 132 |
| 16 KiB of stack, processes free to move | 69% | 97 of 137 |

The kernel copied about 15 KiB of stack for every thread, lost or kept, so the loss comes from the unwinding in perf. We do not know why it affects only some threads. The processors have no last-branch record.

Job 63035880 builds the official build again with frame pointers (`-fno-omit-frame-pointer -mno-omit-leaf-frame-pointer`): the same compiler profile (`profile-pgo3-008bdfc7b452.tar`), link-time optimisation, options and patches, and the plugin of main. Its commit 0386e72 is no longer in the repository, so the plugin has 503 profile mismatch warnings. Frame pointers cost 0.9% in an [earlier build](telemetry.md). This build is used for the profile only, and its output was not compared with the official one.

The profile uses `perf record --call-graph fp` at 97 Hz on 64 events per process. Of 1.91 million samples, 97.3% reach the event loop, and 97.4% in the pass with the step log. The 32 threads with losses are idle ones, with 569 samples in all.

## Where a calorimeter e- and e+ step goes

e- and e+ in the ECal and HCal take 42.3% of the event-loop samples. They make 2.415 million steps per event in the step pass. We take the event loop as about 80 of the 83.6 node-ms, without start and waits. The calorimeter e- and e+ then take about 33.8 node-ms per event, or 14 node-ns per step.

Samples are sorted by a frame in the stack first (sensitive detector, stepping actions, start and end of a track, secondaries), then by the innermost function (`bench/telemetry/step_groups.py`):

| Part | Share of calorimeter e- and e+ |
|---|---|
| Multiple scattering, Urban and WentzelVI model code with its maths | 22.7% |
| Navigation and field: Transportation, relocation, safety, zero-field driver | 18.9% |
| Process frames, own code: inlined table lookups, caches, set-up of the particle change | 17.4% |
| Energy-loss fluctuations | 6.3% |
| Table lookups that are not inlined | 6.1% |
| Electron manager, own code | 4.8% |
| Sensitive detector | 4.2% |
| Random numbers | 4.2% |
| Getters of touchable, volume and material | 2.9% |
| Particle change, step and track updates | 2.7% |
| Start and end of a track | 2.6% |
| Secondaries, model sampling | 2.4% |
| Stepping actions of the window and the readout | 2.3% |
| Step log of the profile (not in the official runs) | 1.5% |

By the call below the manager (`bench/telemetry/step_parts.py`):

| Call | Share |
|---|---|
| AlongStepDoIt of multiple scattering | 21.2% |
| AlongStepGPIL of Transportation | 14.8% |
| AlongStepDoIt of ionisation | 12.8% |
| AlongStepGPIL of multiple scattering | 10.1% |
| PostStepGPIL of the energy-loss processes | 5.2% |
| PostStepDoIt of Transportation | 3.7% |
| PostStepDoIt of the energy-loss processes | 3.4% |

 About 6% of the samples have no frame of the manager, because the function was sampled before it had set up its frame; they are sorted by their innermost function only. The census of [recurring step sequences](shower_programmes.md) timed the same parts with fenced counters and differs by a few points.

### Table lookups

Counted from the Geant4 11.3.2 source, without a measurement. A step limited by multiple scattering makes 4 to 8 lookups in log-spaced tables, each without a search for the bin. The range is computed once, by multiple scattering, and ionisation reads it from its cache. The cross sections of ionisation and bremsstrahlung are cached until the energy falls by 20%. Some work is done twice in one step:

- multiple scattering computes the energy loss of the step from the stopping power when the step is above 1% of the range, or from the inverse range above a fraction `dtrl` of it. Ionisation computes the same again in its AlongStepDoIt;
- on long steps the transport mean free path at the end energy is looked up in `ComputeGeomPathLength` and again in `SampleCosineTheta`, the second time with its own logarithm.

That is 1 to 3 repeated lookups per step. Their cost is mostly inlined into the 17.4% above. The lookups that are not inlined and could repeat, `GetEnergy` and `G4PhysicsVector::Value`, take 1.2%. We put the repeated lookups at no more than about 2%, or 0.7 node-ms. A count would need an instrumented Geant4.

## Upper bound of a specialised step

A specialised step keeps the models, the navigation, the sensitive detector, the random numbers and the order of the arithmetic. What it could leave out:

| Parts | Share | node-ms per event |
|---|---|---|
| Manager own code, particle change and updates, getters, thread-local storage | 10.6% | 3.6 |
| The same, with all own code of the process frames and the lookups that are not inlined | 34.1% | 11.5 |
| The same, with the start and end of a track | 36.7% | 12.4 |

The second and third rows bound the saving from above. Most of their time is arithmetic that the step needs. We expect half of the first row and the repeated lookups, 1.5 to 3 node-ms per event. Astra 6.3 had guessed up to 6.

## Census of step paths and decision margins

Mode `census` of the electron manager (`--electron-manager census`) is the lean step with counts. In the other modes its code is not compiled in. It reads values that Geant4 has computed and draws no random number, so by construction it changes nothing. We have not compared its output with the lean mode. A path is what the manager sees: particle, region, step status, the process that defined the step, the discrete processes asked, boundary, secondaries, survival, first step, and energy above 100 MeV. With `--electron-programmes DIR` it also counts the step sequences of [recurring step sequences](shower_programmes.md).

The census ran on 16 x 16 x 16 events. It counted 545 million e- and e+ steps in 570 paths (`bench/telemetry/em_census.py`):

| Paths, by time | Share of the time of e- and e+ steps | Share of steps |
|---|---|---|
| 10 most frequent | 64.8% | 70.1% |
| 20 | 82.2% | 85.6% |
| 50 | 95.0% | 96.3% |

The paths do not see the branches inside the multiple scattering and the fluctuations, so the code paths are more than these. The census gives 1.1 million steps per event in regions named ECal or HCal, the step pass 2.4 million in calorimeter volumes, because the census counted only regions whose names start with ECal or HCal and missed the absorber regions of the electron drop, `G5AbsorberECal` and `G5AbsorberHCal`. The census code counts them since commit 6e552f0. The table above holds all e- and e+.

Share of decisions closer to a tie than a relative margin (for table bins: the distance of ln E to the edge of its bin):

| Decision | Decisions | Below 1e-5 | Below 1e-4 | Below 1e-3 |
|---|---|---|---|---|
| Shortest against second shortest proposal of the discrete processes and ionisation | 535 million | 2.9e-6 | 2.8e-5 | 2.8e-4 |
| Step against safety | 545 million | 6.2e-6 | 5.8e-5 | 5.8e-4 |
| Bin of the range table, energy before the step | 545 million | 6.0e-5 | 6.0e-4 | 6.0e-3 |
| The same, energy after the step | 445 million | 6.1e-5 | 6.1e-4 | 6.1e-3 |
| End of a step limited by geometry against the proposal of the processes | 85.6 million | 2.55% | 2.55% | 2.59% |

Almost all of the geometry ties are below 1e-12: the end on the surface and the proposal coincide. For 10.1 million steps only one process proposed a length. For 0.75 million the navigator was asked and did not limit the step, and its distance is not known.

## Idea 5 stops for e- and e+ steps

Low precision with a certified decision saves only work whose result feeds a comparison and nothing else. In an e- and e+ step the proposals feed more than the competition. The winning length becomes the step. The cross section behind each losing proposal sets its mean free path, which takes the number of interaction lengths left down at the next step. These have to stay in double precision for the output to stay identical, so certified decisions leave nothing of size to save in these steps, even though more than 99.99% of the competitions, safety tests and bins are far from a tie at 1e-5.

## Prototype of the specialised step

Approved by the coordinator on 2026-12-11 after a review by Astra 6.3 (`/pscratch/sd/d/danieltm/geant5_wp10/astra_ep_out.md`). Written before any timing job.

The steps:

1. The census mode against the official options bit for bit (`bench/jobs/programmes_node.sh`), with the census again: regions with ECal or HCal anywhere in the name, fenced time stamps, and a count of the lookups that msc and ionisation make with the same arguments in one step.
2. Tests of the replay (`bench/jobs/trace_tests_node.sh`). The trace now also hashes the couple, the touchable history with copy numbers, the step control flag, charge, mass, weight, local and proper time and polarisation of both step points, the interaction lengths left of every discrete process, and the parent and weight of the secondaries. Two lean runs have to give equal records. Three faults at a fixed step have to be refused at that step: the kinetic energy one ulp up, one extra random number, and the interaction lengths left of a process one ulp up. Each fault has to print that it changed something. The traced steps have to reach positrons, steps at rest, annihilation, the 100 MeV limit from above, boundaries, bremsstrahlung, ionisation, msc and secondaries.
3. A specialised step in the plugin only, with no change to Geant4. Guards: the left-out flags of the track, the exact classes and order of the processes, no user limits. It calls the processes directly, keeps the particle changes, and covers the most frequent path first: e- in the calorimeters, step limited by msc, track alive. Then the replay against the lean step, 256 golden events and 4,096 new ones, and timing side by side.
4. The rule below.

Prediction: the first path saves 0.1 to 0.4 node-ms per event. Over all paths that pass the guards, which hold 73.8% of the time of e- and e+ steps, that would be 0.3 to 1.2 node-ms.

Gate before step 3 (coordinator, 2026-12-11), fixed before the counts of job 63045043 exist. The bound over all paths that pass the guards is B = 2.6 E + 2.1 R node-ms per event. Here 2.6 node-ms is the time of the manager's own code and the getters in the steps of e- and e+ in the calorimeters, from the parts table. E is the share of those steps' time on paths that pass the guards, from the fenced census. The out-of-line lookups take 2.1 node-ms. R is the share of steps with at least one repeated lookup, (dedx_twice + inverse_range_twice + end_mean_free_path_twice) / steps from the `G5_EM_CENSUS lookups` line. Both terms are upper limits: the prototype cannot remove all of the manager, and a repeated lookup is only part of the lookup time of its step. If B is under 1 node-ms we stop and write it up without a prototype; at 1 node-ms or above, step 3 goes ahead.

Stop rule (Astra 6.3): stop this approach if the first path saves less than 0.25 node-ms per event, or if the saving scaled to all paths that pass the guards is less than 1 node-ms. The scaling multiplies the measured saving by the time of those paths over the time of the first path in the census. The saving counts only with identical output first, and in timing pools on two nodes, side by side in both orders. A lookup shared through a Geant4 hook and a rewrite of the particle changes come back to the coordinator after step 4. Each would need a new official build and compiler profile.

## Result of the prototype

The census of job 63045043 gives E = 0.833 and R = 0.700. So B is 3.6 node-ms, and step 3 went ahead. E includes e+ steps. With e- steps alone it would be 0.629 of the ticks of e- and e+ steps in the calorimeters, and B would still be above 1 node-ms. The census mode left the output of 256 events bit-identical to the official options. The most frequent path (e- in the ECal, step limited by msc, track alive, eBrem and eIoni asked) holds 30.4% of the time of e- and e+ steps in the calorimeters. Over all e- and e+ steps, 21.8% take the stopping power twice, 20.0% the inverse range twice, and 28.2% the inverse range three times and the end mean free path twice. In 30.0% no lookup is repeated.

Mode `direct` of the electron manager (`--electron-manager direct`) is the lean step with calls by class instead of through the virtual table, in every e- step that passes the guards: no user limits in the volume, all discrete processes but eBrem and eIoni left out, and the exact classes of the processes and of their particle changes checked at the start. It covers more than the first path, so its saving mixes that path with the others.

Identity, all against the lean step with the official options (`results/step-parts-2026-12-11/ep5_63060289`, `ep6_63062747`):

| Test | Events | Result |
|---|---|---|
| Step replay, direct against lean | 24 golden | equal records in all 24 |
| Whole events, 16 x 16 | 256 golden | bit-identical |
| Whole events, 16 x 16 | 4,096 new (runs 1010 to 1016) | bit-identical |
| Faults refused at the step they were put in | 24 golden per fault | 24 of 24 for energy, random number and interaction length |

The faults went into e- steps only. In the first version of the test they went into e+ steps as well. A random number taken in one particle then shifts the later steps of the other particle of the thread, so the e+ file could differ before its own fault step.

The share of the event loop subtracts one start-up cost, the mean of the runs with no event of both modes. With a start-up mean per mode, the cycles give +0.07 node-ms instead of -0.04, and neither resolves a saving.

Cost per step, from 64 pairs of one-thread runs of 4 golden events each, lean and direct on two cores of one CCX, under `perf stat` (`bench/jobs/step_cost_node.sh`, job 63062747). The parser of that job dropped the cycles line, so cycles come from instructions over the printed instructions per cycle, which has two decimals (`salvage.py` in the result dir). The intervals are 2 SE over the pairs.

| Measure | Saved per eligible e- step | Saved at 83.6 node-ms |
|---|---|---|
| Instructions | -93 ± 24 | -0.13 ± 0.03 node-ms |
| Cycles | 18 ± 231 | -0.04 ± 0.53 node-ms |
| CPU time | | -0.11 ± 0.56 node-ms |

There are 2.0 million eligible e- steps per golden event. Mode direct runs more instructions per step than lean, and its cycles and CPU time cannot be told apart from lean at this precision. The plugin is built with the compiler profile of the official configuration, which was trained without mode direct, so its new code has no profile. This may explain part of the extra instructions; we have not tested that.

Mode direct covers all eligible e- steps, so a saving on the first path could be hidden by a cost on other paths. The interval of the cycles still includes a saving of 0.25 node-ms, and the timing pools on two nodes that the stop rule names were not run. Stopped by the coordinator on these numbers: the extra instructions cost 0.13 ± 0.03 node-ms per event, and the cycles resolve no saving. The coordinator judged that more pairs would not change the decision. No whole-event timing job was run. A lookup shared through a Geant4 hook and a rewrite of the particle changes are left to the coordinator. Each would need a new official build and compiler profile.

## Ceiling of a shared lookup

A Geant4 hook could keep the result of a table lookup for the rest of a step and give it back when msc or ionisation asks again with the same arguments. It returns the value only for bitwise equal arguments, and these lookups are pure functions of the table and the argument, so the results would stay bit-identical. Before any design, the coordinator asked for the ceiling from the samples we already have (`bench/telemetry/lookup_ceiling.py`, `results/step-parts-2026-12-11/63045043/lookup_ceiling.txt`).

Two of the repeated lookups are seen as calls of their own in the samples of job 63035880, in e- and e+ steps of all regions. The others are inlined. The cost of one seen call is its samples over the fewest calls it can be in the census of job 63045043. The inlined copies are priced at the cost of a seen call of the same lookup, and the stopping power, never seen alone, at the cost of the mean free path. Those prices are estimates, so the sum is an estimate of the ceiling and not a strict upper limit.

| Lookup | Seen in samples | Removable, estimate | node-ms per event |
|---|---|---|---|
| Inverse range (`G4VMscModel::GetEnergy` in `SampleScattering`) | 7,581 | 12,013 | 0.50 |
| Mean free path at the end of the step (`ComputeGeomPathLength`) | 5,746 | 5,746 | 0.24 |
| Stopping power at the start of the step | none | 4,449 | 0.19 |
| Sum | | | 0.93 |

The census counts no step with the geometric path and a short energy loss, where the inverse range would be repeated twice more. The range at the start of the step is cached by Geant4 already. The cache itself has a cost, which is left out. Stopped by the coordinator on these numbers: the estimate is under the 1 node-ms set for a design and leaves out the cost of the cache itself. The coordinator judged that a build without inlining of these calls would not change the decision.
