# How much coupling would the GPU gate need?

I propose testing whether shared random draws for corresponding
tracks preserve tracker agreement through reconstruction. The
first step is to check whether two CPU runs even reproduce each
other with the same generator input. The [current experiment](gpu_native.md)
has no qualifying physics result.

Job 63109500 reconstructed 1,024 matched events from job 63109497. All 66 quantities
had zero estimated power at zero shift. Four failed individually, none
survived the family-wise test and 62 were unresolved. The truth count
shift of −1.115% and photon particle-flow energy shift of −1.501% in job 63109500
motivated the separate truth bookkeeping test. More precise measurements can expose a bias.

## Precision needed

For a gate standard error `s` on `n` pairs, estimate the standard deviation
of the paired event influences as `σ = s sqrt(n)`. This includes the
reference and the uncertainty of the normalizing width for biases.
At zero true shift, 90% power for one quantity needs approximately
`3.645 σ / sqrt(N) ≤ 0.001`. Only 13 quantities reach that power in the
projection from job 63109500 to all 102,400 reference events.

| From job 63109500 | Pairs for 90% power at current variance | Required reduction in σ at 102,400 pairs | At 61,440 fresh pairs |
| :--- | ---: | ---: | ---: |
| Relative q/p bias | 3,233,898 | 5.62× | 7.26× |
| z0 bias | 3,011,454 | 5.42× | 7.00× |
| Mean absolute relative q/p residual | 2,977,584 | 5.39× | 6.96× |
| Calorimeter energy, detector 13 | 1,178,960 | 3.39× | 4.38× |
| Simulated tracker hits, detector 6 | 944,095 | 3.04× | 3.92× |

For planning a 90% chance of **all** rows passing at zero shift, allow a
miss probability of 0.10/66 per row. A normal approximation and the union
bound give a sufficient multiplier of 5.18 in place of 3.645, without
assuming independent rows. At 61,440 pairs this targets σ below 0.04785
for every row. The q/p bias in job 63109500 would need a 10.31-fold
reduction in its paired standard deviation. A true shift of
0.05% halves the available margin in this conservative calculation.
Rare disagreements can invalidate pilot projections. The actual
[gate](physics_gate.md) still requires every interval
within ±0.1% and reports power for each row under
[0003](../decisions/0003-shortcut-tier.md) and
[0005](../decisions/0005-physics-gate-design.md).

## Proposed experiment

1. Reproduce stock CPU summaries on development events through the
   candidate file ordering and reconstruction path. Check the input
   digest, event position and digitizer seeds. Matching the original
   event seed alone loses alignment when a deferred shower changes
   which track takes the next draw.
2. Preserve the official reference. In a development study, let a
   private random-number service label each stock uniform **before**
   drawing it by event, physical ancestry, process, invocation and
   draw index. Reproduce stock from the run seed. The candidate requests
   only uniforms by its own labels. Supply fresh independent uniforms
   at unused addresses. No CPU state, decisions, hit data or match flags
   reach the candidate. Start with host tracking, then include photon
   flights and charged interactions. Measure the remaining variance in
   all rows after full reconstruction.
3. This service still uses the CPU execution order internally. Require
   independent review of the random-number laws, isolation and cost
   before considering it for validation. Only Daniel can authorize a change of reference. The cleaner design generates
   each uniform directly from its address on both sides. That would
   regenerate the official CPU reference and needs Daniel's approval.
   Neither approach may change physics, cuts, truth, time windows or
   the gate.

For planning, consider 3 node-hours for a coupling pilot and a separate
conditional allowance of 24 for a single frozen comparison. Use a
128-event control and a disjoint 512-event pilot. Reserve 48 untouched
complete runs of 1,280 events only if available. Require the pilot
precision target including uncertainty and a projected cost with 20%
contingency below 1.40625 node-seconds per pair. At the
job 63109497 clock
of 477.76 ms per event, simulation alone would take 8.15 node-hours
for those pairs. The other costs include reference replay, coupling,
output checks and reconstruction. This is a budget scenario, subject
to the shared ledger and the 55 node-hour hold. If the screen misses,
report the limiting rows and costs. Keep development data out of the
decision and retain the original verdict.

## CPU order control

Job 63112873 ran the stock CPU simulation and reconstructed two
permutations of the same saved events. Both permutations preserved
all 37 collections event by event. The comparison used the first 256
generator events in each even run from 1032 through 1038 in
the official drop reference. The comparison key includes the generator
file hash prefix, run and generator position.

| Job 63112873, out of 1,024 | Generator order | Restored positions where possible |
| :--- | ---: | ---: |
| Events displaced from their archived file position | 995 | 24 |
| Events with a different stored particle count | 481 | 481 |
| Events with changed tracker simulation hit summaries | 0 | 0 |
| Events with changed reconstructed track summaries | 995 | 24 |
| Events with changed particle flow summaries | 995 | 24 |

