# A truth record that stops at the calorimeter entry

WP2, idea P14 of the [register](../ideas.md), for [decision 0009](../decisions/0009-scope-of-shortcuts.md). Measured
on 2026-12-09 on Perlmutter CPU nodes with the golden ttbar events at pileup 0. The decision asks what such a
record saves on the CPU. The dataset does not adopt it ([outcome](../decisions/0009-scope-of-shortcuts.md#outcome-for-the-truth-record), 2026-12-10).

On this workload the screens resolve no saving of Geant4 CPU. It removes 73% of the particles and 10% of the Geant4 output, and
it makes the published truth tables about half as large.

## Definition

A particle made by Geant4 is recorded only if it was born inside the entry cylinder, r up to 1,250 mm and |z| up to
3,200 mm. These are the inner faces of the ODD barrel and endcap ECal. Generator particles are always
recorded. A hit of a particle without a record is linked to its nearest recorded ancestor.

There are two versions, because showers send particles back into the tracker:

- `none`: nothing born outside the cylinder is recorded.
- `backscatter`: a particle born outside is also recorded if it enters the cylinder and left a hit in a detector
  of tracker type.

We recommend `backscatter` for any further use. The reason is in the next section.

## Offline projection first

`bench/truth/calo_truth_cut.cpp` removes the records from stock Geant4 files. We ran tracking, Pandora, the tables
and packaging on the cut and the uncut files of 256 events (jobs 62932471 and 62933215). The offline tool uses the
envelopes of the four calorimeters in place of the cylinder, and also removes the descendants of a removed
particle. No stage failed in either version.

| Output | Every calorimeter-born particle removed | Those with an inner tracker hit kept |
|---|---|---|
| Calorimeter clusters, particle-flow objects, generator particles | identical | identical |
| Tracks | majority particle id | majority particle id |
| Truth tracks | 12,639 become 12,493; fits change | particle id only |
| Vertices | truth matching changes for 155 of 339 | a truth vertex number |
| Calorimeter cells | particle ids, merged contributions | the same |
| Truth particles | rows removed, ids renumbered | the same |

Particle ids are row numbers in the Geant4 particle list, so they change for every particle once rows are removed. In
the first version the hits of a back-scattered particle go to the particle that entered the calorimeter. Truth
tracking then fits hits of several particles as one track, and the mean chi2 of the truth tracks rises from 447
to 3,818. In the second version all fitted quantities of the truth tracks are identical.

A calorimeter cell stores one contribution per particle. Contributions that now share an ancestor are merged in the
tables. The first version goes from 12.5 to 8.3 million, with the same summed energy.

## The handler

The particle handlers of the DD4hep fork do not offer this record. `Geant4FullTruthParticleHandler`, which we run,
keeps every calorimeter particle above 0.1 GeV that made a hit. `Geant4TCUserParticleHandler` drops calorimeter particles, and also
tracker particles below the threshold that made hits. `bench/plugin/src/Geant5CaloTruth.cpp` has the rule of the
first handler with the new condition in front, selected with `G5_CALO_TRUTH`.

Checks on 256 golden events, on the profile-guided build with TLS preload:

- With the new condition off, the output is bit-identical to the stock handler (jobs 62933674 and the gate of
  `results/build-level-2026-12-09/62934558/`).
- `bench/truth/handler_check.py` builds the expected `backscatter` record from the stock file alone and compares
  every link. No expected particle is missing, in the one-thread gate and in a gate at 16 x 8 threads (job 62937220).

| Job 62937220, 256 events each | One thread | 16 x 8 |
|---|---|---|
| Particles, stock | 1,977,832 | 1,955,338 |
| Particles expected | 535,132 | 532,270 |
| Particles written by the handler | 535,164 | 532,311 |
| Links to inner tracker hits that differ | 0 | 0 |
| Links to muon hits that differ | 202 | 251 |
| Links to calorimeter contributions that differ | 235 | 263 |

Every link that differs points to one of the extra particles, 32 of them in the one-thread gate. We
traced these 32 with `bench/truth/handler_extras.py`. All are electrons or positrons below 0.1 GeV, born inside the
cylinder, that made calorimeter hits. At the end of the event DD4hep merges such a particle into its parent, unless
it has the flag for a hit in a tracker-type detector. A particle without a record passes its hit flags on to its nearest
recorded ancestor. With the new condition the shower particles that hit the muon system have no record, so the flag
reaches these electrons and they stay. In the stock record their hits are linked to the parent. We read this from
`Geant4ParticleHandler::end` and `recombineParents` of the fork, and all 32 fit it. At 16 x 8 one of the 41 extra
particles has another reason: it was born outside, came into the cylinder, hit the muon system and no inner tracker
volume. The expected record needs an inner tracker hit there, the handler a hit in any tracker-type detector.

- Geant4 can suspend a track and resume it later. A test suspends tracks 60,697 times in two events, with
  the stock handler and with ours. All particles and links are as expected
  (`results/build-level-2026-12-09/suspend_login/`).

What the gate sees change by construction: the particle collection with its parent and daughter lists, the
particle links of every hit collection, and the `producedBySecondary` bit of hits whose link moved. In `backscatter` the six inner
tracker collections and their links to particles keep their content. Hit positions, times and energies are identical in both.

The stages after Geant4 were then run on the output of the handler (job 62936159, the same 256 events). The list
of what differs is that of the offline projection with inner tracker hits kept. Every fitted quantity of the published truth
tracks is identical, and so are the classification, contamination and match ratio of the vertices. The truth
vertex number changes, and with it the truth residuals in the ACTS vertex performance file.

| 256 events, MB | Stock | `backscatter` |
|---|---|---|
| Geant4 files | 1,588 | 1,426 |
| Published truth tables | 227 | 101 |
| Published reco tables | 409 | 369 |

Tracking used 1.99 CPU-s per event in place of 2.43 with this record. The two arms shared the node, so this is
indicative. The particle writer takes most of the tracking time (R01 in the register) and has fewer particles to
propagate. We expect that to be the reason, and did not isolate it.

## Cost on the CPU

| Against the stock handler | `backscatter` | `none` |
|---|---|---|
| Event CPU, one thread, 224 pairs of events, log ratio | -0.0004 (0.0013), +0.0031 (0.0006) | -0.0029 (0.0006) |
| The same for the control with the stock rule | -0.0020 (0.0007) | |
| Loop CPU-s per event at 16 x 8, two pools each (stock 22.36, 22.17) | 22.26, 22.26 | 22.24, 22.13 |
| Summed peak RSS at 16 x 8, GiB (stock 71.0, 71.9) | 70.6, 70.6 | 69.5, 71.6 |
| Geant4 output, MB per event (stock 6.07) | 5.48 | 5.47 |

The pools at 16 x 8 ran one after the other on one node, with 1,024 events each. Two jobs ran them in opposite
order (62933674 and 62934404). The first job, and the gate of `none` (62933672), had an earlier form of the
`backscatter` rule that asked the particle to end inside the cylinder. The paired timing in the first row has the
final form. Its second value (62937220) is for the handler that is safe for suspended tracks,
with bit-identical output to the first (62934558). The
control does the same work as the stock handler and still differs by three standard errors, so differences of 0.2% to
0.3% are not resolved here. These are screens, and no ledger row is added.

The register expected more, because truth and end-of-event work are 11% of Geant4. A function profile of this build
(job 62935811, 64 events) shows where it is:

| Function, share of cycles in the loop | Stock | `backscatter` |
|---|---|---|
| `Geant4ParticleHandler::end`, once per track | 2.63% | 2.55% |
| `rebaseSimulatedTracks`, once per event over all tracks | 0.64% | 0.60% |
| `Geant4ParticleHandler::begin`, once per track | 0.13% | 0.13% |
| the user handler (the fork's, or ours) | 0.09% | 0.20% |

The cost is one entry per track in a map from track to recorded ancestor, whether or not the track has a record.
A shorter record leaves that map as it is. The time is open to X19, dense arrays in place of the map, which would
keep the output bit-identical. The three `Geant4ParticleHandler` functions have 3.4% self time. That is the size of the
target, and no bound on the gain: part of it is other work, and the allocator and tree calls made from them are not
in it.

