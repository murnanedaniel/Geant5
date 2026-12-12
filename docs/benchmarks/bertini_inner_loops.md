# Bertini inner loops on compact data: what a rewrite can save

WP6, 2026-12-12. Step 2 for the inner loops, after [step 1](bertini_capture.md). Step 1 gave them a ceiling of 6.22 node-ms per event.
The ceiling is the union of the partner search, the particle records, type lookups, balance checks, containers, sorting and allocation. This page
measures the part that a rewrite with the same arithmetic could remove, the saving S. The prediction, the rules and the design come before any build.
The design went to the external review (`Geant5_work/reviews/bertini/astra_stest_1.md`), and this version takes in its findings.

## Where the time goes, from step 1

Samples of the replay profile with inline frames (job 63059903), 14,990 in the cascade. A sample can fall in several parts.

| Part | Samples | Matched on |
|---|---|---|
| partner search | 7,293 | any frame |
| particle records | 6,052 | leaf function |
| type lookups | 1,784 | leaf function |
| balance checks | 1,176 | any frame |
| containers | 665 | leaf function |
| sorting | 269 | any frame |
| allocation | 4 | leaf function |

The partner search has its own page. The counts of the other parts overstate what a rewrite of the storage could remove:

- Of the 6,052 record samples, 2,857 are CLHEP vector arithmetic, which a rewrite with the same arithmetic keeps, and 3,126 fall inside the partner
  search as well.
- Of the 1,784 type lookups, 1,441 lie under `G4InuclElementaryParticle::type`, the mapping from a particle definition to Bertini's type code. It
  compares the definition pointer with one particle after another. The reverse mapping, `makeDefinition`, is already a switch and holds 100, with 6 more in the nuclear version.
- Of the 1,176 balance samples, 1,044 pass through the overload that takes the list of cascade particles as well. Only 245 lie in its own body,
  which builds the combined list, outside the balance calculation it then calls: about 0.13 node-ms per event without weights. The rest is the
  balance arithmetic itself.

## What the source shows

In Geant4 11.3.2 every Bertini particle (`G4InuclParticle`) holds a `G4DynamicParticle` in MeV, and its accessors convert to and from GeV on each
call. `setMomentum` picks between `Set4Momentum` and `SetMomentum` by comparing the mass with the four-vector's mass to a tolerance of 1e-5.
`G4DynamicParticle` normalises the direction, adjusts the dynamic mass, and derives the kinetic energy, and it rebuilds the momentum with
expressions of its own. Nuclei change their dynamic mass separately when excited (`G4InuclNuclei`). A compact record with the same bits has to store
the same quantities in the same units and repeat these operations, rounding and handling of zero momentum included. The fields it does not hold,
such as charge, polarisation, proper time and the model identifier, must be set on output by the same calls as in the stock code. Arm R leaves
nuclei, with their mass, charge, excitation and exciton configuration, in the stock storage.

`G4InuclElementaryParticle::type` draws a random number for the weak neutral kaons, to mix them back into K0 and anti-K0. A faster mapping has to
keep that draw at the same point.

## Candidate changes, all with the same arithmetic

| Arm | Change | Part it addresses |
|---|---|---|
| R | Elementary Bertini particles that hold direction, kinetic energy, dynamic mass and type code with the arithmetic of `G4DynamicParticle`, made into a `G4DynamicParticle` only on output; nuclei keep the stock storage | records |
| T | Definition to type code through a table filled once per definition, with the neutral-kaon draw where it is now | type lookups |
| RT | R and T together | records, type lookups |
| L | The combined-list balance check without the temporary list, the same sums in the same order | balance checks |

RT is the primary arm: only it can receive the official pools. R, T and L are measured in the replay and reported. Reserving vector capacity is left
out, since the saved stacks give it little support.

## Measurements

1. Before any prototype, a line-level profile: the saved profile of step 1 resolved against the debug build of step 1 with the source file and line
   of every inline frame kept (`bench/cascade/inline_stacks.py` drops them today). It shows which operations inside the records and lookups take the
   time: unit conversions, setters, copies, or the definition comparisons.
2. Prototypes as patches, one per arm, kept outside `stack/patches/geant4/`, which the production build applies in full.
3. Builds A0, A1 and one B per arm, from the official sources, flags and compiler profile, as on the [partner search page](bertini_partner_search.md):
   A1 and every B withhold the compiler profile of the translation units that any arm touches, A0 equals the official build, and the diagnostic
   gate is on the messages they add against A0.
