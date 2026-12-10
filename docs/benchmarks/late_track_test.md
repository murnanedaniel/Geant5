# The time limit against late tracks tracked last

The limit stops every track after 25.5 ns of retarded time ([readout window](readout_window.md)). In the gate of 80 runs
47 of 66 quantities stay unresolved, because the two samples have different random numbers. Here both samples have the
same ones, so we can compare every value.

## The two samples

| | Reference | Candidate |
|---|---|---|
| tracks past 25.5 ns | put aside and tracked after all others (`--late-defer`) | stopped (`--late-limit 25.5`) |
| all other tracks | same order, same random numbers | same order, same random numbers |
| after Geant4 | 25 ns window, digitisation, ACTS, Pandora, tables | the same |

Both run on the full build stack with a seed per event, 16 processes x 16 threads, without the slab walk. Events have the same
numbers in both, so every later stage gets the same seeds. `bench/jobs/defer_chain_node.sh` runs the test.

Two statements are needed for the limit, and they rest on different evidence:

1. With the late tracks tracked last, stopping them changes no reconstructed value inside the window. This page tests it
   value by value.
2. Tracking late tracks last gives the same distributions as stock Geant4. This is an argument about the order of tracks,
   and the gate of 80 runs is its statistical check.

## Statement 1: what is identical

We compared all 198 columns of the published tables, event by event and bit by bit. We did this for the golden
events (job 62949656) and for 4,096 new ones (job 62951803). The table holds for both.

| Table | Columns the same in every event | Columns that differ | Reason |
|---|---|---|---|
| `calo_clusters` | 6 | 0 | |
| `pfos` | 10 | 0 | |
| `generator_particles` | 21 | 0 | |
| `tracks` | 30 | 1 | ids shift: `majority_particle_id` |
| `truth_tracks` | 30 | 1 | ids shift: `majority_particle_id` |
| `tracker_hits` | 23 | 1 | ids shift: `particle_ids` |
| `tracker_simhits` | 14 | 1 | ids shift: `particle_id` |
| `calo_cells` | 7 | 2 | link moved to an ancestor: `contrib_particle_ids`, `contrib_energies` |
| `vertices` | 21 | 1 | other: `truth_vertex_secondary`, the number of a truth vertex |
| `particles` | 0 | 29 | 19 columns: the row of a particle recorded only for a late hit is missing, and all other rows are the same (ids shift in `particle_id`). 3 columns: link moved (`parent_id`, `parent_ids`, `daughter_ids`). 7 columns: other, the end of a particle (`endpoint_*`, `simulator_status`) |
| all | 162 | 36 | no difference without one of these reasons |

So every reconstructed value is identical in all 4,352 events: hits, cells, clusters, tracks, vertices and particle-flow
objects. The columns that differ hold truth particles or links to them.

| How often | 256 golden events | 4,096 new events |
|---|---|---|
| particles only in the reference | 12,360 | 201,267 |
| particles only with the limit | 0 | 0 |
| cells with a link that moved | 482 | 7,221 |
| cells in which two deposits became one | 54 | 940 |
| particles with another parent | 277 | 4,367 |
| particles with another end | 5,202 | 83,206 |
| vertices with another truth number | 5 | 107 |

`bench/window/diff_summary.py` prints these tables from the files in `results/late-track-test-2026-12-10`. They name the column,
the event and the number of entries of every difference except the missing rows, the shifted ids and the ends of the particles.

### The reasons

| Reason | Checked how |
|---|---|
| a particle recorded only for a late hit | the rule of decision 0010 keeps it in the reference. With the limit the late hit doesn't exist, so the particle isn't recorded. All other particles have the same birth values in both samples |
| ids shift | the ids number the particles of an event. They are the same after a translation from one sample to the other |
| link moved | the deposit, parent or daughter belonged to such a particle. It now points to the nearest relative that both samples have. Deposits of one particle in one cell are one entry, so `contrib_energies` can merge two of them. Their sum is the same to one part in a million, the precision of the file |
| end of a particle | other: the limit stops the track earlier, so end point, end momentum and status differ. The file has no end time, so we can't check for each particle that its track was late |
| number of a truth vertex | other: the number counts the particles before it. It is lower by at most the number of particles that are missing |

The particles recorded only for a late hit come from the truth rule of decision 0010. With `readout_window --keep-rule` on both
samples almost all of them leave:

| 256 golden events | Rule of decision 0010 | `--keep-rule` |
|---|---|---|
| particles only in the reference | 12,360 | 20 |
| events with such a particle | 256 | 19 |
| columns the same in every event | 162 | 164 |
| cells with a link that moved | 482 | 41 |
| particles with another parent | 277 | 1 |

### The Geant4 files

We also compared the 37 collections of the Geant4 files inside the window bit by bit. In 4,351 of the 4,352 events all hits,
cells and contributions are identical, with their order. Only the particles and the links to them differ.

In one event a single hit of the muon endcap differs. We ran its file again to print the hit (job 62952261, event 325):

| Hit 279 of 842 | Late tracks last | With the limit |
|---|---|---|
| energy (keV) | 2.196 | 2.181 |
| time (ns) | 53.5795 | 53.5767 |
| path length (mm) | 2.49 | 2.33 |

This fits a track that crosses 25.5 ns while its hit is open. DD4hep closes the hit only when another track makes a step in
the same detector. The track that was put aside last is the first to resume. If no other track has made a step in that
detector, the old hit goes on as in stock Geant4, and only the limit cuts it. We didn't trace the steps of this track.