With 1,000 positions restored in job 63112873, all summary
columns there matched bitwise except for the particle count in
466 events. Neither arm reproduced the complete reference. The
24 displaced events had archived positions outside the prefix.
The file order matters for the digitizer seeds. A full run
could restore all positions using only event identifiers.

The archived reference also applied the offline particle rule
after transport. Job 63112873 used the inline window. I predict
the original offline counter applied to those already windowed
events will remove at least 90% of the 481 disagreements. Compare
by generator identity and record removals and reattachments.
This diagnostic writes no replacement events and changes no rule.
Even a match of counts would leave individual links to check.

Job 63114235 counted both sets of windowed files but stopped
on the assumption that the archived number of EDM4hep particles
equals the downstream table length. I will compare raw records
to raw records, then compare the raw to reconstructed count
difference across the two arms. I still expect at least 90%
of the raw disagreements to disappear. Use the saved filter
results, check the binary digest, and count the unmodified inline
inputs separately. No count correction enters the gate.

Job 63114333 counted the raw input separately. Job 63114235
had removed 683 unsupported particles, reattached 156 and
removed no additional late particles. After this offline filter
all 1,024 raw particle counts matched the frozen reference.
The difference between raw and reconstructed counts was the
same on each side before the extra filter, event by event. This
accounts for all 481 differences in the counts of job 63112873.
We have no check of individual archived links and did not rerun
reconstruction with this extra filter. These are CPU diagnostics.
The GPU verdict is unchanged.

