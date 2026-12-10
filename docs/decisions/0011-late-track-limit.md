# 0011: Geant4 stops late tracks in new productions

Status: pending. Not in force until this record and the text for the dataset card below are adopted. Date of the PI's answer: 2026-12-10. Decided by:
Daniel Murnane (PI).

## Context

Decision [0010](0010-readout-window.md) sets a readout window of 25 ns and allows Geant4 to stop tracks past it. It also says that a
limit is accepted only if it passes the physics gate at full size. The limit didn't pass it in that sense. The gate was run with the limit
alone (`--late-limit 25.5`), before the rule for unfinished hits existed:

| Gate of 80 runs, 102,400 paired events, limit alone | Pass | Fail | Unresolved at 0.1% |
|---|---|---|---|
| truth rule of decision 0010 | 18 | 1 | 47 |
| particles recorded for a late hit removed from both samples | 19 | 0 | 47 |

The one failure is the number of truth particles. Some particles are born inside the window but are recorded only because of a later
hit, and they disappear when late tracks are stopped.

The PI was asked on 2026-12-10 about this loss and about the unresolved quantities, and answered "If astra is on board, I'm on board." Astra is
the external reviewer. It asked for three conditions, and the first one failed for the limit alone. Its vote is now a yes for the limit with the rule `hit`, once
this record and the dataset card are adopted.

## Decision

1. New ttbar productions in the Open Data Detector run Geant4 with `--late-limit 25.5 --late-finish hit` and `--readout-window 25`. A track past 25.5 ns is
   stopped. If it still has an open tracker or muon hit from before the limit, it is stopped when DD4hep has closed that hit. `--late-defer` stays off.
2. The readout window includes its edge: a retarded time of exactly 25 ns is kept.
3. Truth particles that stock Geant4 records only for a hit past the window leave the dataset. This loss is accepted.
4. The gate outcome of 19 pass, 0 fail and 47 unresolved is accepted and carried over from the limit alone to the limit with the rule. This
   replaces the last condition of decision 0010 for this change only.

Existing datasets don't change. Other processes and other detectors aren't covered.

## Why the unresolved quantities are accepted

The retarded time t - r/c doesn't decrease along the path of a particle, or from it to its secondaries. So what happens past 25.5 ns
can't cause anything inside 25 ns. This also holds for tracks at rest, for curved and inward-going tracks, and for the spread of the primary vertex. Two things
in the simulation need more than this argument.

The first is the end point of a step. Geant4 computes the time from the straight length of the step, and multiple scattering then moves the end point. The retarded time can fall back a little.
At the limit this was seen for one electron in an absorber plate in 1,024 events, by 0.0004 ns. The limit is 0.5 ns wider than the window.

The second is the merged hit. DD4hep can add a late deposit to a hit that began earlier, and this changes a hit inside the window. The limit
alone cut 48 such hits in 1,024 events. With the rule `hit` the same test finds none, and this is why the review carries the gate over.

What remains is the sequence of random numbers, which differs for the other tracks. Unresolved means that the sample is too small for a threshold of 0.1%. A
larger one wasn't asked for. The widest intervals, all measured with the limit alone, are:

| Quantity | Shift (%) | Two standard errors (%) |
|---|---|---|
| mean residual of z0, relative to the mean absolute residual | +0.200 | 0.303 |
| the same for q/p | +0.187 | 0.315 |
| the same for theta | +0.200 | 0.220 |
| calorimeter energy, detector 11 | +0.130 | 0.153 |
| tracker simhits from 24.5 to 25 ns (not a gate quantity) | +0.50 | 0.52 |

The largest end point of an interval in the gate is 0.503%, for z0. It holds for that quantity alone and isn't a bound on all quantities together. The interval
of the last row is outside the gate and reaches 1.02%.

## Conditions before the switch

| Condition of the review | State |
|---|---|
| 1. Merged hits near the window, on 1,024 events with the rules of the hit writer. No tracker hit and fewer than 0.1% of the muon hits inside the window may be affected ([criteria and results](../benchmarks/readout_window.md)) | limit alone: failed with 21 tracker hits and 27 muon hits. Rule `visit`: failed with 21 tracker hits. Rule `hit`: passed with none in either system (job 62960231). In a run with the limit, every track stops where the rule says |
| 2. This record and the text for the dataset card | open until both are adopted |
| 3. Output of the production configuration: the limit and the window are on, every link resolves, and every cell has the sum of its contributions | passed with the rule `hit` on 256 golden events (job 62959729). The collection ids of all links are right |

The run of condition 3 had the window inside the Geant4 job and the truth record in arrays. An earlier version crashed with this combination. The [correction](../benchmarks/readout_window.md) is in main.

## What users lose

| Per event, mean of the 80 runs of the gate, limit alone | Stock Geant4, all times | With the limit |
|---|---|---|
| truth particles | 7,613 | 7,258 |
| tracker and muon hits | 7,204 | 6,592 |

Of the particles that leave, 306 per event are born past the window. The other 49 are born inside it and recorded only for a late hit. These are
means of that sample.

## Evidence

