# What is left in Geant4

WP10, measured on 2026-12-10 (job 62959784). Earlier rankings come from builds without the window and the latest exact changes. This one profiles the
configuration we would run, with the late limit and the readout window:

- 16 x 16, processes pinned, track arrays in the truth handler
- slab walk, lean e-/e+ step and zero-field shortcut
- 25.5 ns limit and 25 ns readout window in the job

Only changes with bit-identical output are considered. The shares and estimates are from before any of the candidates was tried. What the tests gave is under [Tested since](#tested-since).

## Limit of this measurement

Most samples are missing from the shares: 75% in the pass without the step log and 64% in the pass with it have no event-loop frame, because their call
stack could not be followed. Earlier profiles had 1% to 26%. Whole threads are lost, 192 of 256 in the first pass and 160 in the second, and we do not know the cause.
The threads with and without loss are listed in `cut_by_thread_*.txt`. The other threads lose 0.1% and 2.2% of their samples.
The shares come from what is left. Every worker simulates the same events, so a lost thread should look like a kept one. Two tests agree with that:

| Test | Pass | Lost threads | Kept threads |
|---|---|---|---|
| Samples per thread, a measure of its CPU time | without step log | 1,332 ± 10 | 1,324 ± 18 |
| | with step log | 1,400 ± 12 | 1,387 ± 16 |

| Innermost functions, lost against kept | Half the summed difference | From counting alone |
|---|---|---|
| without step log | 2.9 points | 2.9 |
| with step log | 4.9 points | 2.5 |

The innermost function is known for both groups. With the step log the difference is larger than from counting alone. The largest differences are in thread-local storage, clock and file functions,
which the log uses, and such samples are rarely followed up to the event loop. The tests do not prove that the lost threads are a random subset. They would not show a bias in
the callers or in the particles.

## Result

- The work is spread out. The largest piece, the Bertini cascade, holds 9.9% of the event loop, and the ten largest without the user actions hold 62%.
- Most time goes into many cheap steps. e-, e+ and photons in the calorimeters make 81% of the steps, each at less than the mean cost,
  and take 58% of the event loop.
- Four of the five candidates touch 16.5% of the event loop together, which is their upper bound. For the fifth, the walk in the HCal, we estimated 2.1% as the most it can save before the test.
  The 18.6% used below is the sum of the two, so part of it is an estimate. We had expected 5% to 8.5% from all five together.
- Three of the five are tested by now. One of them met its criterion of 1%, with 1.2%. With the estimates for the two that are open, the five give about 3% to 4%.
- From 122.2, the official figure at that time, we projected 117 to 119 node-ms per event for this. Even the full 18.6% would leave about 100. The goal for the whole
  chain is 36, so exact changes of this kind do not reach it.

## Ten largest pieces, without the user actions

Shares are % of the event-loop CPU time. ECal, HCal and tracker columns split the same share. The last columns say where a bit-identical change could be made.

| Piece of work | Share | ECal | HCal | Tracker | Mostly | Where an exact change is possible | Upper bound | Effort |
|---|---|---|---|---|---|---|---|---|
| Bertini cascade | 9.9 | 5.8 | 4.0 | 0.0 | neutrons | source patch. The time is spread over many small functions. The partner search has 3.5, the two balance checks 0.9, type lookups 0.9 | 5.2 | 2 weeks |
| Multiple scattering: scattering | 9.7 | 8.1 | 1.0 | 0.3 | e-, e+ | source patch: same formulas, several exponentials and logarithms per instruction | 4.5 | 1 to 2 weeks |
| Field: integration and propagator | 7.5 | 4.1 | 0.9 | 2.0 | e-, e+ | plugin for the integration, source patch for the propagator | 5.2 | see candidates |
| Step loop | 6.8 | 3.8 | 1.7 | 0.3 | e-, e+, photons | plugin: lean loop also for photons and neutrons outside the walk. For e- and e+ it is done | 2.1 | 1 week |
| Relocation and touchables | 6.4 | 2.5 | 1.3 | 0.8 | e-, e+, photons | plugin, where a walk replaces the step. Elsewhere the next volume is needed | 1.0 | in the HCal walk |
| Distance to the boundary | 4.7 | 0.6 | 0.6 | 2.9 | photons | plugin: own voxel search | 2.7 | 1 to 2 weeks |
| Multiple scattering: step limit | 4.5 | 3.5 | 0.8 | 0.1 | e-, e+ | source patch. We found no repeated work | not set | - |
| Ionisation, bremsstrahlung: step length | 4.5 | 3.1 | 1.0 | 0.2 | e-, e+ | source patch: one table lookup for both processes | not set | - |
| Energy loss: fluctuations | 4.4 | 3.7 | 0.4 | 0.2 | e-, e+ | source patch, as for the scattering angle | 2.6 | with it |
| Slab walk: geometry | 3.8 | 3.6 | 0.2 | 0.0 | photons | plugin, it is our own code. We found no repeated work | not set | - |

The shares are from the pass with the step log, and the pass without it agrees within 0.5 points for these rows. The user actions are 2.1% in the pass without the log.
In the pass with the log they are 4.4%, because its own actions are in that number.
All 32 pieces are in `results/what-is-left-2026-12-10/62959784/rank_left.txt`.

## Steps or cost per step

There are 4.88 million steps per event. Cost is the share of the event loop divided by the share of steps, without the time outside tracks, so 1 is the mean step of a track. The steps were counted in a separate pass
with 32 events per worker, 512 in all.

| Particle and region | % of steps | % of event loop | Cost |
|---|---|---|---|
| e-, e+ in the ECals | 48.1 | 37.0 | 0.8 |
| photon in the HCal | 11.9 | 4.5 | 0.4 |
| e-, e+ in the HCal | 10.8 | 7.2 | 0.7 |
| photon in the ECals | 10.7 | 9.3 | 0.9 |
| photon in the tracker | 3.4 | 3.2 | 1.0 |
| other particles in the ECals | 2.5 | 4.9 | 2.1 |
| photon in the muon system | 2.3 | 1.0 | 0.5 |
| neutron in the HCal | 2.3 | 4.7 | 2.3 |
| e-, e+ in the tracker | 1.4 | 4.6 | 3.5 |
| neutron in the ECals | 1.1 | 7.5 | 7.5 |
| all others | 5.6 | 8.1 | - |
| no track (truth record, window, output, start of tracks) | - | 8.1 | - |

Two groups have a high cost per step: neutrons in the ECals, where the cascade dominates, and particles other than photons and neutrons in the tracker, where the field
integration does. Together they have 3.3% of the steps and 14% of the event loop. For charged particles the physics models set most steps. Of the e- and e+ steps in the ECals, 15% end at a volume boundary. Multiple scattering, ionisation and bremsstrahlung limit
most others.

## Five candidates

The bounds and the expected savings in this table are from before the tests. The results are in the next section.

| Candidate | Where | Upper bound | Expected, our estimate | Effort |
|---|---|---|---|---|
| 1. Constant field in the tracker | plugin | 3.3 | 1.5 to 2 | 1 week |
| 2. Walk in the HCal | plugin | 2.1 (estimate) | 1 to 1.5 | 1 to 2 weeks |
| 3. Propagator in zero field | source patch | 3.3 | 1 to 1.5 | 1 week |
| 4. Voxel search for neutral particles in the tracker | plugin | 2.7 | 0.7 to 1.5 | 1 to 2 weeks |
| 5. Scattering angle and fluctuations | source patch | 7.1 | 1 to 2 | 1 to 2 weeks |
| All | | 18.6 | 5 to 8.5 | 5 to 8 weeks |

1. Inside the solenoid the field is one constant vector, but each trial step asks for it 11 times through DD4hep. The driver of the zero-field
   shortcut can use the known value where the whole step stays inside, with the operations of the stepper unchanged. The calls for the value take 1.45% and the stepper
   1.1%. The comparison code and the refusals of the [zero-field study](zero_field_steps.md) can be reused.
2. Photons and neutrons make 301,000 boundary steps per event in the HCal, where the walk is not used. The 2.1% takes a
   boundary step at the mean cost of a step in the HCal without its interaction, so it is an estimate and no strict bound. Some discrete electromagnetic interactions are still in that mean cost. The walk needs stacks of flat layers. The ODD code builds the HCal with the same
   constructors as the ECals, and a [geometry check](short_tests.md) has confirmed it since. A later count of the time gave 2.3% for these steps ([page](hcal_walk.md)). The muon system has another 1.0%, but its chambers are drift tubes, so the walk does not apply there.
3. In zero field the functions of the propagator and the locator still take 3.3%, much of it for copies of the track state. An earlier count gave 0.42% for what an interface of
   Geant4 can reach, and that version was dropped. `G4PropagatorInField::ComputeStep` is not virtual, so more than that needs a patch in our own build. The kept state
   for short and zero steps has to stay the same.
4. `G4VoxelNavigation` computes the transformation of every candidate volume again in each call. `G4Navigator` accepts another voxel navigation, so
   prepared transformations are possible without a patch. Charged particles would keep the stock code, because their step limit reads the safety.
5. `G4UrbanMscModel::SampleCosineTheta` takes 3.9% and evaluates up to ten exponentials and logarithms, several of them independent of each other. The fluctuation model
   has a loop with one division per random number. Two values per instruction with the same operations should give the same bits, which a test has to confirm. How much this saves is the least certain
   number in the table. A replay of recorded calls would tell in a day.

## Tested since

- Candidate 1 is built, off by default. The [constant field](constant_field.md) is bit-identical and saves 1.2% of the event-loop CPU time on average, less than the 1.5% to 2% estimated here.
- Candidate 5 is stopped. A [replay](short_tests.md) with two values per instruction saves about 0.6% of an event for the scattering angle and nothing for the fluctuation loop.
  We had asked for 1.0%. The 7.1% in the table is the whole time of these functions, and most of it cannot go this way.
- Candidate 2 is stopped. The [walk in the HCal](hcal_walk.md) is bit-identical, but it saves 0.2% of the event-loop CPU time, below the criterion of 1%. The walks there cross two or three planes each, against more than 15 in the ECal.

| Candidate | Expected before | Now | Kind |
|---|---|---|---|
| 1. Constant field | 1.5 to 2 | 1.2 | measured on two nodes |
| 2. Walk in the HCal | 1 to 1.5 | 0 | stopped, 0.2 measured |
| 3. Propagator in zero field | 1 to 1.5 | 1 to 1.5 | estimate, still open |
| 4. Voxel search in the tracker | 0.7 to 1.5 | 0.7 to 1.5 | estimate, still open |
| 5. Scattering angle and fluctuations | 1 to 2 | 0 | stopped, 0.6 in the replay |
| All, % of the event loop | 5 to 8.5 | 2.9 to 4.2 | one measurement and two estimates |

All three tests gave less than expected, so the two open estimates may be too high as well. Their upper bounds are 3.3% and 2.7%.

Not among the five: the lean loop for photons and neutrons (2.1%) is not tried. A part of it are the HCal steps of candidate 2. In the Bertini cascade we found no large
repeated calculation, and 5% in many small functions is a long list of small patches.

## Against 122.2

Without the limit and the window, against the official figure at the time of this page:

| | Node-ms per event | Kind |
|---|---|---|
| Geant4, official at that time | 122.2 | measured ([page](stacked_total.md)) |
| with the savings as of now | 117 to 119 | one measurement and two estimates |
| with the full 18.6% | 100 | four bounds and one estimate |

The shares were measured with the limit and the window. Without them neutrons take more time, and we expect the share of the five candidates to be smaller, so this table is probably on the
optimistic side. The event loop is 96% of the node time, which is included.

With the limit and the window, a projection from before this configuration was timed:

| | Node-ms per event | Kind |
|---|---|---|
| Geant4 | about 98 | 113.0 for the full stack with limit and window ([hill climb](../hill_climb.md)), times the ratio 0.864 of the three exact changes, which was measured without them. We have not checked that it also holds with them |
| with the savings as of now | 94 to 95 | estimate on top of the projection |

Both have been accepted since (decision [0011](../decisions/0011-late-track-limit.md)), with a rule that completes open hits. This configuration is now [measured](window_timing.md) at 93.8 node-ms per event, which is the official figure. The projection above was about 4% too high.

e- and e+ in the ECals stay the largest part, 37% of the event loop today. With bit-identical output we see no change that removes a large part of it.

## How sure the shares are

The lost samples are described at the top of the page. In addition:

- The counting error of a share is at most 0.15 points, if the samples are independent.
- Only user-space CPU time in the event loop is covered. Start-up, waiting and kernel time are outside.
- The pools use 64 events per worker, the same in each worker.
- The split by particle and region needs the step log, which adds about 2 points to the user actions.

## Reproduce

`bench/jobs/profile_stack_node.sh` with `P_OPTIONS` as in `code.txt` makes the passes. `bench/telemetry/rank_left.py` makes the tables and the bounds. Its output is stored as `rank_left.txt`:

```
python3 bench/telemetry/rank_left.py stacks_ctx.tsv.gz --cg stacks_cg.tsv.gz --steps plugin_steps/w*.json --top 40 --leaves 6
```

The step counts by region, particle and process are in `steps.csv`. The job used 0.22 node-hours (`sacct`).
