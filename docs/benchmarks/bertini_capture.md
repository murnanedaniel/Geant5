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
  until the result is accepted, up to 20 times. A photon on a target with A below 3 skips this loop and scatters on the nucleon once. With the
  default parameters the de-excitation after the cascade is `G4CascadeDeexcitation`. The
  absorption of negative hadrons at rest (`G4HadronicAbsorptionBertini`) switches its own instance to `G4PreCompoundDeexcitation`.
- Bertini is reached in several ways. The inelastic processes of hadrons and the absorption at rest hold it in their model lists. The photonuclear
  process sits inside `G4GammaGeneralProcess`. The electro- and muon-nuclear models own private instances and call them directly.
- `G4NucleiModel::generateInteractionPartners` evaluates up to two nucleon candidates. For pions, muons and photons it adds up to three
  quasi-deuterons, of which one is chosen. The random draws interleave with the candidates, and a path length uses zero, one or two of them. After
  sorting, `generateParticleFate` tries the candidates in turn, with Pauli blocking, and can move on to the next.
- The channel choice (`G4CascadeFunctions::getOutgoingParticleTypes`), when the multiplicity has more than one channel, interpolates the cross section of every channel of the chosen multiplicity and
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

`bench/cascade/src/replay.cpp` links the official Geant4 libraries with the same preloads. It initialises a serial run manager with FTFP_BERT and a world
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

## Results

### Capture

Job 63038485 ran the capture, the identity tests, the timing pools, the replay and both profiles on one node in 30 minutes, about 0.51 node-hours. The replay ran in the
same job and not in a second one, to save a wait in the queue. The proxy reached 20 slots in 10 instances in every process. The two Bertini
instances it did not reach are the private ones of the electro- and muon-nuclear models. Those models together take at most 0.0004 node-ms per
event, so rule 5 leaves nothing to add.

| Test | Events | Result |
|---|---|---|
| one thread, counting against plain | 16 | bit-identical |
| one thread, recording against plain | 16 | bit-identical |
| 16 x 16, seeded DD4hep, counting against plain | 256 | bit-identical |
| 16 x 16, seeded DD4hep, recording against plain | 256 | bit-identical |

By rule 3 the capture counts.

### Work of the cascade

| Pool | Node-ms per event | CPU s per event |
|---|---|---|
| plain | 95.85 | 18.548 |
| counting | 96.28 | 18.603 |
| recording | 96.24 | 18.599 |
| recording | 96.63 | 18.587 |
| counting | 96.05 | 18.587 |
| plain | 95.85 | 18.522 |

These pools have 128 events per process, so start and exit weigh more than in the official pools of 1,024 events. The counting pools use 0.32% more
CPU per event than the plain pools, which differ from each other by 0.14%. By rule 4, W counts.

In 2,048 events the cascade ran 27.8 million times. Its thread CPU gives W = 7.96 node-ms per event in both counting pools, 11.0% of the event-loop
CPU. Both lie inside the predicted ranges.

### Replay

The first recording pool wrote 18,637 calls. The corpus holds the 10,000 of lowest priority and up to 200 calls of each smaller class, 12,404 in
all. Three classes of hyperons had fewer recorded calls than that, 17, 20 and 22, and the corpus holds all of them. The calls of the two events
that the design records in full went to separate files, and the selection read only the sampled ones. Those two events are therefore missing from
the corpus, and 12 of their calls have a priority below that of the 10,000th call.

Every call of the corpus gave the captured output, engine state and four-momentum in two orders: by priority, and shuffled. Ten new processes
replayed 100 calls each, 1,000 of the first 10,000 in all, with the same result. By rule 2 the replay counts. In the profile runs the replay
checked only the first of ten repetitions; the replay now checks every repetition.

For each replay run, the summed CPU time of its calls is 0.48 to 0.83 of their summed time in the capture. The prediction was 0.7 to 1.0. Single
calls vary from 0.23 to 17.5 in these runs. In the profile run of the later job the largest ratio is 18.6. In the capture two threads share each core, and in the replay one process runs alone on its core. We have not tested
this explanation.

### Profiles

The profile of the official pool does not meet its condition. Only 37% of the samples whose leaf lies in cascade code unwind to
`G4CascadeInterface::ApplyYourself`, and the pool holds 3,939 cascade samples. The failed stacks stop after one or two frames, and the failure
depends on the process. Six of the 16 processes leave about 42% of their stacks short, the other ten about 95%. We have not found the cause.