See the [column checks](https://github.com/murnanedaniel/Geant5/blob/0fe0b790851b53a466a543537dbf1942f6e7e130/results/gpu-native-2026-12-13/stock-identity-63112873.json)
and [stage counts](https://github.com/murnanedaniel/Geant5/blob/0fe0b790851b53a466a543537dbf1942f6e7e130/results/gpu-native-2026-12-13/stock-counts-63114333.csv).
Under `Geant5_work/gpu/astra/` the retained large files from
`p3-cpureplay-63112873/` have a SHA256 manifest in
`p3-window-63114333/large.sha256` with digest
`0a6259c2bc8694fb00f719622caba1bfde5383d69fb3d3c456d9dd0369011e68`.

## Locating tracker variance by generator particle

Use only the existing files of jobs 63112873 and 63109497.
Verify the manifests from jobs 63114333 and 63109500.
Match stable particles by species and initial momentum at
EDM4hep precision. Treat collisions as ambiguous. Compare
the ordered tracker hits of each unique match and decompose
the paired count variance by recorded ancestry with the
covariance against the total count difference. Report sensitivity
to leaving out each run. This examines saved outputs after both
simulations. No generator assignment or reference value feeds
transport.

I expect unique matches for over 95% of stable charged pions,
but identical ordered hits for fewer than half the matched
pions with tracker hits. I expect pions and their recorded
descendants to contribute the largest positive share of count
variance across species. The test cannot tell which hits
preceded calorimeter entry or reconstruct original random draws.

## Tracker identity result

Job 63114771 compared the stock replay and the earlier native
sample before the suspension correction. In the
[generator matches](https://github.com/murnanedaniel/Geant5/blob/fd813049695ac18b151d4924cf7a437800cf84bb/results/gpu-native-2026-12-13/63114771/signatures.csv)
only 72,005 of 138,571 stable charged pions had a unique match
in both files. The 95% prediction failed. Of those with linked
tracker hits on either side, 243 of 52,522 had identical hits
in collection order. No pion differed in order alone.

In the [variance partition](https://github.com/murnanedaniel/Geant5/blob/fd813049695ac18b151d4924cf7a437800cf84bb/results/gpu-native-2026-12-13/63114771/variation.csv)
from job 63114771, the pion share was 28.52%, the largest
identified contribution. Links reaching an unmatched generator
record accounted for 48.44%. The matching key requires equality
of the species and momentum at recorded precision. Missing
matches need not imply missing particles. The common generator
event and run seed alone did little to preserve individual
tracker records. These data cannot locate the first different
draw or show whether coupling just the primaries would suffice.

## Blind primary draw test

Job 63114771 found very little ordered tracker agreement.
Measure the effect of assigning shared uniforms to primary
tracks on the CPU before trying the method in the hybrid
engine. This is a development test of precision. The reference
and the gate remain frozen.

Use the first 32 events of run 1032 in job 63112873. Wrap
the current CLHEP random engine only during the first tracking
turn of each primary. Forward scalar and vector calls directly
to that engine. Store a fixed rectangle of doubles for each
event. Address each value by the original primary track ID
and the draw index within that turn. Select the address
before inspecting the draw. Give each primary 4,096 positions.
Fill unused positions independently. The file has the same
size regardless of the history and carries no length, particle,
hit, boundary or end marker. Reject duplicate rows or a changed
engine. Require all 37 collections to match job 63112873
bitwise before a second simulation can use any file.

Compare two fresh CPU runs with seed 12791 to the original
seed 1032. One runs independently. One uses the common uniforms
at those addresses and the independent stream for the rest.
Neither receives a reference decision. Compare exact tracker
hit fields without link indices and the standard deviation of
paired counts. Expect at least a quarter of stock tracker hits
to match with shared primaries and a reduction of less than
a factor of two in the paired standard deviation. A change in
variance here does not establish precision for reconstructed
tracks, prove independence of every draw or authorize this
method for a gate. Include storage and CPU work in the cost.

## Separating the beam spot from the transport stream

Job 63117513 matched every CPU fingerprint before replay.
The recorder covered 6,429,407 draws on 5,093 primary turns.
A further 5,238,980 draws exceeded the fixed prefix. Neither
arm reproduced any complete tracker hit fields. The paired
count standard deviations were 465.75 hits with independent
draws and 334.26 with shared primary prefixes.

I had changed the run seed before beam spot smearing, which
also changes the generated vertices. Repeat the CPU-only test
with the original run seed through primary generation. Record
a hash of all generated vertices, times, species and momenta
by event and require equality across the three arms. Only then
can a change in hit agreement be interpreted with fixed input
vertices. Reseed both test arms' transport streams at the
beginning of the Geant4 event, before tracking. Retain the
original forecast and exact stock fingerprint prerequisite.
No result of either pilot qualifies an engine.

## Result at fixed vertices

Job 63117595 matched every CPU collection in the same 32 events
and verified the generated vertex signatures in both test arms.
The independent stream matched zero complete tracker hit records.
The shared prefixes matched 13.94%, below the predicted quarter.
The paired standard deviation fell from 581.76 to 384.58 hits,
a factor of 1.51. This is far short of the reductions in the
planning table. Hit equality here excludes raw link indices.

See the [fixed-vertex results](https://github.com/murnanedaniel/Geant5/blob/ff569297bb9932afea6fb2d7d886fcf43c195a6f/results/gpu-native-2026-12-13/63117595/draws.json)
and the [original pilot](https://github.com/murnanedaniel/Geant5/blob/ff569297bb9932afea6fb2d7d886fcf43c195a6f/results/gpu-native-2026-12-13/63117513/draws.json).
The fixed arrays take 1 GiB per pilot. The SHA256 manifests
under `Geant5_work/gpu/astra/` are `p3-draws-63117513/large.sha256`
and `p3-draws-63117595/large.sha256`. The jobs took 296 and
297 node-seconds respectively including build, transport and
comparisons. No GPU timing uses a shared uniform file.

## Shared addresses for the next generation

Keep the vertex check, stock fingerprint prerequisite and
development inputs of job 63117595. Give each primary a longer
draw prefix, then compare a second arm extending coverage to
its direct children. Index children by local first-turn order
within that primary. A divergence can assign the same address
to different children on the two sides. The two executions
still use each address at most once locally. Neither side
chooses any track action from the reference. Once the fixed
slots run out, use the local transport engine.

| Proposed address space per event | Rows | Draws per row |
| :--- | ---: | ---: |
| Primary | 1,024 | 16,384 |
| Direct child | 32 per primary | 512 |

I predict the longer primary arm reaches 17% to 26% exact
agreement for tracker hits. I expect adding the children to
raise this to 20% to 35%. The reference control has to pass
before the shared runs. Even a successful CPU demonstration
would require a separate proof of isolation and a blinded
GPU test before use in any validation proposal.

## Development test in the mixed CPU and GPU loop

Use the same asynchronous GPU binary for all four arms.
The original arm uses the normal run seed. A second arm
reseeds host transport after generation. A third adds shared
primary draws and the fourth also shares draws for direct
children. Never modify the GPU random stream or read reference
particle or hit data during transport. The event generator,
physics and output stay unchanged. Expose only fixed-size
files of uniforms to the instrument. Verify the generator
signatures and every native deposit, work balance, time
window and link after transport. The measured reader must
still be compared to the uninstrumented reader in ordinary
mode. No timing from this study is a speed result.

The original arm uses no common-draw service. I expect fewer
than 2% of stock tracker hits to be identical in that arm.
I expect 15% to 35% agreement with shared primary and child
draws and less than a twofold gain in paired count precision.
Use only the first 32 events of development run 1032 and
the fixed draw arrays of job 63117932, conditional on the
stock fingerprint and vertex checks. Never include these
events in an independent decision.

### Fixed-address results

The [CPU comparison](https://github.com/murnanedaniel/Geant5/blob/797510a7b059bc1e8d070e2b004311f47906f8df/results/gpu-native-2026-12-13/63117932/draws.json)
in job 63117932 matched the original event fingerprints
and all generated vertex signatures. The primary-only arm
fell short of the predicted exact hit agreement. Adding the
children increased that agreement but **increased** the paired
count variation compared with the primary-only arm.

| Job 63117932, 32 events | Exact tracker hit fraction | Paired count standard deviation in hits |
| :--- | ---: | ---: |
| Independent transport | 0 | 581.76 |
| Longer primary prefixes | 14.20% | 334.11 |
| Add direct children | 20.27% | 357.67 |

The fixed tables took 8 GiB. Job 63117932 used 616 node-seconds
for the build, four CPU arms and the checks. The [large file
manifest](https://github.com/murnanedaniel/Geant5/blob/797510a7b059bc1e8d070e2b004311f47906f8df/results/gpu-native-2026-12-13/63117932/large.sha256)
uses paths relative to `Geant5_work/gpu/astra/`. The measured
gain in this CPU diagnostic is too small to address the
precision requirements above.

## Mixed transport result

Job 63118257 used the asynchronous reader on the same 32 events
in each arm. Job 63118261 verified the ordinary arm against the
corresponding events of job 63117887, checked readout and native
deposits in all arms and compared the generated signatures of
the three explicitly instrumented runs. The comparison uses
multisets of tracker hit fields without raw link indices.

| Jobs 63118257 and 63118261 | Exact tracker hit fraction | Paired count standard deviation | Native deposits checked |
| :--- | ---: | ---: | ---: |
| Ordinary | 0.098% | 470.19 | 7,223,768 |
| Independent transport seed | 0.000% | 383.90 | 7,085,998 |
| Primary prefixes | 14.204% | 398.90 | 7,069,847 |
| Add direct children | 20.153% | 351.24 | 7,173,358 |

The [event differences](https://github.com/murnanedaniel/Geant5/blob/aa87c065d562f4c4f66b5b887bf4912a5cb21e84/results/gpu-native-2026-12-13/63118261/summary.json)
show a factor of 1.34 reduction in standard deviation compared
with the ordinary arm. Against the independently reseeded arm,
the factor is 1.09. Neither number measures power for all
downstream quantities. The GPU did not use the common uniforms
in its transport kernels. The host comparison establishes
neither their joint distribution for every process nor a
physics pass. Do not use this pilot as a validation sample.
The [file manifest](https://github.com/murnanedaniel/Geant5/blob/aa87c065d562f4c4f66b5b887bf4912a5cb21e84/results/gpu-native-2026-12-13/63118261/large.sha256)
is relative to `Geant5_work/gpu/astra/`.

## Check the primary random interface

Job 63117932 matched only 14.20% of hits with the longer
primary prefixes. Use the project's CLHEP call counter to
test whether a cached engine bypasses the primary wrapper.
Compare underlying and wrapped counts over each primary
tracking interval. For diagnosis record full pre and post
points for the first 32 observed step numbers and then
every eighth through step 256. Check process and energy
deposit as well. A first observed change need not be the
first different draw.

Require event output equality against the earlier unobserved
CPU arms for both the stock and shared-primary runs. I
predict at least 10% of primaries differ by their first
observed step, and some underlying draws are missing from
the wrapper. Neither a mismatch of counters nor agreement
of the logged steps establishes a full distributional result.

## Sharing by exact starting state

Job 63120433 counted all underlying engine calls over the
sampled primary turns. In the original arm both counters
reported 11,668,387 draws. In the shared arm both counted
11,666,298. None of the 5,093 primary tracks had a different
sampled early step. The short-step and missing-draw forecasts
were wrong. That test checks primaries only.

Keep the same two fixed arrays and the same primary addresses.
Replace the direct-child ordinal with a private hash of the
particle species, initial position, direction, time and kinetic
energy at its first tracking turn. Apply this address rule to
all generations starting inside the tracker envelope. Each
execution independently claims an unused block of uniforms
before reading it. If another track has already used a block,
use the local random stream for this block. The memory shared
between runs contains only a fixed number of doubles. Failed
claims and counts never cross between the runs.

I predict 35% to 65% matched tracker hits in the new CPU arm
and at least a 20% reduction in count dispersion versus the
independent seed. Require the same stock fingerprints, matched
vertices and independence of all local reservations. This
experiment changes no physics model, cut or decision. It
cannot be used for an official verdict.

### Tracker descendants on the CPU

Job 63120606 kept the record side identical in all 37
collections. The consumer matched 22.59% of tracker hits,
below the forecast. The paired count standard deviation
fell from 581.76 for independent draws to 239.15.
Primary sharing alone gave 334.11. The consumer rejected
407,849 already occupied block addresses. Each rejected
block used fresh local draws.

Use this same table for the hybrid development run. Check
the ordinary native output against job 63117887 and the
record side against the CPU fingerprints. Require the same
vertex signatures and the same checks for all returned
deposits. I expect 20% to 30% of tracker hits to match and
a count dispersion below 330 in the descendant arm.

### Resolve collisions before drawing

In [job 63120606](https://github.com/murnanedaniel/Geant5/blob/87f82777e591b3a8ec9c625a688a61517fdab2db/results/gpu-native-2026-12-13/63120606/draws.json),
a collision deprived a particle of up to 32 shared draws
even when both executions had encountered the same conflict.
Probe up to 31 additional empty positions in the same array
before falling back to the local stream. Use an odd stride
derived from the address alone. No other execution can read
the bitmap or the address. The first draw follows reservation.

I predict fewer than 100 residual collisions across the same
development events. Expect at least 25% hit agreement and
count dispersion below 220. Require identical recording,
checked vertices and local slot ownership. This CPU diagnostic
is independent of the hybrid timing and qualification.

### Extend the shared draws to hadronic turns

Job 63121024 had no remaining collisions after the private
retry. Exact tracker hit agreement rose to 29.67%. The
count dispersion rose to 254.17 from 239.15 in job 63120606.
I had predicted a decrease. Collision handling
alone cannot explain the residual variance.

Extend the development instrument to primary overflows,
resumed tracks, non-EM particles and EM particles starting
outside the calorimeters. Assign independent ranges of
addresses per class. Reserve each whole vector of uniforms
before the underlying call. Use independent MixMax padding
in the same range as the recorded uniforms. The worker
sees only dense arrays. The independent analysis can
inspect the number of redirected and unshared draws.

Require stock output identity in all 37 collections and
a check of coverage against the underlying random engine.
I expect 45% to 80% exact tracker hit agreement. I expect
count dispersion between 80 and 210. If the result is still
too imprecise, include the calorimeter turns in a separate
CPU control. I expect more than 90% agreement there if
shared turns suffice. Neither CPU run qualifies the GPU.

## Measure how much host precision survives GPU service

Test the host-turn table in the hybrid service only after
the CPU recording and coverage checks. Require identical
source digests, recording fingerprints, vertices and
unmodified native output when the instrument is inactive.
Keep the GPU random streams independent. Compare the
ordinary, independent, primary and host-turn arms on the
same 32 development events. I expect 30% to 55% tracker
hit agreement. I predict a count dispersion of 170 to 310.
This is a precision estimate and does not change the gate.

### Which hits contribute to the residual variance?

Reopen the files of job 63118257 and check their hit
multiplicities against job 63118261. For each category
calculate the sample covariance between its paired count
difference and the total paired difference. The covariances
must sum to the total variance. They may have either sign.

Repeat by collection, by delay relative to light travel,
and by origin of the linked particle. The saved particle
may be an ancestor of the particle that made the hit.
I expect hits delayed by more than 0.5 ns or linked to
secondaries born outside the tracker to account for more
than half the variance after sharing direct child draws.
Repeat this analysis on subsequent hybrid pilots.

### Delayed hits in the hybrid pilot

Job 63121366 verified the hit counts of job 63118261 and
partitioned [the paired variance](https://github.com/murnanedaniel/Geant5/blob/c3f86e03deef73aa00150c20b569f3d0ca157b25/results/gpu-native-2026-12-13/63121366/sources.json).
After sharing direct child draws, 71.6% of the variance
came from tracker hits delayed by more than 0.5 ns.
About 29.6% came from delays above 5 ns. In the separate
breakdown by linked owner only 7.0% came from secondaries
born outside the tracker. These categories overlap and
the links need not name the track that made the hit.
This diagnostic uses 32 development events.

The [alternate block trial](https://github.com/murnanedaniel/Geant5/blob/dceb26c194e4c400f5c5f5ff7008b9eeddd6fc7e/results/gpu-native-2026-12-13/63121024/draws.json)
of job 63121024 raised exact agreement but did not improve
count precision. Its raw files are under
`Geant5_work/gpu/astra/p3-draws-63121024/`. The SHA256
of `large.sha256` is
`acc99ddc38093e36c5b188c821e8b17acbbf3f7e839b5ef5e937d0bc0811d158`.

### Host-turn result

Job 63121311 reproduced the original 37 collections in
the recording arm. The [coverage check](https://github.com/murnanedaniel/Geant5/blob/498dd3c72b88080fb05f0b06215d46e10060004b/results/gpu-native-2026-12-13/63121311/record-coverage.json)
counted 373,841,446 draws in the selected turns. It found
no bypass of the draw instrument. Another 1,684,134,436
draws fell outside those turns.

The [paired count dispersion](https://github.com/murnanedaniel/Geant5/blob/498dd3c72b88080fb05f0b06215d46e10060004b/results/gpu-native-2026-12-13/63121311/draws.json)
fell to 186.42 hits. Exact agreement was 26.68%, below
the forecast. No event matched in every collection.
Count dispersion and exact hit agreement measure different
things. The recorded arrays and output are under
`Geant5_work/gpu/astra/p3-draws-63121311/`. The SHA256
of `large.sha256` is
`e50d4183395067f6c9a021b906db70b6098aab37416b6ced2041fdca23f152b8`.

### Test all turns on the CPU

Job 63121475 reproduced all collections for 31 of 32 events
using the table of uniform draws alone. Tracker hit agreement
was 99.57% and the count dispersion was 9.19 hits. Only event
2 had a different saved output. It was also the only event
with a table reservation failure on the recording side.
Both arms counted all underlying draws in the tracked turns.
The SHA256 of `Geant5_work/gpu/astra/p3-draws-63121475/large.sha256`
is `ae164f1c688729b084b72fff48b0fd12c8752144d5ed60dcc985219391fdedf2`.

Repeat all events with up to 2,048 probes before using a
private fallback. I predict zero reservation failures and
that all saved fields will match. Require zero missed calls
and complete identity for both arms. This checks the random
number instrument between two CPU executions only. The
GPU uses different sampling algorithms and has no such
identity result.

### Complete CPU replay with private addresses

[Job 63122001](https://github.com/murnanedaniel/Geant5/tree/058db290ab8c8ae31c51795701ddf14836fbfba5/results/gpu-native-2026-12-13/63122001)
recorded and consumed 2,057,975,882 uniforms in the selected
turns. There were no unassigned draws, missed engine calls
or fallback draws. The two CPU executions matched all 37
collection fingerprints on all 32 development events.
The SHA256 of `Geant5_work/gpu/astra/p3-draws-63122001/large.sha256`
is `49c3fd0ba05283f89b1271ae02b025a594be2bc13b0d73dc432e4f1df3d1b32f`.

This establishes that the recording method can reproduce
this sample when every tracking turn is shared. It does
not test the GPU sampling order or the downstream gate.

## Does host sharing improve downstream precision?

Reconstruct the 32 development events of job 63122070
in the ordinary, independent, primary and host-turn arms.
Use the CPU recording of job 63121311 as the development
control. Require the complete output audit first. Restore
generator order with unchanged collection fingerprints for
each arm. Use the same production tracking, Pandora and
table configuration and the same digitization unit.
Check the reconstructed raw tracker counts independently
against the already recorded hit comparison.

Use the unchanged gate functions to estimate the paired
standard deviation and power at zero shift on each quantity.
Leave unstable denominators visible with no estimate.
I expect less dispersion in total tracker hit counts but
less than a factor of two improvement in the relative
momentum bias. I expect at least one projected sample size
to exceed the full reference even ignoring the uncertainty
of this small pilot. This diagnostic reuses development
events. It cannot provide a gate decision.

Job 63122954 verified the simulation files but stopped at
reordering because the container could not see the HepMC
source. Copy the full file into the job's mounted directory,
compare it byte for byte and make the copy read-only.
Keep all reconstruction and precision checks unchanged.

## Hybrid tracker measurements

Both [the birth-address check](https://github.com/murnanedaniel/Geant5/tree/04075a41868894772a9921750b3d0389b187e46f/results/gpu-native-2026-12-13/63121409)
and [the host-turn check](https://github.com/murnanedaniel/Geant5/tree/04075a41868894772a9921750b3d0389b187e46f/results/gpu-native-2026-12-13/63122092)
verified the ordinary native reader and the CPU recording
against their own controls. The first three rows below
agree between the two checks. All use the same 32
development events. Dispersion is the sample standard
deviation of the paired tracker hit count differences.

| Draw selection | Hybrid job | Audit | Exactly shared hits | Dispersion in hits |
| :--- | ---: | ---: | ---: | ---: |
| Ordinary native | 63122070 | 63122092 | 0.10% | 470.19 |
| Independent seed | 63122070 | 63122092 | 0.00% | 383.90 |
| Primary prefixes | 63122070 | 63122092 | 14.20% | 398.90 |
| Tracker birth addresses | 63121406 | 63121409 | 23.31% | 220.46 |
| Host turns | 63122070 | 63122092 | 27.09% | 214.97 |

In the last arm, 78.1% of paired count variance came
from hits delayed by more than 0.5 ns in job 63122092.
This is a covariance decomposition. The delay does not
identify the cause or justify dropping hits.

## Precision after tracking and particle flow

![Paired dispersion in the ordinary and shared host arms on the same 32 events.](img/gpu_gate_precision.svg)

[Job 63123015](https://github.com/murnanedaniel/Geant5/blob/39d27f520e9588a8c804a053f03e1bcc225195e4/results/gpu-native-2026-12-13/63123015/precision.csv)
verified generator order and all collection fingerprints
before and after reordering. It reconstructed the four
hybrid arms of job 63122070 and the CPU recording of job
63121311 through the production tracking, Pandora and
table stages. The raw tracker hit counts in the summaries
matched the independent file comparisons in job 63122092.

Values below are estimated paired standard deviations in
percent on each quantity's gate scale. Lower dispersion
means a narrower estimated interval at the same event
count. A smaller dispersion does not establish a smaller
physics shift.

| Quantity in job 63123015 | Ordinary | Independent seed | Primary prefixes | Host turns |
| :--- | ---: | ---: | ---: | ---: |
| Simulated tracker hits | 12.60 | 10.24 | 10.66 | 5.77 |
| Truth particles | 11.46 | 15.70 | 15.89 | 5.80 |
| Calorimeter energy | 6.90 | 5.88 | 3.97 | 2.78 |
| Particle-flow energy | 17.25 | 5.72 | 5.08 | 2.95 |
| Relative q/p bias | 33.84 | 49.09 | 34.17 | 38.31 |

Each arm had 64 stable estimates and zero estimated power
at zero shift for each of those estimates. The cell count
and energy denominators for detector 12 were unstable.
I retained both rows without estimates. This pilot is too
small to make a qualification decision.

At the measured variances, 28 quantities in the host-turn arm
project to 90% power at zero shift with all 102,400 reference
events. The ordinary arm had 13. The largest projection for
the host-turn arm was 2,054,240 pairs for the mean absolute
relative q/p residual. These are planning estimates from
a small reused sample. The projection assumes independent
pairs, a normal approximation and no true shift. It ignores
uncertainty in the variance estimate. The observed precision
does not support scaling this method to a full gate.

The five reconstruction directories are under
`Geant5_work/gpu/astra/p3-precision-63123015/`. The SHA256
of the [file manifest](https://github.com/murnanedaniel/Geant5/blob/39d27f520e9588a8c804a053f03e1bcc225195e4/results/gpu-native-2026-12-13/63123015/large.sha256)
is `00d7d739840cef5a665e1c14c430f6ccf2aa141b2bf1512cb30ef5a6c9eae26f`.

## Couple the first optical depth for fresh GPU photons

Use the table of job 63122001, which reproduced the entire
CPU development sample. Keep the GPU physics binary and
all incoming residual depths. On a fresh nonprimary photon
starting in a calorimeter outside the tracker, reserve an
unused block by its local state before reading any value.
In the active arm set only the initial optical depth to
the negative logarithm of its first uniform. In a placebo
arm reserve the block but retain the usual independent
GPU depth. The process selector and later interactions
keep their existing random streams.

Validate the first reservation, count every proposed and
applied depth, require full native identity in the ordinary
arm and check the readout, links and raw contributions.
Run the same reconstruction study only after these checks.
Do not transfer a CPU track, physical outcome or address list.

I predict 24% to 36% hit agreement in both coupled arms.
I expect count dispersion between 150 and 280, with less
than 15% improvement from sharing the initial depth.
I expect less than a factor of two improvement in relative
q/p bias dispersion compared to the host arm of job
63123015. This experiment has no qualifying gate sample.

## Effect of sharing the first flight

Job 63123689 changed 1,367,164 initial optical depths
in the active arm. Audit 63123693 checked the reservations,
every output and the correspondence between raw and saved
deposits. The [tracker comparison](https://github.com/murnanedaniel/Geant5/blob/bd6f27c9da326f6d97c153383d3367d8d2bdcec4/results/gpu-native-2026-12-13/63123693/summary.json)
uses the 32 development events of job 63122001. Agreement
counts identical tracker hits with multiplicity. Dispersion
is the sample standard deviation of the per-event hit count
difference from CPU.

| Job 63123689 | Hit agreement | Dispersion, hits | Mean difference, hits |
| :--- | ---: | ---: | ---: |
| Ordinary | 0.10% | 470.19 | 58.31 |
| Independent seed | 0.00% | 383.90 | −9.91 |
| Reservation placebo | 27.33% | 187.41 | 0.13 |
| Shared first flight | 27.33% | 185.39 | 7.63 |

The two reservation arms matched 32,767 CPU hits each.
Sharing the first flight reduced count dispersion by
only 1.1% relative to the placebo. The additional coupling
did not recover the lost tracker agreement on this sample.

Files are under `Geant5_work/gpu/astra/p3-coupled-63123689/`.
The SHA256 of [the audit manifest](https://github.com/murnanedaniel/Geant5/blob/bd6f27c9da326f6d97c153383d3367d8d2bdcec4/results/gpu-native-2026-12-13/63123693/large.sha256)
is `e4812df8e42f8798636a42ded0cbff035f2c71e015176de1a5244b816a48665d`.

### Reconstruction with the reservation placebo

[Job 63124265](https://github.com/murnanedaniel/Geant5/blob/11dc22a0327ff90549756e0184855344c82078aa/results/gpu-native-2026-12-13/63124265/precision.csv)
verified the production input fingerprints of job 63123689
and the CPU recording of job 63122001. I repeated the
tracking and particle-flow study on those files. The
tracker counts after reconstruction matched the file
audit in job 63123693. The last two columns are estimates
on the same 32 development events. The units are percent
of the gate scale.

| Paired standard deviation, job 63124265 | Ordinary | Reservation placebo | Shared first flight |
| :--- | ---: | ---: | ---: |
| Simulated tracker hits | 12.60 | 5.00 | 4.94 |
| Truth particles | 11.46 | 6.42 | 6.43 |
| Calorimeter energy | 6.90 | 3.85 | 3.75 |
| Particle-flow energy | 17.25 | 4.13 | 2.91 |
| Photon particle-flow energy | 19.34 | 10.73 | 14.90 |
| Mean absolute relative q/p error | 46.39 | 31.50 | 30.86 |
| Relative q/p bias | 33.84 | 32.29 | 32.05 |

First-flight sharing reduced dispersion for total particle-flow
energy and increased it for photon energy relative to the
placebo. With 102,400 pairs, both arms had **27 quantities** projected
to reach 90% power at zero shift.
The largest projection in both arms was for relative q/p
bias. The active arm needed an estimated 1,365,026 pairs
and the placebo 1,385,512.

At the pilot size every stable quantity had zero estimated
power at zero shift. Detector 12 energy and cell count had
unstable denominators in all four arms. These estimates use
the planning assumptions above. The independent gate result
in job 63112424 stands.

The [reconstruction manifest](https://github.com/murnanedaniel/Geant5/blob/11dc22a0327ff90549756e0184855344c82078aa/results/gpu-native-2026-12-13/63124265/large.sha256)
covers `Geant5_work/gpu/astra/p3-precision-63124265/`.
Its SHA256 is `e620ea71680bb3ca1e37863d921a499019e7f828ec86b8001049c5373b3c761a`.

## Which tracks limit precision?

Use only existing development tables from job 63124265.
For each event compare the stored charge, momentum and
vertex with exact equality across the two files. Keep
states with multiplicity separate. For unique states
with one matched track on each side distinguish equal
from changed fitted q/p. Count a charged state present
in both files with a match on only one side separately
from a state absent on one side. A shared state does
not identify a physical trajectory by itself.

Recompute all matched counts and clipped signed and
absolute q/p residuals. Require agreement with the
original summaries and both paired influence vectors,
including the uncertainty in the reference scale.
Attribute variance by each component's covariance with
the total divided by total variance. Fractions can be
negative. They must sum to one.

For the first-flight intervention I expect less than
half the matched tracks to have exactly equal fitted q/p.
I predict that particles present on both sides with
one changed fit each account for over half the relative
q/p bias variance. A different result would suggest
targeting particle correspondence or matching instead.
These data cannot change the gate decision.

### One-sided matches contributed most after coupling

[Job 63125488](https://github.com/murnanedaniel/Geant5/blob/c52cc0db41221828f57db03341d47233d922ba16/results/gpu-native-2026-12-13/63125488/decomposition.csv)
verified the table hashes, matched counts, residual sums,
shifts and standard errors against job 63124265. The
components summed to the full paired influence in every
event for both quantities in all four arms. Each entry
below is the component's covariance with the total divided
by total variance, expressed as a percentage.

| Matching category in job 63125488 | Ordinary bias | Placebo bias | Shared first flight bias | Shared first flight absolute error |
| :--- | ---: | ---: | ---: | ---: |
| Present on both sides, only one side matched | 15.07 | 59.69 | 60.38 | 54.42 |
| One match on each side, different fitted q/p | 8.36 | 30.92 | 30.71 | 45.82 |
| Charged state absent on one side | 76.56 | 9.40 | 8.92 | −0.20 |
| More than one possible match | 0.01 | −0.01 | −0.01 | −0.04 |
| One match on each side, identical fitted q/p | 0 | 0 | 0 | 0 |

In the active arm, 1,963 states matched a track on both
sides with different fitted q/p. Among states present on
both sides, 42 had a match only on CPU and 37 only on the
candidate. This smaller category accounted for more bias
variance than the changed fits. My prediction was wrong.

These fractions describe the 32 development events.
Negative values reflect covariance between components.
The partition cannot tell whether a particular difference
started in transport, digitization or reconstruction. The
next useful check is to trace the one-sided matches back
through tracker hits and digitizer seeds. Dropping those
tracks would change the gate and is excluded.
