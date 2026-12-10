# 0011: Geant4 stops late tracks in new productions

Status: accepted on 2026-12-10, with the [text for the dataset card](../dataset_card_late_limit.md). Decided by: Daniel Murnane (PI).
The PI's answer: "Let's go with the 25ns window, but very explicitly document the choice, as with all others".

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

1. New ttbar productions in the Open Data Detector run Geant4 with `--late-limit 25.5 --late-finish hit` and `--readout-window 25`. A track is
   stopped at the end of the first step whose end point lies past 25.5 ns and after which all its protected hits are closed. Protected are the tracker and muon hits that it started
   in a step from before the limit or in the step that crosses it. `--late-defer` stays off.
2. The readout window includes its edge: a retarded time of exactly 25 ns is kept.
3. Some truth particles are recorded by stock Geant4 only because of a hit that the stop prevents. They leave the dataset, and this loss is accepted.
4. The gate outcome of 19 pass, 0 fail and 47 unresolved is accepted and carried over from the limit alone to the limit with the rule. This
   replaces the last condition of decision 0010 for this change only.

5. By accepting this decision the PI also adopts the [text for the dataset card](../dataset_card_late_limit.md). The first new ttbar dataset made with these options
   has to carry it on its card when it is released, and so does every later one. A production without it isn't covered by this decision.

Existing datasets don't change. Other processes and other detectors aren't covered.

## Why 25 ns, and how realistic it is

This section explains the choice. It doesn't change the decision.

### The objection

The PI objected to the window at first: "I don't feel good about losing hits in the tracker. Like, how is that realistic? In a real tracker, our time resolution wouldn't be good enough to cut late hits."

The objection holds for a cut on a measured time. Most tracking detectors don't measure the time of a hit well enough for that. The window stands for something else, the clock of the readout. Bunches at the LHC nominally cross every
25 ns, and a clocked tracker can assign a signal to one of these crossings without a precise time for each hit. A hit that falls into a later slot normally isn't read out with this collision. Our window is an approximation of this assignment, as a sharp
upper cut on the stored time of the hit after the correction t - r/c.