The leaf of a sample needs no unwinding, so the pool still gives the mix of leaf functions in cascade code: 7,657 samples without inline frames,
4,630 with them. The profile of the full corpus differs from it by a total variation distance of 0.20, partly because the corpus adds small classes
without weights. A second profile replays only the 10,000 calls of lowest priority, ten times on one core. They are a random sample of the calls
outside the two events recorded in full. It ran first on a login node and then, in job
63059903, on a compute node; this page uses the second. All 10,000 calls gave the captured hashes again.

Job 63059903 also rebuilt Geant4 with `-g` from the sources, patch and compiler profile of the official build. The code and data sections of every
library are equal to those of the official build (`sections.txt`), so the inline frames of this build hold for the profiled code. The stacks of both
profiles were expanded with them.

### Ceilings

The main estimate takes the replay of the 10,000 calls with inline frames and weights each sample whose leaf lies in cascade code so that the mix of
leaf functions matches that of the official pool, also with inline frames. Other samples keep weight 1. Leaf functions of the pool that never occur
in the replay hold 2.3% of its cascade-code samples and get no weight. Leaves in code that the rest of Geant4 shares, such as
`G4DynamicParticle`, `G4Exp` and the particle definitions, stay out of the mix, since the pool cannot tell those samples apart from calls outside
the cascade without unwinding. Beside the main estimate are the replay without weights and the part of the
pool profile that unwinds. U is in node-ms per event, with W = 7.96.

| Idea | Main estimate, share | Main estimate, U | Replay, U | Pool, unwound part, U | Prediction, U | Rule 1 |
|---|---|---|---|---|---|---|
| Speculative sampling | 0.5% | 0.04 [0.03, 0.05] | 0.02 | 0.06 | 0.3 to 1.0 | stop |
| Parallel partner search | 46.8% | 3.73 [3.65, 3.80] | 3.87 | 3.57 | 2 to 4 | go to a test of S |
| Inner loops on compact data | 78.2% | 6.22 [6.16, 6.28] | 6.27 | 6.09 | 2.5 to 5 | go to a test of S |

The intervals of the main estimate are approximate. They count the sampling error of the shares and the difference between the two counting pools,
and treat the weights as fixed, although they come from the finite pool profile. They also leave out the difference between the replay and the
official run, which the spread between the three columns shows to be up to about 0.3 node-ms per event. The replay without weights reaches the same
verdict for every idea by a wide margin, and so does the unwound part of the pool. Two predictions missed: the ceiling of speculative sampling lies
below its range, and that of the inner loops above it.

`getOutgoingParticleTypes` appears as a frame of its own with and without the inline frames, in the same number of samples, so inlining does not hide
the channel choice. The three estimates of its ceiling lie between 0.02 and 0.06 node-ms per event, and speculative sampling stops on step 1.

The ceiling of the partner search is wide by design. It holds the transport of cascade particles in the nucleus within `generateParticleFate`,
outside the elementary collisions (`G4ElementaryParticleCollider::collide`); transport work elsewhere, such as `particleCanInteract` and
`worthToPropagate`, is not in it. It holds boundary crossings, mean free paths and path lengths, besides the choice of partners. The ceiling of the
inner loops contains the partner search, so the two ceilings do not add. The parts of the inner loops, in samples of the replay with inline frames
(a sample can fall in several; record, container, type and allocation parts are matched on the function name of the leaf):

| Part | Samples |
|---|---|
| partner search | 7,293 |
| particle records | 6,052 |
| type lookups | 1,784 |
| balance checks | 1,176 |
| containers | 665 |
| sorting | 269 |
| allocation | 4 |

The first version of this table matched container types in argument lists too, and excluded every method of the elementary collider from the partner
search. The external review of the results found both, and the numbers above are from the corrected `bound.py` on the saved stacks
(`63059903/bound_inline_v3.txt`).

### Departures from the design

- The manifests list the paths of the libraries and have no build IDs. The dump of the cascade parameters in them is empty, and the instances not
  reached are listed by address, without their owners.
- The replay compares the slots and the name of the random engine with the manifest, and nothing else of it. It compares the four-momentum with
  floating-point equality, which does not tell signed zeros apart. The hashes of output and engine state, which decide rule 2, are unaffected.
- In the capture every worker wrote the shared recording settings at the start of its run while others could already read them. All workers wrote
  the same values, and the identity tests passed, but the library now keeps one copy per thread.

By rule 6 the partner search and the inner loops each get a page and a pull request with a test of S. Speculative sampling ends here. The files are
in `results/bertini-capture-2026-12-11/`. The
binary corpus, the records, the manifests, the replay program and the raw profiles are too large for the repository; they are kept with checksums in
`Geant5_work/wp6/cache/bertini_step1/SHA256SUMS`. The capture used about 0.51 node-hours, and the build with the second profile 0.16.
