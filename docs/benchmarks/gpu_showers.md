# Calorimeter showers on the GPU

WP5, December 2026. [Step B requirements](gpu_step_ceiling.md#b-complete-showers)
and the [charged replay](gpu_exact_step.md).

## Decision on phase 2b

Phase 2b stops here. In job 63093216 the hybrid missed the live-track
requirement at every checkpoint. This alone rules out a rate band. An optimization
based on matching this version bit for bit would preserve its behavior without
establishing agreement with Geant4. I ran no search and selected no variants.
There is no phase 2b speed claim.

## The gap between charged replay and showers

There is no credible route to 9.3 ms per event with this implementation.
Even granting advance knowledge of every step and free transfers, the best
of the packing controls takes **37.1 ms per event** at perfect four-way
balance. The [cost prediction and protocol](#prediction-for-the-cost-diagnosis)
were committed in `26162ce6` before the test.

In job 63094594 all returned fields matched the original step results.
One pass over the eight events checked 53,050,140 inputs. Job 63093236
reduced three passes, taking the median of each eight-event mean.
Times are per event on one A100. The paired and packed
tests use future inputs from a recorded shower.

| Fixed inputs, job 63094594 | Launches per event | Kernels (ms) | Exchange including kernels (ms) |
| :--- | ---: | ---: | ---: |
| Original launch order | 4,589 | 3,034.9 | 3,696.1 |
| Pair events by launch index | 2,423 | 1,923.3 | 2,495.2 |
| Fill each launch, original particle order | 50.9 | 323.6 | 767.9 |
| Fill each launch, charged only | 15.1 | 52.3 | 184.2 |
| Fill each launch, photons only | 35.9 | 96.1 | 407.0 |

Three differences from the charged replay matter.

1. Job 63094594 had 1.965 million charged
   inputs per event. At the rate in job 63090881 these would take 16.7 ms,
   with the first surface and placement supplied. The packed charged control
   took 26.62 ns per input, or 3.14 times the replay cost. It includes live
   navigation, rate history, hand-back decisions and scoring. The test does
   not isolate the individual cost of these operations.
2. Job 63094594 had 4.666 million photon inputs
   per event counting the internal planes. The packed photon control took
   20.59 ns per input. Separating species reduced the mixed kernel cost
   to 148.4 ms in total. The photon control alone exceeded the entire
   37.2 ms allowance on one A100.
3. In job 63094594, launches below 1,024 tracks took
   65.5% of the original kernel time. Pairing events saved 36.6%. Filling
   each launch even across generations saved much more, but still left
   8.70 times the allowance in the mixed kernel.

### Host and output costs

The diagnostic in job 63094594 also timed the whole worker over the
24 warm events. It used the same inputs and counters as job 63093249.
These are means, so the first five terms can be added.

| Part of the worker clock, job 63094594 | ms per event |
| :--- | ---: |
| Kernels | 3,082.7 |
| Other time in the device call, including transfers and synchronization | 717.6 |
| Dispatch to Geant4, including callbacks, daughters and host processes | 1,456.7 |
| Remaining host work in the drain, including storage and compaction | 2,505.3 |
| Diagnostic capture, averaged over all warm events | 479.7 |
| Total drain | 8,242.0 |
| Separate sort and cell sums | 14.9 |
| Separate binary contribution write and close | 575.4 |

The file clock includes the shared filesystem. Slow writes varied across
workers. The diagnostic capture also adds memory pressure. Use job 63093249
for the original drain cost. None of these host terms is needed to reject
the cost hypothesis. Even the packed charged control already exceeds the
budget before photons. These measurements apply to this transport and
navigator. They do not imply a lower bound on all GPU implementations.

The measured cost ends the experiment. The remaining physics comparisons
document the candidate. Further physics bisection and the experimental speed
search stop here.

## Downstream comparison

The [physics gate](physics_gate.md) pairs events by the run, generator file
digest and event ordinal. A quantity passes only if the interval within two
standard errors lies strictly inside ±0.1%. A failure at that width must also
survive a Bonferroni correction at 5% across the 66 quantities to establish
a discrepancy for the family. The chance of passing at zero shift uses the
measured standard error and the normal approximation.

### Fresh CPU pool

Job 63092680 reconstructed the reference from CPU job 63091639.
Job 63093216 matched all 128 pairs between that reference and GPU job 63093213. The gate returned
code 4. Three quantities failed individually, none survived the family-wise
correction and 63 were unresolved. No quantity had a half-width below 0.1%,
so the estimated probability of passing at zero shift was zero for each.
The following table shows the individual failures and some inclusive quantities.

| Job 63093216 | Shift (%) | Two standard errors (%) | Individual decision |
| :--- | ---: | ---: | :--- |
| `calo_energy_det10` | +2.374 | 1.932 | Fail |
| `calo_cells_det13` | −4.284 | 3.997 | Fail |
| `calo_cells_det14` | −3.809 | 3.143 | Fail |
| All calorimeter cells | +1.037 | 1.265 | Unresolved |
| All calorimeter energy | +0.816 | 1.429 | Unresolved |
| Truth particles | −1.250 | 2.054 | Unresolved |
| Reconstructed tracks | +0.257 | 1.015 | Unresolved |
| Particle flow energy | +0.078 | 1.199 | Unresolved |

The event-file check in job 63093216 found all 28,214,599 in-window
contributions from the device histories. It matched cell, time and energy
with multiplicity and checked the centres, ordering and uniqueness of step
IDs. The readout test checked cell sums, time limits, parent and daughter
indices and the unique particle link for each stored contribution. Link
validity does not establish that two simulations assigned the same ancestry.
The gate uses the downstream truth and reconstruction quantities for that
statistical comparison.

## Step B workload

CPU job 63093216 analysed 128 paired events. GPU job 63093213 and CPU
profile 63091925 used the same generator inputs.

The workload failed. Of 38 comparisons, 27 were
within the specified 20%. All ten live-stack comparisons failed. The original
secondary count also failed. The two counters see the electron drop at
different points, as shown below.

| Mean per event in job 63093216 | CPU | Hybrid | Change |
| :--- | ---: | ---: | ---: |
| Charged steps | 2,685,612 | 2,720,758 | +1.31% |
| Photon steps | 1,303,710 | 1,301,935 | −0.14% |
| Additional photon planes | 4,858,818 | 4,938,884 | +1.65% |
| Deposits in sensitive layers | 223,057 | 226,469 | +1.53% |
| Energy in sensitive layers (MeV) | 17,960 | 18,163 | +1.13% |
| Deposited energy (MeV) | 776,850 | 782,415 | +0.72% |
| Secondaries reported to the stepping action | 1,335,752 | 823,266 | −38.37% |
| Secondaries before the drop | 1,335,752 | 1,341,740 | +0.45% |

The CPU counts secondaries in the stepping action before stacking. The
hybrid removes some secondary electrons on the device before that action.
Job 63093216 counted 66,364,717 of these early drops. Adding them back to
the count gives the last row. No electron is added to the simulation.
This reconciliation does not change the live-stack failure.

Job 63093236 also estimated uncertainty from the paired event totals of job
63093216. The charged count changed by +1.31% with a two-standard-error
half-width of 1.44%. For daughters before the drop the corresponding
figures are +0.45% and 1.13%. Both intervals include zero. They are too
wide to identify a stable shift of either size. This uncertainty estimate
does not change the 20% workload rule.

All twelve process shares passed in job 63093216. The largest relative
change was −2.82% for bremsstrahlung. The workload record gives the full
process list and draw histograms. The CPU counter measures generator draws
between stepping callbacks, which can include intervening stack and tracking
work. Device counts include the walked planes before a photon step. They
exclude host deexcitation and CPU fallback draws.

| Random draws in job 63093216 | CPU mean | Device mean | CPU 99th | Device 99th | CPU 99.9th | Device 99.9th |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Electron | 15.32 | 16.15 | 32 | 31 | 37 | 36 |
| Positron | 18.09 | 18.29 | 35 | 34 | 48 | 47 |
| Photon | 6.60 | 6.62 | 23 | 23 | 35 | 35 |

### Where the live tracks are

Both routes sample the Geant4 urgent stack plus the current track every
1,024 calorimeter EM callbacks. The CPU follows daughters as they appear.
The hybrid accumulates daughters while dispatching completed tracks from
a batch. The device also has a queue, sampled at each launch. The table
shows event means at fixed fractions of the respective callback or launch
sequences. The two clocks are different. The last two columns cannot be added.

| Progress, job 63093216 | CPU stack | Hybrid stack | Device active |
| ---: | ---: | ---: | ---: |
| 5% | 174.2 | 39,845.3 | 673.3 |
| 15% | 159.5 | 30,183.2 | 2,747.1 |
| 25% | 147.4 | 45,723.6 | 2,932.6 |
| 35% | 134.3 | 52,184.6 | 2,589.2 |
| 45% | 122.6 | 50,543.7 | 2,625.4 |
| 55% | 108.7 | 56,722.5 | 3,642.8 |
| 65% | 95.7 | 42,396.0 | 1,573.3 |
| 75% | 85.0 | 42,193.7 | 434.2 |
| 85% | 71.5 | 24,633.9 | 287.0 |
| 95% | 58.0 | 10,929.7 | 16.9 |

### Accounting for the hand-backs

Job 63093216 verified both identities for every event from job 63093213.
The first counts track visits, including repeated visits by one particle.
The second counts launch slots. A fallback request consumes one slot
but commits no step. The CPU handled a further 74,452 charged steps per
event. No photon callbacks were left over after the device count.

| Visits, job 63093213 | Count |
| :--- | ---: |
| Initial entries, including daughters | 110,758,448 |
| Re-entries | 1,767,012 |
| Total | 112,525,460 |
| Track ends | 109,549,456 |
| Exits | 2,158,647 |
| Returned for CPU tracking | 817,288 |
| Other resumptions inside the calorimeters | 69 |

| Device operations, job 63093213 | Count |
| :--- | ---: |
| Charged steps | 338,727,164 |
| Photon steps | 166,647,732 |
| Additional planes walked | 632,177,169 |
| Hand-back before the step | 817,288 |
| Total slots used | 1,138,369,353 |
| Host nuclear interactions | 23,893 |
| Atomic vacancies sent to Geant4 | 46,176,849 |
| Late continuations kept on CPU at entry | 2 |

Nuclear interactions and vacancies use the host to complete a device step.
The last three rows are separate counters. The peak batch in job 63093213
reached 131,072. Larger banks split into multiple launches. No track was
discarded to satisfy the batch limit.

For each committed step the balance adds the incident energy including rest
mass and energy borrowed from matter. It subtracts the surviving particle,
daughters, local deposit, electron drop, rest mass returned to matter and
any outstanding shell energy. A separate host check closes each vacancy.
Late tracks are still in the outgoing term when that test runs. The largest
absolute step residual was 5.82e-11 MeV in job 63093213. The signed sum
was 1.41e-9 MeV. This checks the EM transfer, up to the point where
Geant4 takes over a nuclear interaction. It does not test the subsequent
hadronic energy balance.

| Energy in job 63093213 | MeV across 128 events |
| :--- | ---: |
| Borrowed rest energy | 61,376,026 |
| Rest energy returned to matter | 61,501,544 |
| Deposits including host completion of device steps | 98,429,563 |
| Electron kinetic energy removed before stacking | 7,097,094 |
| Kinetic energy at late handoff | 3,335 |

## Time with four A100

Job 63093249 took 3,062 ms of device time per event in the kernels alone.
Even perfect balance over four GPUs gives 765.6 ms per event. That exceeds
the 9.3 ms allowance by a factor of 82. It exceeds the 4.8 ms line by a
factor of 159. The prediction of 24 ms included output. The measured time
already exceeds it before output. The comparison to the two lines is a cost
diagnostic because the workload failed.

Job 63093249 averaged 0.959 million device charged and photon steps per
second per A100 over the warm kernels. This counts steps with the same
callback convention as the workload table. It excludes additional photon
planes from the numerator. The two targets in job 63064978 are 88 and
144 million official steps per second per A100. The observed counts in
this hybrid cannot establish a rate in official steps.

| Job 63093249, ms per event | Repeat 1 | Repeat 2 | Repeat 3 |
| :--- | ---: | ---: | ---: |
| Kernels | 3,017 | 3,062 | 3,115 |
| Exchange including kernels | 3,724 | 3,774 | 3,793 |
| Of which, launches below 1,024 tracks | 2,176 | 2,204 | 2,280 |
| Drain including exchange and host callbacks | 7,890 | 7,973 | 7,656 |
| Final contribution sort and cell sums | 15.0 | 15.3 | 14.8 |

The rows are per worker event. The clocks overlap, so do not add the rows.
In the middle repeat of job 63093249 the worker sent 1.92 GB and received
4.24 GB per event. A track that survives a step is sent again. The median
drain of 7,890 ms includes the time spent placing daughters and completing
host interactions. Perfect balance of that work across four workers would
still take 1,973 ms per event.

![Launches below 1,024 tracks made up 82% of launches and 6.9% of the work.](img/gpu_shower_launches.svg)

Job 63093249 spent 2,204 ms of the median exchange time in these small
launches. This is a measured part of the drain. It does not predict how
much time another scheduler could save.

### One and four devices

Job 63093236 checked the same four worker seeds and event keys across all
timing jobs. All 28 events including warm-up had the same transport counters
in each configuration. The one-device run shares the A100 across four
processes. The four-device run assigns one A100 to each process. The table
uses the [timing definitions](#timing-definitions) below.

| Job | A100 | EM output | Median repeat (ms/event) | Warm pool (ms/event) | Maximum latency (s) | Peak MiB per device | Mean GPU use |
| :--- | ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 63093249 | 4 | On | 7,824 | 4,696 | 16.79 | 881 | 24.8% |
| 63093250 | 4 | Off | 5,757 | 3,927 | 16.70 | 881 | 26.7% |
| 63093251 | 1 | On | 9,086 | 5,793 | 24.37 | 3,509 | 65.6% |
| 63094211 | 1 | Off | 11,842 | 6,323 | 22.00 | 3,509 | 66.0% |

The speedup in median repeat time from one to four A100 was 1.16 with
output in jobs 63093251 and 63093249. Without output it was 2.06 in jobs
63094211 and 63093250. Over the entire warm pool the corresponding
speedups were 1.23 and 1.61. The four processes reached the repeats at
different times. Variation in worker start and finish times affects the
repeat clock. Turning output off even increased wall time on one device,
so subtracting total times would be a poor estimate of scoring cost.

| Job | Kernel ms | Exchange ms | Drain ms | Small-batch exchange ms | Peak sum of process RSS (GB) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 63093249 | 3,062 | 3,774 | 7,890 | 2,204 | 16.83 |
| 63093250 | 3,075 | 3,694 | 7,664 | 2,181 | 16.56 |
| 63093251 | 4,815 | 8,907 | 12,992 | 6,461 | 17.27 |
| 63094211 | 4,336 | 7,646 | 11,680 | 5,516 | 16.49 |

These are median service times per worker event. When four processes share
one A100, CUDA events include time spent waiting for other contexts.
The service clocks then overlap. Job 63093236 found the same peak launch
of 127,626 tracks in every configuration. Every observed latency and sampled
device memory use stayed under the stated limits. The compiler in job
63091577 reported a 2,488 byte stack frame per thread with zero spill loads
and stores. The occupancy limit reported by CUDA in job 63093249 was 18.75%.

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

Use golden events at offsets 0 to 15 for development. For the first paired physics comparison
use 128 disjoint golden events from offset 128 with a fresh run seed of 53001. Apply the
official time, readout, truth and electron-drop rules on both sides. Run the standard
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

## What runs where

The hybrid uses the tracking managers and event callbacks of the Geant5 plugin at
`0386e72`. Each process owns one CUDA stream. A new electron, positron or photon
in the calorimeter goes into a pending bank. A particle entering from another region
is suspended at the boundary. The worker keeps the Geant4 track, including its user
information, and saves the interaction depths from its last step. On a return it also
restores the next unused Philox counter. The range and scattering history persist
inside a device flight. A new flight initializes the scattering history again.

The GPU advances the active particles one step per launch. Charged particles and
photons share a queue. The host compacts the survivors and keeps each particle's
sequence of steps. It dispatches completed sequences in bank order. Geant4 assigns
daughter IDs, handles the stack and propagates outside the calorimeters. The host also
handles vacancies, nuclear interactions and ambiguous navigation. These choices add
a transfer and a synchronization to every wave. They allow the standard sensitive
detector, readout, tracking and truth callbacks to see individual steps.

The device intersects the placed solids, including the holes in polyhedra, in their
local coordinates. On attachment, the host checks the exported hierarchy, transforms,
faces, readout and materials against the live geometry. The field options agree with
the reference. Only the six zero-field calorimeter regions use the device step.
A photon still crosses each intervening material. The counters distinguish planes
internal to the electromagnetic stack from steps sent to the user action.

Job 63092519 checked both guards against the three exceptions of job 63090902.
In all three, the preceding plate exit went directly into the stave. The later
point in the stave was also within the surface tolerance of a daughter. Either
guard sends the track to Geant4 before the ambiguous step. The local track stays
on the host thereafter. A fourth consecutive zero step also triggers hand-back
from the last committed state. This limit changes the route and keeps the track alive.

### Checks before validation

The serial writer stores two copies of an event. Table conversion in job 63091921
refused the duplicate event numbers. Job 63092519 then showed that the event header
holds the generator number, while Geant4 numbers events locally from zero. The
reconstruction now checks the ordered headers against each HepMC slice. It checks
the duplicates with the physics gate fingerprint, keeps the first copy of each
event and checks every retained fingerprint again. The fingerprint excludes the
wall-clock time stamp and run metadata.

Job 63092003 exposed another consequence of local numbering. With a Philox key
made from the local event and track, different workers could draw the same stream.
I discarded that smoke result and stopped validation job 63092564.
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

The 128-event screen uses a fresh matched CPU pool. To test the same frozen
candidate against the [decision 0005](../decisions/0005-physics-gate-design.md)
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

### Test of zero steps through the complete step interface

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

| Regression through the validation library, job 63093213 | Count |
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
Job 63093213 reported one such track in that event. Its entries and dispositions
balanced. I discarded job 63092761 and the earlier four-device timing in job
63092826.

| Input to the comparisons | Job | Check |
| :--- | ---: | :--- |
| Pinned CPU pool | 63091639 | All four processes finished 32 events each. The launcher failed after verification when a shell script changed during execution. |
| CPU with workload counters | 63091925 | All 37 collections agreed event by event with the pinned pool under the fingerprint test. |
| Fresh reference reconstruction | 63092680 | Each of the four summaries matched 32 distinct generator events. |
| Production reference | 63015064 | Job 63092680 checked the hashes of all 80 files against the recorded gate. |
| CUDA library | 63091577 | SHA256 `33a9bf79c36d30d1c93427d9e7c2ee23638d1c2f4093723cfee603bc99126870` |
| Host library with protected entry | 63092680 | SHA256 `8be5ec732721526dde46b292d9ab6cc281abb58a0277763b3a2ddb99661afc84` |

The four layout comparisons use the same ordered pairs of input events on each
worker. CPU job 63090919 made the timing input with SHA256
`e95b1b2e124da822f01bde35011adef63aa31b0330b0564e3cc291216c8bfbe8`.
Each worker first processes a separate warm-up event, then its pair three times.
Seeds start at 43001. The event number advances on each repeat. Within each
repeat the four configurations use the same random keys.

### Timing definitions

* Kernel time comes from CUDA events. The exchange clock spans input copy,
  execution and output copies. It includes synchronization. The tail counts
  exchange time for launches below 1,024 active particles.
* Drain time starts at the tracking manager's flush and ends after dispatch,
  including the exchange, host callbacks and daughter stacking. The separate
  cell clock measures the final sort and sums. Writing the binary contribution
  file follows that clock.
* With scoring off, the device omits contribution output and the bridge skips
  the calorimeter hit callback for its steps. Geant4 still processes the rest
  of the detector and keeps its truth callbacks. Both configurations write
  the rest of the event. The cost difference includes the change in output size.
* For a repeat, take the interval from the earliest worker cycle start to the
  last cycle end and divide by the eight events. Report the median of these
  three rates in ms per event. Workers run independently, so intervals can
  overlap. Also give wall time over all warm events divided by 24. The complete
  pool includes CPU transport. Per-flight clocks omit that work and file I/O.
* The sampler records utilization and memory once a second. Keep observations
  on assigned devices with at least 500 MiB allocated, including idle time.
  A sampled maximum can miss a short peak. The launch limit is independent of
  the total number of queued tracks.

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
the changes from PR 158. The original prediction was commit `f4fedcf7`,
carried here as `bb23da8a`. The protocol was `e9fbe0b0`, now `8d1d6d85`.
The independent production comparison was specified in `b95e668a`.
Code paths use the recorded inputs so reruns never replace these data.

| Stage | Launcher or program | Inputs |
| :--- | :--- | :--- |
| Geometry, cuts, cross sections and checks | `geometry.sbatch` | Geometry output of job 63090933 is the shared input for device runs |
| Tungsten substitutions | `select.sbatch`, `build.sbatch probe`, `probe.sbatch` | The selection uses the original charged replay. The probe takes the build and selection job IDs. |
| Zero-step test | `zero_build.sbatch`, `zero.sbatch` | Pass the build ID to the device job. Job 63093213 used the same four partitions in sequence. |
| Hybrid libraries | `live_build.sbatch` | The library argument in pool commands names the part after `link-` in the build directory. |
| Fresh CPU baseline | `reference.sbatch`, `profile.sbatch` | The profile takes the plugin directory suffix and the reference job ID. Job 63091925 used `63090919-metrics`. |
| Reconstruct reference | `downstream.sbatch 63091639 reference` | The serial input has a verified pair of copies per event. |
| Candidate and workload | `live.sbatch screen 63092680-protected` | The screen has identical slices and seeds to job 63091639. |
| Independent reference sample | `production.sbatch 63092680-protected` | Run numbers and files from job 63015064 |
| Reconstruction | `evaluate.sbatch` and `production_gate.sbatch` | The first takes screen, CPU chain and CPU profile jobs. The second takes the production job. |
| Timing | `timing_input.py`, `live.sbatch timing 63092680-protected` | Append the device count and then `hits` or `off`. The input builder takes the golden file and a new output path. |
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
### Retained results

The small records are in
`results/gpu-showers-2026-12-12`.
The files below are relative to
`/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/`.
For each large file, the manifest lists its exact path and SHA256.
Run the checksum verification from that directory in a compute allocation.

| Artifact | Path under the project directory | Checksums in the result folder |
| :--- | :--- | :--- |
| Charged and photon data, placements and user limits | `cpu-63085096/`, `geo-63090933/geometry.bin*` | `manifest.sha256` |
| Measured libraries | `link-63092680-protected/lib/` | `manifest.sha256` |
| CPU output and profile | `pool-63091639/reference/`, `pool-63091925/profile/` | `manifest.sha256` |
| Fresh comparison, binary contributions and EDM4hep | `pool-63093213/screen/` | `manifest.sha256` |
| Independent production sample | `pool-63093235/run_*/production/` | `manifest.sha256` |
| Timing files and input | `pool-<timing job>/timing/`, `timing-input.hepmc3` | `manifest.sha256` |
| Step and zero-step subsets | `select-63090707/`, `zero-63093412/` | `build-63093412/manifest.sha256` |
| Before and after CUDA disassembly | `check-build-63093412-inline/` | `build-63093412/instructions.sha256` |

Job 63093236 produced `report-63093236/manifest.sha256` with 577 entries.
Its SHA256 is `52d857bfb06f7172b1d03d29baa7cef6ba1e78c1895b154c80b55bdd8ca7b2e3`.
Each gate record also includes the paths and hashes of the per-event
Parquet summaries it actually read.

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