4. Identity, before any timing counts: A0, A1 and every B replay all 12,404 calls of the corpus in two orders and every repetition with both captured
   hashes, with the rebuilt replay program. The hashes do not cover every field of a secondary (spin, magnetic moment and proper time are not in
   them), and the replay starts after the model choice, where `IsApplicable` and the neutral-kaon draw can already run. A1 and every B therefore
   also run the full-event tests of step 1 against A0, with one thread and with the seeded DD4hep at 16 x 16.
5. Timing as on the partner search page: paired runs of A1 and each B on one core over the 10,000 calls of lowest priority, and
   S = W x (1 - C_B / C_A1). The error comes from the pairs and from a bootstrap over the calls, with the leaf weighting as a check.
6. Official pools for RT only, if it clears rule 3: two nodes, with A1 and RT on each in opposite order, at the size and with the options of the
   official command. The endpoint is the saving on each node, the node time per event of A1 minus that of RT.

## Prediction

| Arm | S, node-ms per event |
|---|---|
| R | 0.3 to 1.0 |
| T | 0.2 to 0.6 |
| RT | 0.5 to 1.5 |
| L | 0.05 to 0.15 |

## Rules

1. A timing counts only if A0, A1 and the arm pass every identity test of measurement 4, and the replay program checks the corpus digest, the record
   count, every read, every repetition, and the four-momentum bit for bit.
2. A patch that changes a bit is fixed or dropped. It is not timed.
3. S of RT gets an interval of two standard errors from the paired runs. The idea stops if the upper end is below 1 node-ms per event, goes to
   official pools if the lower end is at least 1, and is otherwise open. R, T and L are reported with their intervals and decide nothing alone.
4. In the official pools the idea goes on only if the saving is positive on both nodes and its mean is at least 1 node-ms per event. If the nodes
   disagree, the page reports no decision.
5. Regular queue only, no runs on login nodes. At most 4 node-hours, of which 1.6 are kept for the official pools.

The step 1 files these tests use are kept with checksums in `Geant5_work/wp6/cache/bertini_step1/SHA256SUMS`.

## Results

### Measurement 1: line-level profile

Job 63063414 resolved the saved replay profile of step 1 again, with the source line of every inline frame (`bench/cascade/line_table.py`,
results in `results/bertini-lines-2026-12-12/63063414/`). The job checked that the record and type counts equal those of the table above. A later
comparison sample by sample, of these stacks against those of step 1, found every one of the 30,937 samples in the same parts. Ten
leaves have no source line (`line_table.py` counted 8 in the job, before it treated `??` and `:?` as missing). The job ran the code of
commit 080d830; its `code.txt` lacks the revision, since the frozen copy of the code has no git directory. Node-ms below are W x share, with W = 7.96 and without the leaf weighting.

| Leaf class | Samples | Share of cascade | node-ms per event |
|---|---|---|---|
| CLHEP vector arithmetic (records) | 2,857 | 19.1% | 1.52 |
| `G4DynamicParticle` (records) | 1,677 | 11.2% | 0.89 |
| `G4InuclParticle` (records) | 730 | 4.9% | 0.39 |
| `G4Proton::Definition` and `G4Neutron::Definition` (types) | 1,141 | 7.6% | 0.61 |
| record and type leaves outside CLHEP, union | 4,605 | 30.7% | 2.45 |

The lines show two kinds of repeated work, both in the stored state of a particle and not in the arithmetic the cascade needs:

- Every `getMomentum` rebuilds the four-vector from the direction, kinetic energy and mass of the `G4DynamicParticle`, with a square root
  (`G4DynamicParticle::Get4Momentum`, 718 samples, 0.38 node-ms per event, of which 633 on `G4DynamicParticle.icc:166`). The four-vector is a fixed function of the stored state, so a record that
  computes it once on each set, by the same expression, keeps the bits.
- `G4InuclElementaryParticle::type()` finds the type code again on every call, by comparing the definition with `G4Proton::Definition()`,
  `G4Neutron::Definition()` and further particles. These are calls into another library. Their largest callers are `inverseMeanFreePath`
  (`G4NucleiModel.cc:1901` and `:1902`, the projectile and the target), the strangeness sum of the output and the balance check. Most samples of the two
  `Definition` functions are on their entry and return lines (`G4Proton.cc:46`, `:47`, `:83`), the cost of the call itself.

