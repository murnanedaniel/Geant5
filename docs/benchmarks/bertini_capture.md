# Where the Bertini cascade spends its time

WP6, started on 2026-12-11, on a track approved by the PI the same day. The Bertini cascade held 9.9% of the event-loop CPU in the last profile
([what is left](what_is_left.md)). That profile predates the electron drop, and three quarters of its samples had no event-loop frame. The external
review (Astra 6.3) proposed three changes to the cascade:

| Idea | What it changes | Output |
|---|---|---|
| Speculative sampling | A cheap table proposes the final-state channel. The proposal is accepted with probability min(1, p/q), and on rejection the channel is drawn from the residual (p - q)+ | the same distribution, other random numbers |
| Parallel partner search | All collision partners of a cascade particle are evaluated together, and the stock choice is kept | bit-identical |
| Inner loops on compact data | Particle records, type lookups and the balance checks rewritten with the same arithmetic | bit-identical |

This page is step 1 for all three. We capture 10,000 complete cascades from official events, replay them in a separate program, and measure where
their time goes. Each idea then gets a bound in node-ms per event and a go or stop. The prediction, the rules and the design date from before the first
job. The design goes to the external review before anything is built.

## What the source shows

Read in Geant4 11.3.2, `source/processes/hadronic/models/cascade/cascade`:

- `G4CascadeInterface::ApplyYourself` builds the projectile and the target, then repeats the cascade (`G4InuclCollider::collide`) and the balance check
  until the result is accepted, up to 20 times. The de-excitation after the cascade is `G4PreCompoundDeexcitation` by default.
- `G4NucleiModel::generateInteractionPartners` has at most two nucleon candidates, a proton and a neutron. Pions, muons and photons add up to three
  quasi-deuterons, of which one is chosen. Each nucleon candidate draws a Fermi momentum and a path length, so the random draws interleave with the
  candidates. The candidates are then sorted by path length.
- The channel choice (`G4CascadeFunctions::getOutgoingParticleTypes`) interpolates the cross section of every channel of the chosen multiplicity at the
  kinetic energy, and samples the cumulative sum with one random number. The normalised probability of a single channel needs two interpolations in the
  same energy bin: its cross section and that of its multiplicity. The proposal of speculative sampling is therefore cheap to check, and the residual
  costs as much as the stock sampler.

## Design

### Capture in the official run

In the official build the call to `ApplyYourself` goes through a virtual table without a symbol relocation, so a preloaded library cannot intercept it.
The capture is a separate library, `libGeant5Cascade.so`, in its own plugin directory next to the official plugin, which stays as it is.

1. At the start of each worker run a run action walks the hadronic processes of every particle. Each `G4CascadeInterface` in their model lists is
   replaced by a wrapper that holds the original object. The list is a reference (`G4HadronicProcess::GetHadronicInteractionList`).
2. The wrapper copies the energy limits and the recoil threshold of the original and forwards every virtual function to it. The run stops if, for any
   material and element of the geometry, the limits or `IsBlocked` of the wrapper differ from those of the original.
3. `ApplyYourself` of the wrapper reads the state of the random engine (`put()`, no draw), the projectile (type, kinetic energy, direction, bound
   energy) and the target (A, Z). It calls the original, reads the CPU cycle counter before and after, and records the result: the status, the
   energy and momentum changes, the local deposit, and per secondary the type, energy, direction, time and weight. It hashes the result and the
   engine state after the call.
4. Every call adds its cycles to a total per thread. Every k-th call by a counter per thread is written to a file per thread, with its inputs, its
   cycles and the two hashes. The counter is fixed by the thread and the call order, so it does not depend on timing.

The wrapper makes no random draw and does not change the call order. A run with it should give the same events as a run without it.

### Replay

`bench/cascade/replay.cpp` links the official Geant4 libraries, with the same preloads. It builds the particles and ions of FTFP_BERT, one
`G4CascadeInterface` and its de-excitation, and sets the engine type of the run. For each captured call it restores the engine state, builds the
projectile and the nucleus, calls `ApplyYourself`, and compares the two hashes with the captured ones. It reports the cycles per call, and runs under
`perf record` with the call graph from `.eh_frame`, as the earlier profiles did. Functions that the compiler inlined count for their caller.

### Bounds

From the replay profile, each idea gets the inclusive share of the functions it would change, times the cascade's node-ms per event in the official
run.

| Idea | Functions | Bound |
|---|---|---|
| Speculative sampling | `getMultiplicity`, `getOutgoingParticleTypes` and the interpolation under them | the share times the fraction of interpolations a proposal saves; the share alone is the upper bound |
| Parallel partner search | `generateInteractionPartners` with the cross sections and nucleons under it | half of the share, the most that two candidates in parallel can save; the share alone is the upper bound |
| Inner loops on compact data | the balance checks, type lookups, copies, allocation and sorting of particle records | the share |

## Jobs

| Job | Content | Node-hours |
|---|---|---|
| capture | Official build, plugin and options, 16 x 16. A pool with the wrapper counting only, and a pool without it, 128 events per process each. Then the capture pool with k from the counts, for 10,000 calls. Then 16 events with one thread, with and without the wrapper, compared bit for bit | about 1 |
| replay | The 10,000 calls, each replayed and checked, then the same under `perf` | about 0.5 |

Regular queue, at most 8 node-hours for the whole track. All jobs end before the maintenance on 16 December.

## Prediction

| Quantity | Prediction |
|---|---|
| cascade share of the event-loop CPU, from the cycle counter in the official run | 8% to 12%, 6.5 to 10 node-ms per event |
| CPU of a pool with the counting wrapper against one without | the same within 1% |
| replayed calls identical to the captured ones | 10,000 of 10,000 |
| cycles per call in the replay against the official run | 0.7 to 1.0, because the replay keeps the cascade's data in cache |
| partner search, share of the cascade | 30% to 40%; bound 1 to 2 node-ms |
| channel and multiplicity sampling, share of the cascade | 5% to 12%; bound under 1 node-ms |
| records, type lookups, balance checks and allocation, share of the cascade | 20% to 35%; bound 1.5 to 3 node-ms |

We expect a stop for speculative sampling, a stop or a narrow go for the parallel partner search, and a go for the inner loops.

## Rules

1. An idea goes on if its bound is at least 1 node-ms per event, about 1.2% of Geant4. Otherwise it stops, and its row in the [register](../ideas.md)
   says so.
2. No bound counts unless all replayed calls give the captured hashes. If they do not, the replay is fixed first, and the page says what differed.
3. The share of the cascade counts only if the pool with the counting wrapper is within 1% of the pool without it in CPU per event. Otherwise the
   page reports both and takes the bound from the pool without the wrapper and the profile share.
4. The 16 events with and without the wrapper must be bit-identical. Otherwise the capture is not used.
5. Each idea that goes on gets its own page and pull request.