| Step of the argument | Source |
|---|---|
| a step of another track closes the hit | DD4hep, `plugins/Geant4TrackerWeightedSD.cpp` 325 to 327 |
| the waiting tracks go to the main stack in their order | Geant4, `event/src/G4TrackStack.cc` 51 to 58 |
| the last one on the stack is tracked first | Geant4, `event/src/G4StackManager.cc` 185 and 215 |

### What this doesn't show

- The order of tracks in the reference is not that of stock Geant4. This is statement 2.
- DD4hep closes a tracker hit when another track makes a step in between. A track that is put aside starts a new hit when it
  resumes, so a hit with steps on both sides of 25.5 ns is cut in both samples, with rare exceptions like the one above. We measured this in stock Geant4 on 1,024
  events: no tracker hit inside the window changes. In the muon system 17 hits change and 14 are added
  ([readout window](readout_window.md)). The published tables hold no muon hits.
- A fault in the choice of late tracks would be the same in both samples. The gate covers it.

## Statement 2: the order of tracks

We read the code of Geant4 11.3.2 and of the pinned DD4hep for anything that one track leaves behind for the next one. Paths
are below `source/` of Geant4 and `DDG4/` of DD4hep.

### Only the random sequence

| What | Source | Can it change a distribution? |
|---|---|---|
| random engine | one sequence per event | no: every track takes the next independent numbers |
| second value of a Gaussian pair, kept for the next call | `externals/clhep/src/RandGauss.cc` 48, 49, 66 to 69, 86, 87 | no: the two values of a pair are independent. It isn't used in this setup either: `G4RandGauss` is `RandGaussQ` (`global/HEPRandom/include/Randomize.hh` 47), which takes one random number per call and keeps nothing (`RandGaussQ.icc` 33 to 37) |
| the same in the ABLA and INCL models | `processes/hadronic/models/abla/src/G4Abla.cc` 12333 to 12355, `inclxx/utils/src/G4INCLRandom.cc` 144 to 157 | no, for the same reason. Neither model is part of FTFP_BERT |

### Remembered results

| What | Source | Can it change a distribution? |
|---|---|---|
| last momentum and cross section per isotope, CHIPS elastic | `processes/hadronic/cross_sections/src/G4ChipsProtonElasticXS.cc` 197 to 203 | no: used only for exactly the same momentum |
| CHIPS tables, filled up to the highest momentum so far | same file 266 to 270, 567 to 597 | no: a table entry depends on its own position only (line 580) |
| CHIPS threshold of an isotope, set at the first call if the cross section is zero | same file 218 to 229 | in principle. It needs a cross section of zero, and we found none (test below) |
| last element and energy, electronuclear | `G4ElectroNuclearCrossSection.cc` 2269, 2301 | no: used only for exactly the same element and energy |
| last momentum, quasi-elastic | `processes/hadronic/models/quasi_elastic/src/G4QuasiElRatios.cc` 167, 614, 650 | no: exact match. FTFP_BERT doesn't switch this channel on (`G4HadronPhysicsFTFP_BERT.cc` 90) |

`bench/window/cache_order.cc` tests the first four rows. It asks for 4,400 cross sections per class in three orders, with
new objects each time. The eight CHIPS elastic classes and the electronuclear one return the same bits in all orders, and so
does the sampled momentum transfer. No CHIPS cross section is zero.

### State that is cleared for every track

| What | Source |
|---|---|
| every process is told about the new track | `tracking/src/G4TrackingManager.cc` 121 |
| interaction lengths and the last cross section, electromagnetic | `processes/electromagnetic/utils/src/G4VEmProcess.cc` 338 to 344, `G4VEnergyLossProcess.cc` 545 to 551 |
| the same, hadronic | `processes/hadronic/management/src/G4HadronicProcess.cc` 267 to 273 |
| step limits of multiple scattering | `processes/electromagnetic/standard/src/G4UrbanMscModel.cc` 419 to 430 |
| safety, looper counter and step estimate in the field | `processes/transportation/src/G4Transportation.cc` 785 to 830 |

A track that resumes passes through the same resets. Its interaction lengths are sampled again, which is allowed because
the distance to the next interaction has no memory.

### Track numbers

| What | Source | Effect |
|---|---|---|
| biasing of primary tracks | `G4VEmProcess.cc` 350, 386; `G4VEnergyLossProcess.cc` 562, 631 | asks only whether the parent is 0. The order doesn't change that, and biasing is off |
| merging of steps to a tracker hit | `plugins/Geant4TrackerWeightedSD.cpp` 170, 171 | depends on the order: the cut hits described above |
| truth record | `src/Geant4ParticleHandler.cpp` 211 to 228, 399 to 405 | a track that resumes continues its old record |
| ids of particles, order of hits and contributions | order of tracking | follow the order of the tracks. Tracks before the limit keep their order among themselves |

So we found no physics process that depends on the order of the tracks beyond the random sequence, and one DD4hep action that
does. This comes from reading the code and from the test of the remembered cross sections. It isn't a proof for all of
Geant4. The check on the result itself is the gate of 80 runs.

## What rests on what

| Claim | Evidence |
|---|---|
| with late tracks last, stopping them leaves every reconstructed value unchanged | identical values on 4,352 events |
| the truth columns that differ do so for the reasons above | a check of every differing entry, apart from the end of a particle |
| late tracks last is equivalent to stock Geant4 | the argument on this page, plus the gate of 80 runs |
| hits cut at 25.5 ns | the separate measurement in stock Geant4 |
