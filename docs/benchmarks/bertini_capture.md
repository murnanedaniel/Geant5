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
job. The design went to the external review before anything was built (`Geant5_work/reviews/bertini/astra_design.md`), and this version takes in its findings.

## What the source shows

Read in Geant4 11.3.2, `source/processes/hadronic/models/cascade/cascade`, and checked by the external review:

- `G4CascadeInterface::ApplyYourself` builds the projectile and the target, then repeats the cascade (`G4InuclCollider::collide`) and the balance check
  until the result is accepted, up to 20 times. With the default parameters the de-excitation after the cascade is `G4CascadeDeexcitation`. The
  absorption of negative hadrons at rest (`G4HadronicAbsorptionBertini`) switches its own instance to `G4PreCompoundDeexcitation`.
- Bertini is reached in several ways. The inelastic processes of hadrons and the absorption at rest hold it in their model lists. The photonuclear
  process sits inside `G4GammaGeneralProcess`. The electro- and muon-nuclear models own private instances and call them directly.
- `G4NucleiModel::generateInteractionPartners` evaluates up to two nucleon candidates. For pions, muons and photons it adds up to three
  quasi-deuterons, of which one is chosen. The random draws interleave with the candidates, and a path length uses zero, one or two of them. After
  sorting, `generateParticleFate` tries the candidates in turn, with Pauli blocking, and can move on to the next.
- The channel choice (`G4CascadeFunctions::getOutgoingParticleTypes`) interpolates the cross section of every channel of the chosen multiplicity and
  samples the cumulative sum with one random number. A normalised single-channel probability needs two interpolations, its own and that of the
  multiplicity, but the multiplicity table is the sum of the channels at the bin edges, and the two ways of summing can differ in the last bit. The
  review found one such case (proton on proton, multiplicity 3, 0.49 GeV). So the cheap check is exact only up to a numerical contract that is not yet
  defined.

## Design

### Capture in the official run

The official build links Geant4 with `-Bsymbolic-functions`, so a preloaded library cannot intercept `ApplyYourself`. The capture is a separate library,
`libGeant5Cascade.so`, in its own plugin directory next to the official plugin, which stays as it is.

1. At the start of each worker run a run action walks the processes of every particle, at rest included, and the photonuclear process inside
   `G4GammaGeneralProcess`. Each Bertini instance in a model list is replaced in place by a proxy, slot by slot, with one proxy per original instance
   and worker. Nothing is registered with `RegisterMe`. The walk compares what it found with `G4HadronicInteractionRegistry::FindAllModels("BertiniCascade")`
   and reports every instance it did not reach, with its owner.
2. The proxy derives from `G4HadronicInteraction`. It takes the name, verbosity, energy limits and recoil threshold of the original, and forwards every
   virtual function, each call exactly once: `IsApplicable` can draw a random number for neutral kaons. It is removed from the registry and owned by the
   run action, and a second run does not install it again. The run stops if, for any material and element of the geometry, the energy limits,
   `IsBlocked` or the two pairs of energy-check levels of proxy and original differ.
3. The electro- and muon-nuclear models get a proxy that only measures time. Their time is an upper limit for the Bertini work that the capture does
   not reach.
4. Every call adds its thread CPU time (`CLOCK_THREAD_CPUTIME_ID`) and a count to a table per thread, by caller and projectile. Nothing else happens on
   most calls.
5. A call is recorded if its priority, a hash of the run seed, the process, the input event number and the number of the call within the event, lies
   below a threshold. The threshold is set from the counting pool so that about 15,000 calls are recorded, and each caller class keeps at least 200
   calls where it has that many. The replay uses the 10,000 calls of lowest priority and the extra calls of small classes, with their weights. One
   process also records every call of two events, a contiguous block for the timing test.
6. A record holds the state of the random engine before the call, the projectile (definition, kinetic energy, the bits of its four-momentum,
   direction, bound energy), the target (A, Z), the caller and the instance, the thread CPU time, and two hashes. The output hash covers, in order: the
   status, the energy and momentum changes, the weight change, the local deposit, and per secondary its particle or ion, dynamic mass, charge, energy,
   direction, polarisation, time, weight, creator model and parent resonance data, all as exact bits. The second hash is the engine state after the
   call. The first 100 records keep the whole output, to find a first difference.
7. The run writes a manifest: the parameters of `G4CascadeParameters`, the `G4CASCADE` environment, the data sets and their versions, the engine and
   the build ids of the libraries.

### Replay

