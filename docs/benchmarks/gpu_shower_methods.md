# GPU shower protocol and diagnostic records

The [step B results and decision](gpu_showers.md) cover both event samples,
the workload check and the cost of the hybrid. This page preserves the
original predictions and the checks that led to that measurement.

## Prediction chronology

The prediction text was first committed in `docs/benchmarks/gpu_showers.md`.
Replaying the early commits onto the merged PR 158 changed their committer
times. The PR and original commits below have identical prediction pages
and author times. The original committer times also match those author times.
The original history is available from `refs/archive/wp5/gpu-showers` at
[`e9fbe0b0`](https://github.com/murnanedaniel/Geant5/commit/e9fbe0b020e3a3f8845a3bfe2c87e423d62438c6). The archive preserves the Git objects. It does not date their publication.

Times are UTC on 12 December 2026 unless marked 13 Dec. I read the author
times from Git and the allocation and step times from the Slurm accounting
fields `Submit` and `Start` with `TZ=UTC`. Each prediction predates submission
of the job or step that tested it. A blank original column means the PR
already contains the original commit.

| Prediction or protocol | PR commit | Original | Author UTC | Slurm job | Submit UTC | Start UTC |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: |
| Geometry, first attempt | `bb23da8a` | [`f4fedcf7`](https://github.com/murnanedaniel/Geant5/commit/f4fedcf792131dcf18cebbf6a8b9a19427482176) | 21:33:10 | 63089496 | 21:36:03 | 21:36:19 |
| Geometry check | `bb23da8a` | [`f4fedcf7`](https://github.com/murnanedaniel/Geant5/commit/f4fedcf792131dcf18cebbf6a8b9a19427482176) | 21:33:10 | 63089733 | 21:42:56 | 21:43:26 |
| Photon tables, first attempt | `4c336f41` | [`f9798941`](https://github.com/murnanedaniel/Geant5/commit/f979894114e2c14248f63bc9cd96da80c4dd687d) | 21:48:11 | 63089897 | 21:48:16 | 21:48:26 |
| Photon interpolation | `4c336f41` | [`f9798941`](https://github.com/murnanedaniel/Geant5/commit/f979894114e2c14248f63bc9cd96da80c4dd687d) | 21:48:11 | 63089993 | 21:53:59 | 21:54:33 |
| First device step, initial check | `037c3224` | [`9b09aad9`](https://github.com/murnanedaniel/Geant5/commit/9b09aad9ab67381783c091c58ab56f98e2090518) | 21:59:56 | 63090548 | 22:00:32 | 22:00:56 |
| First device step, corrected mass | `037c3224` | [`9b09aad9`](https://github.com/murnanedaniel/Geant5/commit/9b09aad9ab67381783c091c58ab56f98e2090518) | 21:59:56 | 63090592 | 22:02:44 | 22:03:30 |
| Tungsten and boundary probe | `7e892aee` | [`be79974d`](https://github.com/murnanedaniel/Geant5/commit/be79974d448f3c749d33d5640d38df14bfadec47) | 22:10:32 | 63090743 | 22:12:41 | 22:14:25 |
| Tungsten rate substitution | `7e892aee` | [`be79974d`](https://github.com/murnanedaniel/Geant5/commit/be79974d448f3c749d33d5640d38df14bfadec47) | 22:10:32 | 63090822 | 22:16:21 | 22:17:51 |
| Retained versus refreshed rates | `3e49b5d1` | [`b7942986`](https://github.com/murnanedaniel/Geant5/commit/b7942986c8cf092bc0080aebdef8cd8db5e359e3) | 22:16:10 | 63090822 | 22:16:21 | 22:17:51 |
| Charged rates, initial check | `9a06bc1c` | [`384c523a`](https://github.com/murnanedaniel/Geant5/commit/384c523a40c100169011c7425e9b16fa316ecbec) | 22:18:52 | 63090854 | 22:18:53 | 22:18:55 |
| Zero-length exits | `7e892aee` | [`be79974d`](https://github.com/murnanedaniel/Geant5/commit/be79974d448f3c749d33d5640d38df14bfadec47) | 22:10:32 | 63090902 | 22:22:44 | 22:23:01 |
| Exceptional surfaces | `3e49b5d1` | [`b7942986`](https://github.com/murnanedaniel/Geant5/commit/b7942986c8cf092bc0080aebdef8cd8db5e359e3) | 22:16:10 | 63090902 | 22:22:44 | 22:23:01 |
| Normal-distance tolerance | `3ce06cea` | [`6a26eea0`](https://github.com/murnanedaniel/Geant5/commit/6a26eea0b2dbfda6357a4b0f4dc77e6595dbcfbe) | 22:21:48 | 63090902 | 22:22:44 | 22:23:01 |
| Charged rates and limits | `9a06bc1c` | [`384c523a`](https://github.com/murnanedaniel/Geant5/commit/384c523a40c100169011c7425e9b16fa316ecbec) | 22:18:52 | 63090933 | 22:24:54 | 22:25:00 |
| CPU reference for the screen | `8d1d6d85` | [`e9fbe0b0`](https://github.com/murnanedaniel/Geant5/commit/e9fbe0b020e3a3f8845a3bfe2c87e423d62438c6) | 22:40:13 | 63091639 | 22:43:52 | 22:44:31 |
| Screen that exposed the handoff bug | `8d1d6d85` | [`e9fbe0b0`](https://github.com/murnanedaniel/Geant5/commit/e9fbe0b020e3a3f8845a3bfe2c87e423d62438c6) | 22:40:13 | 63092761 | 23:14:17 | 23:17:12 |
| Corrected regression screen | `8d1d6d85` | [`e9fbe0b0`](https://github.com/murnanedaniel/Geant5/commit/e9fbe0b020e3a3f8845a3bfe2c87e423d62438c6) | 22:40:13 | 63093213 | 23:22:27 | 23:23:16 |
| Screen comparison | `8d1d6d85` | [`e9fbe0b0`](https://github.com/murnanedaniel/Geant5/commit/e9fbe0b020e3a3f8845a3bfe2c87e423d62438c6) | 22:40:13 | 63093216 | 23:22:30 | 23:39:54 |
| Independent production sample | `b95e668a` |  | 23:18:35 | 63093235 | 23:22:47 | 23:23:17 |
| Production reconstruction, first attempt | `b95e668a` |  | 23:18:35 | 63093236 | 23:22:47 | 23:44:59 |
| Initial cost prediction, live timing | `bb23da8a` | [`f4fedcf7`](https://github.com/murnanedaniel/Geant5/commit/f4fedcf792131dcf18cebbf6a8b9a19427482176) | 21:33:10 | 63093249 | 23:23:10 | 23:38:59 |
| Four GPUs with output | `8d1d6d85` | [`e9fbe0b0`](https://github.com/murnanedaniel/Geant5/commit/e9fbe0b020e3a3f8845a3bfe2c87e423d62438c6) | 22:40:13 | 63093249 | 23:23:10 | 23:38:59 |
| Four GPUs without output | `8d1d6d85` | [`e9fbe0b0`](https://github.com/murnanedaniel/Geant5/commit/e9fbe0b020e3a3f8845a3bfe2c87e423d62438c6) | 22:40:13 | 63093250 | 23:23:10 | 23:43:13 |
| One GPU with output | `8d1d6d85` | [`e9fbe0b0`](https://github.com/murnanedaniel/Geant5/commit/e9fbe0b020e3a3f8845a3bfe2c87e423d62438c6) | 22:40:13 | 63093251 | 23:23:13 | 23:44:04 |
| Zero-step test, input selection and build | `4413d9d4` |  | 23:26:40 | 63093412 | 23:26:55 | 23:27:43 |
| One GPU without output | `8d1d6d85` | [`e9fbe0b0`](https://github.com/murnanedaniel/Geant5/commit/e9fbe0b020e3a3f8845a3bfe2c87e423d62438c6) | 22:40:13 | 63094211 | 23:39:20 | 23:46:36 |
| Fixed-input cost replay | `26162ce6` |  | 23:47:05 | 63094594 | 23:49:38 | 23:54:16 |
| Production reconstruction resumed | `b95e668a` |  | 23:18:35 | 63094820 | 13 Dec 00:01:11 | 13 Dec 00:01:53 |

### Steps within allocations

A step can use an allocation that was already running when the prediction
was written. In particular, the screen in job 63093213 was underway when
I specified the zero-step test. Step 1 ran it later on a free GPU.
The cost diagnosis likewise used an existing CPU allocation for its host
build and reduction. Slurm records the same submission and start second
for the steps below.

| Work | PR commit | Author UTC | Slurm step | Submit UTC | Start UTC |
| :--- | :--- | ---: | ---: | ---: | ---: |
| Geometry check | `bb23da8a` | 21:33:10 | 63089733.0 | 21:43:29 | 21:43:29 |
| First rate probe | `7e892aee` | 22:10:32 | 63090743.0 | 22:14:29 | 22:14:29 |
| Split rate probe | `3e49b5d1` | 22:16:10 | 63090822.0 | 22:17:56 | 22:17:56 |
| Boundary probe | `3ce06cea` | 22:21:48 | 63090902.0 | 22:23:08 | 22:23:08 |
| Reference pool | `8d1d6d85` | 22:40:13 | 63091639.0 | 22:44:35 | 22:44:35 |
| Regression pool | `8d1d6d85` | 22:40:13 | 63093213.0 | 23:23:20 | 23:23:20 |
| Production pool | `b95e668a` | 23:18:35 | 63093235.0 | 23:23:22 | 23:23:22 |
| Zero-step test on a free device | `4413d9d4` | 23:26:40 | 63093213.1 | 23:33:50 | 23:33:50 |
| Live four-GPU timing | `8d1d6d85` | 22:40:13 | 63093249.0 | 23:39:05 | 23:39:05 |
| Screen comparison | `8d1d6d85` | 22:40:13 | 63093216.1 | 23:39:55 | 23:39:55 |
| Initial production processing | `b95e668a` | 23:18:35 | 63093236.0 | 23:45:03 | 23:45:03 |
| Instrumented host build | `26162ce6` | 23:47:05 | 63093236.1 | 23:48:25 | 23:48:25 |
| Replay measurement | `26162ce6` | 23:47:05 | 63094594.0 | 23:54:21 | 23:54:21 |
| Local production fingerprint check | `b95e668a` | 23:18:35 | 63093236.6 | 23:56:13 | 23:56:13 |
| Replay reduction | `26162ce6` | 23:47:05 | 63093236.12 | 13 Dec 00:01:35 | 13 Dec 00:01:35 |
| Production gate after table export | `b95e668a` | 23:18:35 | 63094820.4 | 13 Dec 00:14:55 | 13 Dec 00:14:55 |
| Production gate on all required inputs | `b95e668a` | 23:18:35 | 63094820.6 | 13 Dec 00:17:19 | 13 Dec 00:17:19 |
| Independent error checks | `b95e668a` | 23:18:35 | 63094820.7 | 13 Dec 00:18:12 | 13 Dec 00:18:12 |

The times describe launches, including failed and interrupted attempts.
Step 63093236.12 finished the replay reduction before the allocation
was cancelled during file hashing. Job 63094820 completed those hashes.
The [integrated checks](#integrated-checks) explain which outputs were
retained and how the production comparison finished.

## Prediction before the first build

I expect 24 ms per event on four A100 for calorimeter transport with output. I give a range of 12 to 65 ms.
The charged kernel alone in job 63085429 implies 5.50 ms at the step count of job 63045412 with ideal scaling.
For the prediction I allow another charged kernel's worth for navigation, then a similar time for photons.
I allow the remaining time for the queue, hit and truth records, the CPU exchange and the end of the batch.
This is above the 9.3 ms allowance. The most uncertain part is how often a shower leaves and returns.
Measure the fraction of time spent waiting for the host.

For the first smoke test I expect the geometry exporter to cover the six calorimeter regions of job 63085096.
I expect at least 99% of the first boundary distances to agree with the independent navigator
within one micrometre. Count every disagreement, including the destination and zero-length cases.
A disagreement is a diagnostic. Resolve it or route the query through Geant4 before a physics claim.

## Original implementation plan

* Export the placed detector at run start from the Geant4 geometry built by DD4hep.
  Keep daughter order, full path, transformations, solids, region, cuts, material and the sensitive volume ID.
  Intersect each placed solid in its own frame. A gap belongs to its mother. At a corner or an unsupported
  placement return the full incoming state to the host. Validate relocation as well as distance.
* The CPU tracks particles outside the six regions and supplies a bank at birth or entry. Preserve the
  event, root, track, parent, creator, truth links, momentum, time, weight and polarization. A re-entry
  resumes the same particle. A returned flight may produce new roots. Finish an event only after both
  queues and all hand-backs have drained.
* Use separate charged and photon queues. Carry the remaining interaction lengths, safety and scattering
  history between steps. Reconcile each failed step comparison before adopting a charged model.
  For photons include the individual cross sections of the Geant4 general process, Rayleigh scattering,
  Compton scattering, pair production and the Livermore photoelectric model. Track atomic relaxation
  products under the official cuts. Hand nuclear interactions to Geant4. Count planes crossed by a
  photon walk separately from the calls to the user stepping action.
* Emit individual contributions with time, position, energy, event and owner. Use DD4hep grid coordinates
  and the actual 64-bit cell identifiers. Keep ancestry and track ends even across host exchanges.
  Sort by event, cell and a deterministic track and step order before summing. Apply the retarded
  readout window to individual contributions. Keep the digitiser's own time selection.
* Check kinetic and rest energy at each interface, with separate terms for pair production,
  annihilation, deposits, the approved electron drop, late tracks and any exchange with matter.
  Record overflows, fallbacks and unsettled histories. A batch with a lost or capped track fails.

## Original measurement plan

Use disjoint events for development and validation. Compare to the official CPU build with the same
options and the same HepMC inputs. Apply the step B workload check separately for each listed quantity,
including live tracks over time and the random draw tails. Require the paired downstream gate with
its power and unresolved quantities stated. Measure warm repeated times with and without hit output
on one and four A100, including host exchange, peak memory, latency, tail drain, device use and spills.
Fix the event sets, batch size, latency and memory limits before taking times. The experimental phase
requires a faithful version that passes the gate.

### First smoke test

Job 63089496 exported the geometry but stopped at the zero-field guard. It reported a fused
multiply-add instruction in the plugin. With floating-point contraction disabled, CPU job
63089733 passed the guard. The exporter found all six calorimeter regions and 29,574 placements.
All 12,096 checks of sensitive cell IDs against DD4hep agreed. The check used three local
points per sensitive volume, with both positive and negative grid coordinates.

Job 63089733 also read the first 10,000 rows per thread from job 63085096. The comparison
used the material mapping of job 63089643. All material and cut couples agreed.
For 467 rays, using the direction to locate the point picked another calorimeter volume.
The step from the recorded placement and the actual Geant4 step both had zero length in all
these cases. Starting in the other volume reproduced the independent navigator distance of step A
within a micrometre for all of them. A continuing track needs to keep its current placement.
The test also found three fallbacks, and some differences in the destination at a crossing.

For the next smoke test I expect the photon tables exported from the general process to reproduce
its interpolation and the low-energy absorption rate to within a relative error of 1e-8.
Check the production material, charge and angular coefficients before a flight.

### Photon table smoke test

Job 63089897 failed the interpolation check. Job 63089938 used the spline curvatures of
Geant4 directly and located a disagreement at a repeated energy. At that energy the Geant4
free vector uses the lower interval. After this correction job 63089993 passed the midpoint
checks and compared the low-energy photoelectric rate with Geant4. Across eight materials,
the largest relative difference was 1.77e-15. Each material had 512 test energies.
The element-specific absorption edges come from the initialized Livermore model.

The CUDA photon kernel compiled in CPU job 63088017, step 4. The host entry, hand-back
and event headers passed syntax checks in job 63089993, step 1. The checks cover table
interpolation on the CPU and compilation. Device sampling, queue management, atomic relaxation,
re-entry and the downstream output still need integrated tests.

For the first device smoke test, take the born and entering EM roots of job 63085096.
Check that each root appears once. Each root starts with fresh interaction depths and
scattering history, since this record omits the history on entry. Allow a counted host request
at an ambiguous location or a pending interaction. The test checks the kernel interface,
energy balance, finite output and contribution scoring. I expect more than 95% of inputs
to take a step and the remaining inputs to request host location. Require zero invalid
results. I expect some photoelectric vacancies to require host deexcitation. The test stops
at one application of the kernel and records no timing.

### Correction to the charged input to the prediction

The original prediction used the cost of job 63085429. That job assigned the wrong material to some
placements. The corrected step A job 63089671 took 8.527 ns per charged input.
Using the official step count of job 63045412 gives 5.54 ms on four A100 for charged steps alone
under perfect balance. The event prediction above stays as written before the tests.

### Integration checks before the first root test

CPU job 63088017 also compiled the device code that feeds the charged step from the actual
placement tree. At a boundary it retains the incoming placement, then takes the first crossing
along the direction in that volume. The same build reads the photon tables of job 63089993
and covers the readout of both grid types. CPU job 63089993 checked the syntax of the host code
for entry, hand-back and event ownership. A host request for a shell vacancy carries its energy
through the hand-back. Its products and residual deposit must account for this energy before the
event can finish.

### One step on the device

GPU debug job 63090548 failed the energy audit with a maximum residual of about 8e-8 MeV
on each of the two partitions that printed results. The difference is twice the mismatch in
electron rest mass between the charged implementation and G4HepEm. Job 63089993 exported
a pair threshold of 1.02199782 MeV from Geant4. The new check requires twice the device
mass to equal that threshold and the mass to agree with G4HepEm.

GPU debug job 63090592 used the unified mass and the original tolerance. On the roots of
job 63085096 it gave the following counts.

| Check in job 63090592 | Result |
| :--- | ---: |
| Inputs | 576,530 |
| Took one step | 576,500 |
| Requested location before the step | 30 |
| Contributions inside the window | 4,892 |
| Low-energy secondary electrons dropped | 135,501 |
| Invalid outputs | 0 |
| Largest absolute energy residual | 7.28e-12 MeV |

The vacancy requests still carry their binding energy and the host still has to process them.
The next test needs daughter scheduling, persistent charged state, the return of tracks from
Geant4, protected hits, and verification of the ordered output against DD4hep.

## Diagnosing the tungsten length shift before extending the kernel

Job 63088017 found a +0.167% shift in mean true length for electrons. The energy band is 1 to 10 MeV in
TungstenDens24. The pre-step safety ranges from 0.001 to 0.1 mm. I predict that the largest term
is reuse of the bremsstrahlung cross section. Geant4 keeps a bound between steps until
the energy or material changes enough. The replay evaluates a fresh bound at each step.
The direct test is to recompute the limiting lengths on the original streams, substituting
one process at a time, then both. For continuing tracks, the next pre-step record contains
the previous mean free paths. Use them as a diagnostic only. Count the rows for which they
are unavailable. Check the unmodified calculation against the saved GPU paths first.
Report event-paired changes and isolate the remaining shift.

For the geometry check I expect the device code, using the current placement at a surface,
to recover over 99% of the 987,090 zero steps in job 63088017. Record every exception and
check both the time and the destination when the distance is zero. Check the electron mass
against the pair threshold of job 63089993 and the value in G4HepEm before either test.

### First path diagnostic

GPU job 63090743 used selection job 63090707 and build 63090735. The baseline reproduced
every tungsten length from job 63089039. Of 14,272,554 inputs, 13,971,067 had a following
record for the same track. For the others each substitution retains the original rate.

| Mean true length relative to Geant4, job 63090743 | Shift (%) | Paired standard error (%) |
| :--- | ---: | ---: |
| Original replay | +0.1669 | 0.0171 |
| Geant4 ionisation rate | +0.1460 | 0.0172 |
| Geant4 bremsstrahlung rate | −0.0019 | 0.0171 |
| Both | −0.0227 | 0.0171 |

Here the error comes from the event sums of GPU length minus the fitted ratio times CPU length.
The next diagnostic splits the bremsstrahlung substitution into unchanged and refreshed mean free
paths. I expect most of the effect in the unchanged group. For the geometry test I expect the
remaining misses to cluster at grazing angles or coincident faces.

For the independent rate audit, export the Geant4 cross sections at their own knots and
compare interpolated values with the process for each material and charge. I expect agreement
to 1e-10 in units of inverse mm or relative error for rates above one per mm. During a CPU event
compare the predicted bound with every actual process call after it updates, using a tolerance
of 1e-9 on the same scale. Compare the exported user step limits against the limiter in the same run.

GPU job 63090822 repeated the calculation with split substitutions. When the Geant4
bremsstrahlung mean free path was unchanged from the preceding step, substituting it alone
changed the mean true length shift from +0.166895% to −0.002387%. Substitution on refreshed
steps alone left +0.167384%. Thus the discrepancy in this bin comes mainly from using a
fresh bremsstrahlung bound where Geant4 keeps its previous value.

In job 63090866, step 1, the missed zero-length cases included grazing tracks.
Roundoff in the distance normal to the surface becomes a much larger error when divided
by a small directional cosine. The fix applies the Geant4 surface tolerance to the normal
distance first. I expect all the zero-length exits of job 63088017 to remain at the same
position. Verify the destination separately when the next placement is available.

### Live rates and geometry

The CPU check of job 63090854 found a cross section mismatch. The log lookup in the pinned
Geant4 library has a special value at the top of the energy grid. Exporting it from Geant4
and using the regular lookup for a decreasing interval gave the following checks.

| Job 63090933 | Result |
| :--- | ---: |
| Energies compared per charge, process and material | 768 |
| Bound updates compared with live Geant4 | 6,827,214 |
| User step limiter checks | 287,670 |
| Failed checks | 0 |
| Maximum absolute difference scaled by the larger of the rate and one inverse mm | 3.14e-16 |

Job 63090902 classified 987,087 of the 987,090 Geant4 zeros at boundaries as zero exits.
All 43,449,243 other moving boundary inputs retained a positive exit distance. Each of the
three remaining cases started in a stave immediately after leaving a plate through its side.
The CPU record in job 63087865 has two zero steps in succession, back into the plate and
out again. The same position, direction and stave then give a positive step. We need the
navigation history to distinguish them. Keep those surface transitions with the Geant4
navigator and count them as fallbacks.

## Frozen protocol for the complete shower test

The original plan in `8d1d6d85` reserved golden offsets 0 to 15 for
development. It assigned 128 events starting at offset 128 to the first
paired comparison, with base seed 53001. The subsequent handoff repair
used an event from this set, making it a development and regression screen.
The [independent production sample](#independent-comparison-to-the-production-reference)
remained separate from development.

Apply the official time, readout, truth and electron-drop rules on both sides. Run the standard
downstream chain. Report each gate quantity, its paired shift and two standard errors,
and estimated power at zero shift under the normal approximation of step A. The tolerance
is 0.1% and an interval crossing either boundary is unresolved. Stop the comparison at a
resolved failure. A small screen can reject a candidate. Passing requires the full reference.

For timing use one event per worker in flight, at most 131,072 resident tracks per launch
and at most 32 GB device memory per GPU. Use the first eight development events on one GPU
and partition the same set across four GPUs. Warm up separately and repeat three times
with and without scoring. Set a latency limit of 60 seconds per event and report overruns.
Time the whole exchange and separately the CUDA kernels. Collect queue occupancy, tail
time, device utilization and memory. Any lost or capped track, unaccounted energy, or
failure of a workload check invalidates a band assignment. The earlier prediction applies.

## Checks before the paired comparisons

The serial writer stores two copies of an event. Table conversion in job 63091921
refused the duplicate event numbers. Job 63092519 then showed that the event header
holds the generator number, while Geant4 numbers events locally from zero. The
reconstruction now checks the ordered headers against each HepMC slice. It checks
the duplicates with the physics gate fingerprint, keeps the first copy of each
event and checks every retained fingerprint again. The fingerprint excludes the
wall-clock time stamp and run metadata.

Job 63092003 exposed another consequence of local numbering. With a Philox key
made from the local event and track, different workers could draw the same stream.
I discarded that smoke result and stopped screen job 63092564.
I also cancelled four pending timings.

| Cancelled timing | With output | Without output |
| :--- | ---: | ---: |
| Four devices | 63092636 | 63092640 |
| One device | 63092643 | 63092645 |

The revised key packs the worker seed
and local event into two 16-bit fields and uses the track ID for the other key word.
The launcher checks the fields against the process seeds and rejects repeated keys.
The host plugin was built in job 63091925, step 3. Its CUDA library comes from job
63091577. Job 63092680, step 1, also compiled the charged replay with the regression
check from [step A](gpu_exact_step.md).

### Independent comparison to the production reference

The 128-event regression screen uses a matched CPU pool. The independent
validation sample consists of 256 production events. To test the candidate
against the [decision 0005](../decisions/0005-physics-gate-design.md)
reference population, also use the official configuration with the electron drop
from job 63015064. Take events 0 to 63 from each of its first four runs.
These are the even runs from 1000 through 1006. Give each process its run number as seed and the complete
original generator file. Check all 80 reference files against the SHA256 values
in the gate record, before pairing by run, generator digest and event ordinal.

I expect at least one failure at the family-wise level, given the charged-step
differences and the restart of scattering history. Use the same 66 quantities,
the same 0.1% tolerance and the same power report. Show both samples separately.
Use the comparison to job 63015064 for the production verdict. Only 256 events
contribute to its paired errors. Even zero failures here would leave the full
test outstanding. The prediction and the two event sets are fixed before either
downstream comparison.

## Test of zero steps through the complete step interface

The navigation test in job 63090902 stops at the distance calculation.
Repeat all 987,090 moving zero-length inputs of job 63090707 using the live device
library. Draw fresh interaction depths on each input. With a competing boundary
at zero distance this should leave no opportunity for a positive step. I expect
either a hand-back before committing the step, or an exit with zero length,
unchanged time, position and energy and the correct destination wherever there
is a next record. Report each exception. This test is separate from the two
full-event comparisons.

In job 63093213, step 1 ran the executable built by job 63093412 on the idle
second GPU after its worker finished. The result accounts for every original
zero step. The destination check is limited to continuing tracks. The test
ends at a hand-back and does not infer the subsequent step from the GPU output.

| Regression through the live library, job 63093213 | Count |
| :--- | ---: |
| Original moving zero steps | 987,090 |
| Kept by Geant4 before any device step was committed | 8,581 |
| Committed on the A100 | 978,509 |
| Wrong process, nonzero length, movement, time or energy change | 0 |
| Committed steps with an independent destination | 977,444 |
| Destination mismatches | 0 |
| Committed steps with no following record | 1,065 |

## Integrated checks

In GPU job 63092760 one event ran on each A100. CPU job 63092680 checked the
output against the event file. All 682,100 device contributions inside the window
were present with the same cell, energy and time, counting multiplicity. No centre
differed by more than a micrometre. The standard readout check passed on both
serial copies. These tests check format and accounting. An incorrect interaction
distribution can still produce a consistent event.

In job 63092761, worker 1 finished its first event with an outstanding entry to
the device. The next event stopped the job. A track that crossed the time limit
while finishing a protected tracker hit could remain alive in the stepping action.
Suspending it at calorimeter entry put it back through the stacking action, which
discards late tracks. The corrected bridge leaves such a track with the current
Geant4 manager. It uses the same time and position test as the stacking action.
I used this event to diagnose the handoff before running the corrected
bridge. Job 63093213 reused worker 1, local event 0. The worker seed was
53002 and its Philox event key was `3473539072`. The corrected run recorded
one protected late track and balanced the entries and dispositions.
Discarding job 63092761 and the earlier timing in job 63092826 did not
restore independence. The full 128-event set serves as a regression screen.

| Input to the comparisons | Job | Check |
| :--- | ---: | :--- |
| Pinned CPU pool | 63091639 | All four processes finished 32 events each. The launcher failed after verification when a shell script changed during execution. |
| CPU with workload counters | 63091925 | All 37 collections agreed event by event with the pinned pool under the fingerprint test. |
| Regression reference reconstruction | 63092680 | Each of the four summaries matched 32 distinct generator events. |
| Production reference | 63015064 | Job 63092680 checked the hashes of all 80 files against the recorded gate. |
| CUDA library | 63091577 | SHA256 `33a9bf79c36d30d1c93427d9e7c2ee23638d1c2f4093723cfee603bc99126870` |
| Host library with protected entry | 63092680 | SHA256 `8be5ec732721526dde46b292d9ab6cc281abb58a0277763b3a2ddb99661afc84` |

The shared filesystem blocked the second fingerprint read of run 1006 in job
63093236. Before cancelling that job I verified the files in a separate step
on the same node. The local input digest matched the archived output of job
63093235. Both copies of each event agreed. The single-copy file matched
all 37 collections for all 64 events. Job 63094820 checked that file's
digest against the node-local copy and resumed from the same four files.
No event was resimulated or replaced. The recovery launcher is
`resume_gate.sbatch 63093235 63093236`.

Tracking and Pandora ran once on those four inputs. Repeated network
reads also delayed table conversion in job 63094820. For runs 1002
and 1006, `local_tables.sh` reads the node copies used by the event-file
audit. It uses the same tracking and Pandora outputs. Only the output
directory changed in the table configuration. The other two runs use
their completed tables. The checksums of the cached inputs are in
`production-63093235/table-inputs.sha256`.

The production gate in job 63094820 ran as soon as all eight input
tables per run were available. Step 6 checked their event counts and
made summaries in `chain-63094820-paired`. The full converter also writes
two auxiliary truth tables. The independent repeat at the end of that
export in step 4 gave the same four summary digests and all the same
gate quantities. Step 10 checked all 40 tables including the two auxiliary
tables per run. Step 7 independently reproduced all 66 shifts, standard
errors, powers and decisions for each sample.

Step 9 checked 80 tables for the regression screen.
Step 10 checked 40 for the production sample. All event sets and the hashes in the
summaries agreed. The allocation records for jobs 63093236 and 63094820
show cancellation. I stopped the former after the separate fingerprint
verification and the latter after steps 1 through 10 finished. The original
network conversion in step 0 was still repeating work completed on the
read cache. Use the completed outputs in `chain-63094820-paired` and
`chain-63094820-local`. The job steps are listed in `steps.txt`.

The four layout comparisons use the same ordered pairs of input events on each
worker. CPU job 63090919 made the timing input with SHA256
`e95b1b2e124da822f01bde35011adef63aa31b0330b0564e3cc291216c8bfbe8`.
Each worker first processes a separate warm-up event, then its pair three times.
Seeds start at 43001. The event number advances on each repeat. Within each
repeat the four configurations use the same random keys.

## Prediction for the cost diagnosis

Job 63093249 spent most of its exchange time on small batches. I expect more
than half of the kernel time below 1,024 tracks. Combining two independent
events at the same launch index should reduce kernel time per event by
25% to 50%. Even if every step were ready at once, I expect more than
100 ms of kernel service per A100 per event. I expect the host work to
dispatch the steps and stack daughters to exceed one second per event.
For reference, job 63090881 took 8.481 ns per charged input on a large
batch with distances already supplied.

Use the unchanged library of job 63091577 and the first pair after warm-up
on each worker. Keep the exact inputs, including the event and random
counters. Record the original launch sizes and time the host dispatch,
sorting and file write separately. Replay the same steps singly by event,
then pair launches of equal ordinal across two events. Split at the original
capacity. Finally pack all steps into full batches, also separating charged
particles from photons. Check the returned states against the original
launches. The fully packed test assumes knowledge of future steps. It is a
cost diagnostic and cannot deliver an event.

For a credible route, show how to fit the kernel, output and host work in
9.3 ms on four A100. Even with all other work free, balanced device service
must fit in 37.2 ms per event. Charge the observed step counts at the replay
rate before attributing the gap. If even the fully packed replay misses
that allowance and no measured saving would bring it within budget, stop.

### Measuring the difference from step A

For the cost test, the production host library in job 63093249 is the control.
Job 63093236 built a diagnostic host plugin with extra clocks. It uses the
same CUDA library. Each worker saves the first two events after warm-up
in host memory, including every device input and result. The replays run
at the end of the event loop. The extra capture and checking time is
excluded from the GPU and API clocks.

* Single-event replay preserves all launch boundaries.
* Paired replay joins launch number one of the two events, then launch
  number two and so on. It splits any overfull launch at the original
  capacity. The shorter event can finish before the other.
* Packed replay drops the launch boundaries. It preserves all inputs and
  their order, filling the buffer before each call.
* The last two controls use the same packing rule but take only charged
  inputs or only photon inputs. The photon count includes walked planes.
  Both counts include requests for CPU handling.

Every replay compares the state and random counter sent back, including
interaction and scattering history, step lengths, transfer reason, energy
balance, daughters and scored hits. It compares floating-point fields by
bits and ignores unused storage and structure padding. The pairing test
measures device calls. It omits event coordination, queue construction
and result sorting. None of the replay modes can stand in for a new
transport result.

### Binary check

The CPU integration test originally put the step body in a separate function
for both builds. A rebuild in job 63093412 used 155 registers for that form.
The measured kernel from job 63091577 uses 142. Keeping the device body in the
kernel entry point restored byte-identical disassembly in step 1 of job 63093412.
Both instruction listings have SHA256
`51386b2cd506e20826b3a625be2c79e022bba2e14326df122e769badc7bd3ec0`.
The same build separates the old partial timing control from the shower includes.
The partial control now uses the pinned electron mass as well. All performance
and physics tests use the original shared library of job 63091577.

## Reproducing the checks

Use `bench/gpu/shower` in a dedicated checkout named `deliver` below
`/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra` on Perlmutter.
The launchers assume that path and the pinned site installs. They read the
[charged replay inputs](gpu_exact_step.md), the Geant5 plugin at `0386e72`,
and G4HepEm revision `91271093` recorded in job 63092680. CUDA 12.9 targets
the A100. The CFS artifacts require project access.

The first worktree was `phase2a`. The integrated source in `deliver` includes
the changes from PR 158. See the [prediction chronology](#prediction-chronology)
for original commits, author times and Slurm records.
The recorded files are inputs. New job IDs identify rerun directories.

| Stage | Launcher or program | Inputs |
| :--- | :--- | :--- |
| Geometry, cuts, cross sections and checks | `geometry.sbatch` | Geometry output of job 63090933 is the shared input for device runs |
| Tungsten substitutions | `select.sbatch`, `build.sbatch probe`, `probe.sbatch` | The selection uses the original charged replay. The probe takes the build and selection job IDs. |
| Zero-step test | `zero_build.sbatch`, `zero.sbatch` | Pass the build ID to the device job. Job 63093213 used the same four partitions in sequence. |
| Hybrid libraries | `live_build.sbatch` | The library argument in pool commands names the part after `link-` in the build directory. |
| Regression CPU baseline | `reference.sbatch`, `profile.sbatch` | The profile takes the plugin directory suffix and the reference job ID. Job 63091925 used `63090919-metrics`. |
| Reconstruct reference | `downstream.sbatch 63091639 reference` | The serial input has a verified pair of copies per event. |
| Candidate and workload | `live.sbatch screen 63092680-protected` | The screen has identical slices and seeds to job 63091639. |
| Independent reference sample | `production.sbatch 63092680-protected` | Run numbers and files from job 63015064 |
| Reconstruction | `evaluate.sbatch` and `production_gate.sbatch` | The first takes screen, CPU chain and CPU profile jobs. The second takes the production job. |
| Timing | `timing_input.py`, `live.sbatch timing 63092680-protected` | Append the device count and then `hits` or `off`. The input builder takes the golden file and a new output path. |
| Cost diagnosis | `cost.sbatch 63093236-cost`, `cost_report.sh 63094594` | Run the analysis on a CPU node. It uses the original timings from job 63093249. |
| Checks and reduction | `review.sbatch`, `collect.sbatch` | The review takes pool and chain IDs for screen, reference and production. Collection takes screen, profile, production and the four timings. |

The independent uncertainty check reads the same paired tables and varies
each event's weight by an imaginary increment. Dividing the imaginary part
of the resulting shift by the increment gives its derivative. The sample
standard deviation of the derivatives times the square root of the event
count gives the paired standard error. This also varies the reference
denominator of each ratio and the scale of each residual bias. Job 63093899
reproduced all 66 uncertainties and decisions on the 102,400 pairs in the
archived comparison of the electron drop. The repository gate tests passed
in the same job.