The union, 2.45 node-ms per event, is the leaf time that arms R and T address in the replay; a rewrite with the same arithmetic keeps the CLHEP
part, while copies of particles in containers, outside this union, could also change. The prediction for RT, 0.5 to 1.5, lies inside it. The next measurement is the prototype of arms R and T (measurement 2).

### Measurements 2 to 5: the prototypes

The patches are in `bench/cascade/patches/`, outside the patches of the production build, and the job is `bench/jobs/cascade_inner_ab.sh`.

- R caches the four-vector of `G4InuclParticle::getMomentum()`. It is computed by the stock expression after each change of the stored
  particle and kept until the next one. Every function that changes the stored `G4DynamicParticle` clears it: `setMomentum`, `setKineticEnergy`,
  `setMass`, `setDefinition` and the assignment. The member is private, so no other code reaches it.
- T keeps, per thread, a table from the particle definition to the type code, filled by the stock comparison chain the first time a
  definition is seen. The weak neutral kaons are stored with a marker, so the mixing draw is made in `type()` at every call, as before.
- RT applies both patches.

This R departs from the design above. It keeps the `G4DynamicParticle` and removes only the repeated four-vector, which the line profile shows
as its largest record cost. A compact record with all the stored quantities would be the next step for R if RT clears rule 3.

The withheld units U are the sources of the Bertini cascade and every unit that reports a profile message in a probe build of RT with the full
profile. The job attributes each profile message to the unit of the last build line before it; on the build of step 1 this gives the same
135 units. Each process of the timing makes one warm-up pass and five timed passes over the 10,000 calls, since one pass takes about 0.7 s.
Arm L and the leaf-weighted check are not in this job.

### Results of measurements 2 to 5 (job 63065482)

The results are in `results/bertini-inner-ab-2026-12-12/63065482/`. The builds R, T and RT are kept in
`/pscratch/sd/d/danieltm/geant5_wp6/bertini/build/inner_63065482/`, with checksums in `stored_builds.sha256`, and the per-call times of every
timing run in the job directory on scratch, with checksums in `times.sha256`.

| Check | Result |
|---|---|
| A0 against the official build | code and data sections equal in every library |
| units U with the profile withheld | 111: the Bertini sources, which include all 18 units that the probe reports |
| profile messages added against A0, by A1, R, T and RT | only in U |
| replay of all 12,404 calls, two orders, two repetitions each | identical for A0, A1, R, T and RT |
| 16 events with one thread, A1, R, T and RT against A0 | bit-identical |
| 256 events at 16 x 16 with the seeded DD4hep, A1, R, T and RT against A0 | bit-identical |

Timing: 20 pairs per arm, each process one warm-up pass and five timed passes over the 10,000 calls. S in node-ms per event:

| Arm | C_A1, s | C_arm, s | S | SE, pairs | Interval | SE, calls | Prediction |
|---|---|---|---|---|---|---|---|
| R | 3.579 | 3.480 | 0.22 | 0.013 | [0.19, 0.25] | 0.002 | 0.3 to 1.0 |
| T | 3.585 | 3.444 | 0.31 | 0.014 | [0.29, 0.34] | 0.004 | 0.2 to 0.6 |
| RT | 3.578 | 3.367 | 0.47 | 0.010 | [0.45, 0.49] | 0.005 | 0.5 to 1.5 |

The upper end for RT lies below 1 node-ms per event, so by rule 3 the inner-loops idea stops here, without official pools. The coordinator
kept RT as a candidate for a later combined timing of several small bit-identical changes (RT, chunked output, helicity reuse), measured
together against the official build in one paired official run. Together R and T
save a little less than the sum of their savings alone, 0.53. R gives about 60% of the 0.38 node-ms of the four-vector rebuilds, and T about half of the
0.61 node-ms of the definition calls. The order within a pair changes S by less than 0.04 node-ms in each arm.

Two limits apply. S is measured in the single-core replay without the leaf weighting, which was not run. The effect of the withheld profile
was not timed in pairs either. The unpaired replays of the identity step put A1 about 5% above A0, about 0.4 node-ms per event. Even if all of
that were added to the upper end for RT, the sum would stay below 1 node-ms per event.

Node-hours of the inner loops, of the 4 allowed:

| Job | Node-hours |
|---|---|
| 63063414, line profile | 0.04 |
| 63064228, stopped on an error in the gate code of the job script | 0.27 |
| 63065414, stopped on the locale setting of the job script | 0.03 |
| 63065482, this job | 0.88 |
| total | 1.22 |