`bench/cascade/replay.cpp` links the official Geant4 libraries with the same preloads. It initialises a serial run manager with FTFP_BERT and a world
volume, walks the processes in the same way, and so has one Bertini instance per original instance, with its own de-excitation. It checks the
manifest. For each record it restores the engine state, checks that a `put()` right after gives back every word, builds the projectile and checks its
four-momentum bit for bit, builds the nucleus from A and Z, calls the instance, compares both hashes, and deletes the secondaries.

The replay runs the corpus in its original order, shuffled, and in ten subsets of 100 in fresh processes. All three must give the captured hashes.

### Profiles

1. The official pool without the capture library, under `perf record` with the call graph from `.eh_frame`.
2. The replay, repeated until the categories below have at least 5,000 samples in total.

Both are read with debug information from a second build of the official Geant4: the same source, directories, profile and flags with `-g` added. Its
code sections must equal those of the official libraries byte for byte, or the profiles are read without inline frames and the page says so. Only
samples with `ApplyYourself` on their stack count. The official profile counts only if at least half of its event-loop samples unwind to the event loop
and the cascade has at least 5,000 samples. Otherwise the replay profile is used, and the page reports both by category.

### Two quantities per idea

For each idea the ceiling U is the share of the cascade that the proposed change could remove, times the cascade's work per event. The attainable saving S
also counts the extra work of the new code. Step 1 measures U. S is measured only for an idea whose ceiling clears the rule below.

| Idea | Ceiling U covers | S needs, in a later step |
|---|---|---|
| Speculative sampling, with the multiplicity choice left as it is | `getOutgoingParticleTypes`, with the interpolations and the draw under it | channels per multiplicity, proposal and check cost, rejection rate, residual cost, and a numerical contract for p |
| Parallel partner search, the full proposal | `generateInteractionPartners`, and `generateParticleFate` without the elementary collisions under it | candidates evaluated and tried, the order of random draws, serial work |
| Inner loops on compact data, the full proposal | the union of samples in the balance checks, the particle records and their containers, type lookups, sorting, allocation, and the partner search | the work the same arithmetic still needs |

The cascade's work per event is W = 1000 x (thread CPU time in the cascade) / (256 x events), in node-ms per event, from the counting pool. Its share
of the event-loop CPU is reported with it.

## Jobs

| Job | Content | Node-hours |
|---|---|---|
| debug build | Geant4 of the official build with `-g` added, code sections compared | about 1 |
| capture | One node, official build, plugin and options at 16 x 16. Pools of 128 events per process in the order plain, counting, recording, recording, counting, plain. 16 events with one thread, plain, counting and recording, compared bit for bit. 16 events per process at 16 x 16 with the DD4hep that seeds each event, the same three arms, compared by input event. The capture pool. A plain pool under `perf` | about 1.5 |
| replay | The corpus in the three orders, then under `perf` | about 1 |

Regular queue, at most 8 node-hours for the whole track. All jobs end before the maintenance on 16 December.

## Prediction

| Quantity | Prediction |
|---|---|
| cascade share of the event-loop CPU | 8% to 12% |
| cascade work W | 6.5 to 10 node-ms per event |
| Bertini reached outside the model lists (electro- and muon-nuclear models, upper limit) | under 0.3 node-ms |
| CPU of a counting or recording pool against a plain pool | the same within 1% |
| replayed calls identical to the captured ones, in all three orders | all |
| thread CPU per call in the replay against the capture, same calls | 0.7 to 1.0 |
| ceiling U of speculative sampling | 0.3 to 1.0 node-ms |
| ceiling U of the parallel partner search | 2 to 4 node-ms |
| ceiling U of the inner loops | 2.5 to 5 node-ms |

We expect speculative sampling to stop on its ceiling, and the other two to clear it and go to a test of S.

## Rules

1. Every ceiling gets an interval of two standard errors, from the sample count of its share and from the two counting pools. An idea stops if the upper
   end is below 1 node-ms per event, about 1.2% of Geant4. It goes to a test of S if the lower end is at least 1. Otherwise it is open, and the profile is
   repeated if the budget allows.
2. No ceiling counts unless every replayed call gives the captured hashes in all three orders. If not, the replay is fixed first, and the page says what
   differed.
3. The capture counts only if the one-thread runs are bit-identical and the seeded 16 x 16 runs are identical by input event, for both the counting and
   the recording arm.
4. W counts only if the counting pools are within 1% of the plain pools in CPU per event, beyond the difference between the two plain pools. Otherwise
   the page takes W from the share in the official profile and the CPU of the plain pools, and reports both.
5. The page reports the Bertini instances that the capture did not reach, and the upper limit of their time.
6. Each idea that goes on gets its own page and pull request.
