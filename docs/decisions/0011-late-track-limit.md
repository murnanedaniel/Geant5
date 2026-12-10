# 0011: Geant4 stops late tracks in new productions

Status: pending. Not in force until the review accepts the rule for unfinished hits. Date of the PI's answer: 2026-12-10. Decided by:
Daniel Murnane (PI).

## Context

Decision [0010](0010-readout-window.md) sets a readout window of 25 ns and allows Geant4 to stop tracks past it. It also says that a
limit is accepted only if it passes the physics gate at full size. The limit didn't pass it in that sense:

| Gate of 80 runs, 102,400 paired events | Pass | Fail | Unresolved at 0.1% |
|---|---|---|---|
| truth rule of decision 0010 | 18 | 1 | 47 |
| particles recorded for a late hit removed from both samples | 19 | 0 | 47 |

The one failure is the number of truth particles. Some particles are born inside the window but are recorded only because of a later
hit, and they disappear when late tracks are stopped.

The PI was asked on 2026-12-10 about this loss and about the unresolved quantities, and answered "If astra is on board, I'm on board." Astra is
the external reviewer. Its vote is a yes for new ttbar productions in the Open Data Detector, once three conditions pass.

## Decision

1. New ttbar productions run Geant4 with `--late-limit 25.5 --late-finish hit` and the 25 ns readout window. A track past 25.5 ns is stopped. If it
   still has an open tracker or muon hit from before the limit, it is stopped when DD4hep has closed that hit. Tracks are never put aside.
2. Truth particles that stock Geant4 records only for a hit past the window leave the dataset.
3. The gate outcome of 19 pass, 0 fail and 47 unresolved is accepted for this change. This replaces the last condition of decision
   0010 for this limit only.

Existing datasets don't change.

## Why the unresolved quantities are accepted

The production only stops tracks. The retarded time t - r/c doesn't decrease along a track or from a track to its secondaries, so a step
past 25.5 ns can't be followed by one inside 25 ns. Multiple scattering moves the end of a step without a change of its time, and then the
retarded time can fall a little. The largest fall seen at the limit is 0.0004 ns, and the margin is 0.5 ns. This also holds for tracks at rest, for curved and inward-going tracks, and
for the spread of the primary vertex. What changes for the other tracks is the sequence of random numbers.

Unresolved means that the sample is too small for a threshold of 0.1%. A larger one wasn't asked for. The widest intervals are:

| Quantity | Shift (%) | Two standard errors (%) |
|---|---|---|
| mean residual of z0, relative to the mean absolute residual | +0.200 | 0.303 |
| the same for q/p | +0.187 | 0.315 |
| the same for theta | +0.200 | 0.220 |
| calorimeter energy, detector 11 | +0.130 | 0.153 |
| tracker simhits from 24.5 to 25 ns (not a gate quantity) | +0.50 | 0.52 |

The largest shift inside any of these intervals of the gate is 0.50%, for z0. This isn't a bound on all quantities together.

## Conditions before the switch

| Condition of the review | State |
|---|---|
| 1. Merged hits near the window, measured on 1,024 events with the rules of the hit writer. No tracker hit and fewer than 0.1% of the muon hits inside the window may be affected ([criteria and result](../benchmarks/readout_window.md)) | the limit alone failed with 21 tracker hits. With `--late-finish hit` no tracker hit and no muon hit is affected (job 62960231) |
| 2. This record and the text for the dataset documentation | this page |
| 3. Output of the production configuration: the limit and the window are on, every link resolves, and every cell has the sum of its contributions | passed on 256 golden events with the rule (job 62959729), together with the truth record in arrays |

## What users lose

| Per event, mean of 80 runs | Stock Geant4, all times | New productions |
|---|---|---|
| truth particles | 7,613 | 7,258 |
| tracker and muon hits | 7,204 | 6,592 |

Of the particles that leave, 306 per event are born past the window. The other 49 are born inside it and recorded only for a late hit.

## Evidence

| Question | Evidence | Result |
|---|---|---|
| Can a late track add something inside the window? | the argument on the retarded time above | no. A hit merged from early and late steps could, and `--late-finish hit` completes it, see condition 1 |
| Does stopping late tracks change the published tables? | [test value by value](../benchmarks/late_track_test.md), 4,352 events, against late tracks tracked last | every reconstructed value is the same. The differing columns hold truth particles or their links |
| Do the distributions agree with stock Geant4? | gate of 80 runs | see above |
| What does it save? | [long run](../benchmarks/readout_window.md), one node per build | 183.5 to 141.6 node-ms per event |

## What stays unknown

- Late tracks last against the order of stock Geant4 was not compared directly. The decision doesn't rest on it, because the
  production never puts a track aside.
- Only ttbar events were tested, so the decision covers only those.
- The end of a particle can't be checked one by one, because the file has no end time.
- Why a single particle is missing isn't known. With the particles recorded for a late hit removed from both samples, 20 are left in
  the 256 golden events.

## What would change our mind

A use of the dataset that needs late hits or late particles, a quantity of the gate that fails in a larger sample, or a reconstructed
value that differs in the test value by value.

## Text for the dataset documentation

> This dataset differs from Release 1 in its definition. It has a readout window, and Geant4 stopped late tracks. All times below
> are retarded times t - r/c, where r is the distance from the detector origin and c is the speed of light.
>
> #### Hits
>
> A tracker hit, a muon hit or a calorimeter contribution is kept when its stored time is at most 25 ns. Geant4 stopped
> every track once it was past 25.5 ns and had no open tracker or muon hit from before. The energy that such a track still had isn't deposited.
>
> #### Truth particles
>
> A particle is kept when it was born at 25 ns or earlier. All generator particles born inside the window are
> kept. Particles that stock Geant4 would record only because of a later hit are missing, about 49 per event on top of the 306 born past
> the window. So counts of secondary particles and decay chains aren't complete, and they can't be compared directly with Release 1.
>
> #### Links
>
> Particle ids are numbers within one event. If the particle of a hit isn't in the dataset, the hit points to its nearest
> recorded ancestor. A particle that lost all its parents is linked to its nearest recorded ancestors, so `parent_id` can skip a
> generation. It also names only the first parent. The numbers of truth vertices can differ from those of a simulation without the limit.
>
> #### End of a particle
>
> For a stopped track the end point, the end momentum and the simulator status describe where it was stopped. An end
> point can also lie past the window. No flag marks the time limit.
>
> #### Calorimeter energy
>
> The energy of a simulated cell is the sum of its kept contributions, and cells without any are removed. Deposits of two
> particles can become one entry of their common ancestor. The digitisation has its own, tighter window of 10 ns. It starts
> with the time and the energy of the first stored contribution, whatever its time is, and adds later ones only inside the window. So digitised energies differ from the sums of the simulated cells, and both can differ from Release 1.
>
> #### Hits with steps before and after the limit
>
> A tracker or muon hit can be merged from several passages of one particle, and some of them can lie past the window. Such a hit is complete. Geant4 followed
> its particle until the hit was closed, as a simulation without the limit does. In a test of 1,024 events no hit inside the window differed.
> Its stored time is the mean over all passages, weighted with the energy.
>
> The dataset isn't suited to studies of late neutrons or of delayed signals.
