# Calorimeter showers on the GPU

WP5, December 2026. [Step B requirements](gpu_step_ceiling.md#b-complete-showers)
and the [charged replay](gpu_exact_step.md).

## Step B decision

The hybrid does not qualify for a speed band. The live kernels alone
exceeded the 9.3 ms allowance. The clocks below measure different work.
The live test advances showers and produces output. The replay feeds the
recorded inputs back to the kernels in the original launch order.
Both ideal times divide the unrounded kernel time by four.

| Experiment | Job | Kernel ms per event on one A100 | Ideal ms per event on four A100 |
| :--- | ---: | ---: | ---: |
| Live showers with output | 63093249 | 3,062.35 | 765.59 |
| Fixed-input replay | 63094594 | 3,034.90 | 758.73 |

The [prediction chronology](gpu_shower_methods.md#prediction-chronology)
links each prediction to the Slurm job or step that tested it.

| Requirement | Finding | Evidence |
| :--- | :--- | :--- |
| Workload | Failed at all ten live-track checkpoints | [Job 63093216](#step-b-workload) |
| Geometry and hand-back | Placed ODD geometry, returns to Geant4, no unmatched launches or visits | [Jobs 63093213 and 63093216](#accounting-for-the-hand-backs) |
| Output | Per-event deposits, window, cell sums and particle links checked | [Job 63094820](#independent-production-sample) |
| Physics | No passes in either sample. No failure survived the family-wise correction. | [Regression screen and independent test](#downstream-comparison) |
| Rate | Exceeded budget even in the fully packed controls | [Job 63094594](#the-gap-between-charged-replay-and-showers) |

## Decision on phase 2b

Stop before experimental optimization. A search that matched the candidate
bit for bit would preserve a workload that already failed. I ran no search
and selected no variants. The packing measurements below diagnose cost on
fixed inputs and make no change to event transport.

## The gap between charged replay and showers

There is no credible route to 9.3 ms per event with this implementation.
The best measured packed control in job 63094594 took **37.1 ms per event**
at ideal four-way balance. It packed charged and photon inputs separately,
assumed every future step was available and excluded transfers. This
measurement cannot bound other schedules or kernels. The [cost prediction and protocol](gpu_shower_methods.md#prediction-for-the-cost-diagnosis)
were committed in `26162ce6` before the test.

In job 63094594 all returned fields matched the original step results.
One pass over the eight events checked 53,050,140 inputs. Job 63093236
reduced three passes, taking the median of each eight-event mean.
Times are per event on one A100. The paired and packed
tests use future inputs from a recorded shower.

| Fixed inputs, job 63094594 | Launches per event | Kernels (ms) | Exchange including kernels (ms) |
| :--- | ---: | ---: | ---: |
| Replay in original launch order | 4,589 | 3,034.90 | 3,696.1 |
| Pair events by launch index | 2,423 | 1,923.3 | 2,495.2 |
| Fill each launch, original particle order | 50.9 | 323.6 | 767.9 |
| Fill each launch, charged only | 15.1 | 52.3 | 184.2 |
| Fill each launch, photons only | 35.9 | 96.1 | 407.0 |

The event mix matters to the comparison. For example, the first worker
of smoke job 63092760 counted 3.152 million charged callbacks. At the
8.481 ns rate of job 63090881 that would cost 26.7 ms on one A100.
The following comparison uses the actual inputs to the packing controls.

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

The file clock includes the shared filesystem. In job 63094594 the median
write took 91.5 ms and the longest took 10.9 seconds. The diagnostic capture also adds memory pressure. Use job 63093249
for the original drain cost. None of these host terms is needed to reject
the cost hypothesis. Even the packed charged control already exceeds the
budget before photons. These measurements apply to this transport and
navigator.

Even if we were able to recover the full step A rate on the charged inputs,
only 20.5 ms per A100 would remain from the allowance in job 63094594.
That permits 4.40 ns per photon input, including the internal planes, with
all output and dispatch free. The measured 20.59 ns would have to improve
by a further factor of 4.7. Nothing in this experiment demonstrates those
savings. The measured cost ends both the physics bisection and the speed
search for this implementation.

## Downstream comparison

The [physics gate](physics_gate.md) pairs events by the run, generator file
digest and event ordinal. A quantity passes only if the interval within two
standard errors lies strictly inside ±0.1%. A failure at that width must also
survive a Bonferroni correction at 5% across the 66 quantities to establish
a discrepancy for the family. The chance of passing at zero shift uses the
measured standard error and the normal approximation.

### Development and regression screen

I used worker 1, local event 0 of job 63092761 to diagnose the protected-hit
handoff. The corrected job 63093213 reused that event. Its
[dispatch record](https://github.com/murnanedaniel/Geant5/blob/360b974ded118e1e534903945b0fd95480d2467b/results/gpu-showers-2026-12-12/workload-63093216/dispatch.csv#L34)
shows one protected late track with Philox event key `3473539072` and
worker seed `53002`. I therefore classify the entire 128-event comparison
as a development and regression screen. Only the separate 256-event
production sample provides independent validation.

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

### Independent production sample

The production sample was independent of the handoff repair.
Job 63093235 ran the first 64 events in each of the first four production
files of job 63015064. The official comparison uses the 102,400-event
reference with the approved drop. Only the 256 paired events enter its
uncertainty. The paired quantities include the tracker, truth, calorimeters
and particle flow. The full reference size is not the size of the new test.

The readback in job 63094820 checked 68,582,734 particle links. Every one
of the 56,256,118 in-window deposits in the device histories matched a
contribution in the file. Every cell passed the independent sum check.
The largest local energy residual in job 63093235 was 5.82e-11 MeV.
These results use one copy per event after the
[serial-file checks](gpu_shower_methods.md#integrated-checks).

The production test in job 63094820 returned code 4. None of the
individual failures survived the family-wise correction. There were
no passes and 63 unresolved quantities. Every two-standard-error half-width
exceeded 0.1%. The estimated probability of passing at zero shift was
therefore zero for all quantities. The prediction of a family-wise
failure did not hold.

| Job 63094820 | Shift (%) | Two standard errors (%) | Individual decision | Family-wise failure |
| :--- | ---: | ---: | :--- | :--- |
| `res_abs_phi` | +2.963 | 2.832 | Fail | No |
| `res_abs_qop_rel` | +5.987 | 5.847 | Fail | No |
| `bias_d0` | −4.957 | 4.399 | Fail | No |
| `calo_energy_det10` | −0.021 | 1.197 | Unresolved | No |
| `calo_cells_det13` | −0.059 | 2.786 | Unresolved | No |
| `calo_cells_det14` | +1.240 | 2.483 | Unresolved | No |
| `calo_cells` | −0.336 | 0.894 | Unresolved | No |
| `calo_energy` | −0.012 | 0.710 | Unresolved | No |
| `particles` | +0.252 | 1.652 | Unresolved | No |
| `tracks` | +0.092 | 0.709 | Unresolved | No |
| `pfo_energy` | +0.934 | 1.178 | Unresolved | No |

The three nominal failures differ from those in the regression screen.
For the bias in the transverse impact parameter, the unit is a percent
of the reference mean absolute residual. The other shifts are relative to
the reference means or ratios. There is no basis here for a claim of
equivalence or for singling out a particular physics model as the cause
of a downstream difference.

## Step B workload

CPU job 63093216 analysed the 128 paired events in the regression screen. GPU job 63093213 and CPU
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

## Charged-step corrections

Job 63090822 tested tungsten electrons from 1 to 10 MeV. Restoring only
the reused bremsstrahlung bounds reduced the true-length shift from
+0.1669% to −0.0024%. CPU job 63090933 then checked the live rate updates. The
electron mass agrees with the exported Geant4 pair threshold and G4HepEm.

The boundary test in job 63093213 accounted for all 987,090 moving zero
steps. The device committed 978,509 without movement, energy loss or a
time change. It returned the other 8,581 to Geant4 before stepping. All
977,444 available destinations of the committed steps agreed. See the
[original predictions and diagnostic records](gpu_shower_methods.md) for
the sampling, the three double crossings and the test of the complete step.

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
the reference. Job 63085096 found zero field throughout the charged calorimeter
sample. Only those six regions use the straight-line device navigator. Outside,
Geant4 handles the field. Every worker of job 63093235 checked the central
constant field against 1,226,100 points at initialization.
A photon still crosses each intervening material. The counters distinguish planes
internal to the electromagnetic stack from steps sent to the user action.

Job 63092519 checked both guards against the three exceptions of job 63090902.
In all three, the preceding plate exit went directly into the stave. The later
point in the stave was also within the surface tolerance of a daughter. Either
guard sends the track to Geant4 before the ambiguous step. The local track stays
on the host thereafter. A fourth consecutive zero step also triggers hand-back
from the last committed state. This limit changes the route and keeps the track alive.

## Time with four A100

The live run with output in job 63093249 took 3,062.35 ms per event in
the kernels alone. Ideal balance over four GPUs gives 765.59 ms per event. That exceeds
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

Job 63094820 independently recomputed all shifts and paired errors from
the two sets of Parquet files. A separate calculation reproduced the power
and interval decisions. The gate on the production events also repeated
after the auxiliary truth export with identical summary hashes.

For the pinned builds, launch arguments and independent uncertainty calculation,
see [reproducing the checks](gpu_shower_methods.md#reproducing-the-checks).

## Budget

The Slurm records in `accounting.csv` total 5.887 node-hours against the
20 node-hour cap, including the charged replay, repeated checks and
unsuccessful jobs. GPU allocations used 1.530 node-hours. CPU allocations
used 4.357. Job steps sharing an allocation count once.

## Retained results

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
| Regression screen, binary contributions and EDM4hep | `pool-63093213/screen/` | `manifest.sha256` |
| Independent production sample | `pool-63093235/run_*/production/` | `manifest.sha256` |
| Timing files and input | `pool-<timing job>/timing/`, `timing-input.hepmc3` | `manifest.sha256` |
| Cost controls | `pool-63094594/timing/` | `cost-63094594/files.sha256` |
| Step and zero-step subsets | `select-63090707/`, `zero-63093412/` | `build-63093412/manifest.sha256` |
| Before and after CUDA disassembly | `check-build-63093412-inline/` | `build-63093412/instructions.sha256` |

Job 63093236 produced `report-63093236/manifest.sha256` with 577 entries.
Its SHA256 is `52d857bfb06f7172b1d03d29baa7cef6ba1e78c1895b154c80b55bdd8ca7b2e3`.
Job 63094820 hashed the 44 diagnostic files in
`diagnosis-63094594/files.sha256`. The manifest SHA256 is
`86eb1b92f426ce57b31cc52624360c7b2fe2a6ada8362083a91d95c586526f9b`.
Each gate record also includes the paths and hashes of the per-event
Parquet summaries it actually read.