The simulation of the CMS Phase-2 tracker has a similar cut by default. We read the code of CMSSW_14_0_1. It cuts on the time of flight of the simulated hit minus the distance to the detector origin divided by c
([correction](https://github.com/cms-sw/cmssw/blob/CMSSW_14_0_1/SimTracker/SiPhase2Digitizer/plugins/Phase2TrackerDigitizerAlgorithm.cc#L196), [cut for the inner pixels](https://github.com/cms-sw/cmssw/blob/CMSSW_14_0_1/SimTracker/SiPhase2Digitizer/plugins/PixelDigitizerAlgorithm.cc#L78-L82), [cut for the strips](https://github.com/cms-sw/cmssw/blob/CMSSW_14_0_1/SimTracker/SiPhase2Digitizer/plugins/SSDigitizerAlgorithm.cc#L72-L84)). Our window uses the same correction on the stored time and position of our hits. Other modes of the CMS code, with time walk or a pulse shape, use other rules.

| Detector | Lower edge (ns) | Upper edge (ns) | Width (ns) |
|---|---|---|---|
| CMS inner pixels, [default](https://github.com/cms-sw/cmssw/blob/CMSSW_14_0_1/SimTracker/SiPhase2Digitizer/python/phase2TrackerDigitizer_cfi.py#L16-L17) | -5 | 20 | 25 |
| CMS outer tracker, defaults ([1](https://github.com/cms-sw/cmssw/blob/CMSSW_14_0_1/SimTracker/SiPhase2Digitizer/python/phase2TrackerDigitizer_cfi.py#L111-L112), [2](https://github.com/cms-sw/cmssw/blob/CMSSW_14_0_1/SimTracker/SiPhase2Digitizer/python/phase2TrackerDigitizer_cfi.py#L151-L152), [3](https://github.com/cms-sw/cmssw/blob/CMSSW_14_0_1/SimTracker/SiPhase2Digitizer/python/phase2TrackerDigitizer_cfi.py#L190-L191)) | -12.5 | 12.5 | 25 |
| this decision, all detectors | none | 25 | |

For the same corrected time, our window accepts values above both upper edges of CMS, up to and including 25 ns. The stored hits of the two simulations can be defined differently. These are the defaults of one release of a simulation and not a measurement on a detector.

### What stays unrealistic

- The edge is sharp. In a detector it is smeared, because the pulse has a shape, and the time at which it crosses the threshold depends on the charge (time walk). Hits close to 25 ns would be read out in one slot or the next.
- Late hits of earlier collisions are missing. In a running collider the late hits of the previous collisions fall into the slot of this one. Away from the edges of a bunch train, assume that the filled crossings are statistically equivalent and that each simulated hit belongs to exactly one slot. Then
  as many hits arrive on average from earlier crossings as this crossing loses to later ones. An overlay of collisions from the same crossing alone
  leaves this incoming part out, so at pileup 200 it has fewer simulated hits on average than this ideal case.
- All detectors have the same window. This is a convention of the dataset. A real muon system or calorimeter has its own readout, and the calorimeter digitisation here keeps its tighter window.

The size of the second point, for simulated hits of ttbar events without the limit:

| Sample | Tracker hits past 25 ns | Muon hits past 25 ns | Both together |
|---|---|---|---|
| 1,024 events of the hit record | 10.9% | 4.8% | 8.4% |
| 80 runs of the gate, lowest and highest run | | | 8.3 to 8.7% |

We haven't measured this share for the minimum-bias events that make up pileup. The shares are before the digitisation, so the loss of digitised hits at pileup 200 isn't known either. A sample without the window
has these late hits with the collision that made them. In the ideal case they belong to later slots. In a detector the assignment depends on the response of the channel.

We recommend adding the late hits of earlier collisions before a production at pileup 200. This isn't done ([issue 105](https://github.com/murnanedaniel/Geant5/issues/105)). Three things have to be settled for it:

- The late hits have to come from a sample without the limit. Geant4 never makes most of them when the limit is on.
- The window has to be applied after the overlay, in the time of the collision that is read out. A hit 40 ns after its own collision arrives 15 ns after the next one. A cut at 25 ns before the overlay would lose it.
- The window then needs a lower edge, 25 ns below the upper one. Without it the early hits of the previous collisions would come in as well. This decision sets no lower edge for single collisions.

One [scenario of CMS for pileup 200](https://github.com/cms-sw/cmssw/blob/CMSSW_14_0_1/Configuration/StandardSequences/python/Mixing.py#L181) mixes in crossings before and after the collision (`'B': (-3,3)`).

### Samples that are used together

All samples that are used or trained on together need the same window. This includes pileup from the same crossing. Otherwise two samples can be told apart by their late hits in a training, for example a signal with the window from a background without it.

For samples that exist already, `bench/window/readout_window` applies the window to the EDM4hep output of Geant4. `--window 25` removes the late hits and calorimeter contributions and the particles born late. With `--keep-rule` it also
removes most particles that were recorded only for a late hit. The stages after Geant4 then have to run again. The tool has limits:

- It is for events that are used alone or overlaid within the same crossing. For pileup from earlier crossings the window comes after the overlay, as described above. The tool can't do this today.
- It can't be applied to the published tables.
- It keeps a merged hit if its stored corrected time is at most 25 ns, and such a hit can contain later deposits. Calorimeter contributions are cut one by one. With the rule `hit`, a track finishes a protected hit before it is stopped, but the hit can still
  be past the window. The [test on fixed events](#conditions-before-the-switch) showed that the hits inside the window stay the same with this rule.
- Which particles are recorded, their ancestors and their end points can still differ from a sample made with the limit.
- The rule for the truth particles is an approximation, described in the [text for the dataset card](../dataset_card_late_limit.md).

### Alternatives

The [shadow run](../benchmarks/neutrons.md) of 256 events gives the share of the step CPU that lies past each limit. This isn't a measured saving.

| Limit | Step CPU past the limit | State |
|---|---|---|
| none | 0 | the late hits stay with the collision that made them, and Geant4 saves nothing |
| 150 ns | 15.0% | offered to the PI for decision 0010 |
| 100 ns | 17.2% | offered to the PI for this decision. The saving was only estimated, at about two thirds of that at 25 ns. It was never timed |
| 50 ns | 20.9% | neither built with the rule of this decision nor timed |
| 25 ns | 24.9% | chosen as the edge of the window. Geant4 runs with `--late-limit 25.5 --late-finish hit` |

We chose 25 ns for three reasons. It is one nominal spacing of the crossings, so it has a counterpart in the readout. It isn't tighter than the default upper edges in the CMS simulation. And it has the largest share of step CPU past the limit of the four. The
shadow run lost no deposit inside the tracker window or inside the 10 ns window of the calorimeter digitisation. A longer window would have kept more late hits of the collision that made them. In the ideal case these belong to later slots.

The PI was asked: "25 ns as written, or a 100 ns limit that we would first have to test and time?" The answer is the one at the top of this page.

### What was accepted with it

- The gate outcome of 19 pass, 0 fail and 47 unresolved. It doesn't show that all 66 quantities agree within 0.1%.
- The truth particles that leave the dataset, about 306 per event born past the window and 49 recorded only for a late hit. These are means of the gate, which had the limit alone.
- Datasets made this way aren't suited to studies of late neutrons or of delayed signals.
- The decision covers ttbar only. Any other process needs its own test.

## Why the unresolved quantities are accepted

The retarded time t - r/c doesn't decrease along the path of a particle, or from it to its secondaries. So what happens past 25.5 ns
can't cause anything inside 25 ns. This also holds for tracks at rest, for curved and inward-going tracks, and for the spread of the primary vertex. Two things
in the simulation need more than this argument.

The first is the end point of a step. Geant4 can advance the time with the straight length of the step before multiple scattering moves the end point. The retarded time can fall back a little.
At the limit this was seen for one electron in an absorber plate in 1,024 events, by 0.0004 ns. This is one observation and not a bound. The limit is 0.5 ns wider than the window.

The second is the merged hit. DD4hep can add a late deposit to a hit that began earlier, and this changes a hit inside the window. The limit
alone shortened 48 such hits in 1,024 events. Of these, 36 stayed inside the window with other values, and 12 came into it. With the rule `hit` the same test finds no affected hit, and this is why the review carries the gate over.

What remains is the sequence of random numbers, which differs for the other tracks. Unresolved means that the interval of a quantity doesn't decide the criterion of 0.1%. A
larger sample wasn't asked for. The widest intervals, all measured with the limit alone, are:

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
| 1. Merged hits near the window, on 1,024 events with the rules of the hit writer. No tracker hit and fewer than 0.1% of the muon hits inside the window may be affected ([criteria and results](../benchmarks/readout_window.md)) | limit alone: failed with 21 tracker hits and 27 muon hits. Rule `visit`: failed with 21 tracker hits. Rule `hit`: passed with none in either system (job 62960231). In 1,024 events with the limit, the action and the record agree on 12,495,401 stops. No track made a step after its stop, and none ended alive before it |
| 2. This record and the text for the dataset card | met: the PI accepted both on 2026-12-10. No production with the limit exists yet, so the text is kept in this repository and is required on the first card |
| 3. Output of the production configuration: the limit and the window are on, every link resolves, and every cell has the sum of its contributions | passed with the rule `hit` on 256 golden events (job 62959729). The collection ids are right for all parents, daughters and owners of hits and contributions |

The run of condition 3 had the window inside the Geant4 job and the truth record in arrays. An earlier version crashed with this combination, and the run used the [corrected one](../benchmarks/readout_window.md).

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
| Does the limit change a hit inside the window? | 1,024 events of stock Geant4, each hit compared with what the rule leaves of it | rule `hit` | no tracker or muon hit inside the window is changed, added or lost. Energy, time, position and path length are compared, on fixed stock events |
| Does stopping late tracks change the published tables? | [test value by value](../benchmarks/late_track_test.md), 4,352 events, against late tracks tracked last | limit alone | every reconstructed value is the same. The differing columns hold truth particles or their links |
| Do the distributions agree with stock Geant4? | gate of 80 runs | limit alone | see above |
| How much more has to be tracked? | the same 1,024 events | rule `hit` | 280,814 steps more in 11.6 billion (0.0024%) |
| What does it save? | [long run](../benchmarks/readout_window.md), one node per build | limit alone, earlier build | 183.5 to 141.6 node-ms per event |
| What does it save in the configuration of this decision? | [timing on two nodes](../benchmarks/window_timing.md), added after the decision | limit, rule `hit` and window on all exact options | 118.6 to 93.8 node-ms per event |

## What stays unknown

- Late tracks last against the order of stock Geant4 was not compared directly. The decision doesn't rest on it, because the
  production never puts a track aside.
- The share of added steps says how small the change is. It isn't a bound on a shift of a distribution.
- The stages after Geant4 haven't been timed on files with the window. The test that found all 660 published files identical was made without it.
- The end of a particle can't be checked one by one, because the file has no end time.
- Why a single particle is missing isn't known. In the value by value test with the limit alone, 20 particles are only in the reference. This is for the 256 golden events, after the particles recorded for a late hit are
  removed from both samples.

## What would change our mind

A use of the dataset that needs late hits or late particles, a quantity of the gate that fails in a larger sample, or a reconstructed
value that differs in the test value by value.