| Question | Evidence | Configuration | Result |
|---|---|---|---|
| Does the limit change a hit inside the window? | 1,024 events of stock Geant4, each hit compared with what the rule leaves of it | rule `hit` | no hit differs in energy, time, position or path length |
| Does stopping late tracks change the published tables? | [test value by value](../benchmarks/late_track_test.md), 4,352 events, against late tracks tracked last | limit alone | every reconstructed value is the same. The differing columns hold truth particles or their links |
| Do the distributions agree with stock Geant4? | gate of 80 runs | limit alone | see above |
| How much more has to be tracked? | the same 1,024 events | rule `hit` | 280,814 steps more in 11.6 billion (0.0024%) |
| What does it save? | [long run](../benchmarks/readout_window.md), one node per build | limit alone, earlier build | 183.5 to 141.6 node-ms per event |

## What stays unknown

- Late tracks last against the order of stock Geant4 was not compared directly. The decision doesn't rest on it, because the
  production never puts a track aside.
- The share of added steps says how small the change is. It isn't a bound on a shift of a distribution.
- The time per event with the rule `hit` isn't measured yet.
- The end of a particle can't be checked one by one, because the file has no end time.
- Why a single particle is missing isn't known. In the value by value test with the limit alone, 20 are left in the 256 golden events after the particles recorded for a late hit are
  removed from both samples.

## What would change our mind

A use of the dataset that needs late hits or late particles, a quantity of the gate that fails in a larger sample, or a reconstructed
value that differs in the test value by value.

## Text for the dataset card

> This dataset differs from Release 1 in its definition. It has a readout window, and Geant4 stopped late tracks. All times below
> are retarded times t - r/c. Here t is the global time of the simulation, r the distance from the detector origin and c the speed of light.
>
> #### Which particles Geant4 followed
>
> A particle born later than 25.5 ns, at its own place and time, wasn't followed. A particle that passed 25.5 ns was followed to the end of that step and then
> stopped. If it still had an open tracker or muon hit from before, it was stopped when that hit was closed. The energy that a stopped particle
> still had isn't deposited.
>
> #### Hits
>
> A tracker hit, a muon hit or a calorimeter contribution is kept when its stored time is at most 25 ns. For a contribution the position is the centre of the cell.
>
> A tracker or muon hit is merged from the steps of one particle above 1 keV. Its time is the mean over the steps, weighted with the energy, and its position is half way
> between the first and the last point. If the particle leaves the sensor in a step below 1 keV and comes back, the hit goes on. Parts of a kept hit can therefore lie past the window.
> Such hits are complete, as in a simulation without the limit. In a test on 1,024 events no hit inside the window was changed, added or lost, in
> the tracker or in the muon system. The reconstructed tables hold no muon hits.
>
> #### Truth particles
>
> All generator particles born at 25 ns or earlier are kept. A particle made in the simulation is kept when it was born at 25 ns or earlier and DD4hep recorded it. DD4hep
> records it for its energy or for a hit it made, and the hit can be late if it belongs to a track that was completing an earlier one.
>
> Compared with a simulation without the limit, particles that would be recorded only because of a later hit are missing. In the test sample they were about 49 per event, on top of the 306 born past
> the window. To make a sample without the limit comparable, keep a simulated particle only in these cases:
>
> - it made a tracker or muon hit inside the window, wherever it was born
> - it was born in the tracker volume (r at most 1,080 mm, |z| at most 3,030 mm), and it has a calorimeter contribution inside the window or more than 100 MeV
> - it was born outside that volume, and it has a calorimeter contribution inside the window and more than 100 MeV
>
> This is an approximation, because a contribution can come from a secondary that wasn't recorded. Counts of secondary particles and
> decay chains aren't complete and can't be compared directly with Release 1.
>
> #### Links
>
> Particle ids are numbers within one event, and they differ from those of a simulation without the limit. If the particle of a hit or of a calorimeter contribution isn't in the dataset, the
> link goes to its nearest recorded ancestor, counted in generations. Of several at the same distance it is the first in the record. Every hit has such an ancestor, because
> the production stops with an error otherwise. A particle keeps its recorded parents. Only if it lost all of them, it is linked to its nearest recorded ancestors, so `parent_id` can skip a
> generation. `parent_id` names only the first parent. The numbers of truth vertices can differ as well.
>
> #### End of a particle
>
> For a stopped track the end point, the end momentum and the simulator status describe where it was stopped. The end
> point can lie past the window, and far past it if the particle was completing a hit. No flag marks the time limit.
>
> #### Calorimeter energy
>
> The energy of a simulated cell is the sum of its kept contributions in their stored order, rounded to single precision. Cells without any are removed. Deposits of two
> particles can become one entry of their common ancestor.
>
> The digitisation has its own window of 10 ns. It takes the time and the energy of the first stored contribution, whatever its time is. It adds the energy of each later contribution
> inside the 10 ns, and the earliest time counts. The cell is kept if this time is below 10 ns. Digitised energies therefore differ from the sums of the simulated cells, and both can
> differ from Release 1.
>
> #### Validation
>
> The limit was compared with stock Geant4 in 80 runs with 102,400 pairs of events. Of 66 quantities, 19 pass, none fails and 47 are unresolved at a threshold of
> 0.1%, which means that the sample was too small to decide. This comparison removed the particles recorded for a late hit from both samples. It was made before the rule that completes open hits was added. The
> unresolved quantities were accepted because a late track can't cause anything inside the window, and because the hits merged across the limit passed their own test.
>
> The dataset isn't suited to studies of late neutrons or of delayed signals.
