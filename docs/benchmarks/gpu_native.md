# GPU-native ODD electromagnetic showers

## Decision

The engine did not qualify. The control arm of job 63122107 delivered
1,024 distinct events at **9.286 ms per event on four A100s**.
All five trials were under 9.3 ms. This was the only
single-pass success in the [five-allocation panel](#how-often-did-delivery-reach-93-ms).
Three other allocations of the same binary were slower.
The [longest delivery test](#one-pass-over-four-complete-files)
in job 63124925 took **9.497 ms per event**. The clock
ends at host receipt, before decoding, Geant4 continuation
and DD4hep output.

Job 63123874 processed [5,120 complete golden events](#four-complete-generator-files).
Regional Celeritas led **96.98 to 104.18 ms per event**
through exit. Native took 7.4% longer
on the same node. The native reader also took longer
in the event loop.

The physics requirement remains open. The independent test of the
suspension repair in job 63112424 gave **zero passes, two
individual failures and 64 unresolved quantities**. Neither
failure survived the family-wise test. None of the intervals
was narrow enough to establish 0.1% equivalence.

A [reconstructed precision pilot](gpu_gate_precision.md#precision-after-tracking-and-particle-flow)
in job 63123015 reduced tracker and calorimeter dispersion.
Even at zero true shift only 28 quantities projected to
90% power at the full reference size with host sharing.
Adding [a shared first photon flight](gpu_gate_precision.md#reconstruction-with-the-reservation-placebo)
in job 63124265 gave 27 quantities, the same as its
placebo. The [track comparison](gpu_gate_precision.md#one-sided-matches-contributed-most-after-coupling)
in job 63125488 attributed 60.4% of the relative q/p
bias variance to states matched on only one side. These
32 development events cannot supply a new verdict.

In the initial 512-event comparison, regional Celeritas led
native on [complete golden events](#full-events-from-hepmc)
in both launch orders. This includes both the DD4hep loop
and the interval from process launch through exit. The
default Celeritas setup was slower in the loop. All four
comparisons used the same 512 events. The clocks below
are node milliseconds per event.

| Job | Celeritas scope | First | Native loop | Celeritas loop | Native through exit | Celeritas through exit |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: |
| 63119977 | Regional | Celeritas | 108.80 | 96.87 | 217.32 | 200.48 |
| 63120763 | Regional | Native | 104.21 | 98.78 | 216.45 | 199.23 |
| 63117887 | Default | Native | 106.90 | 109.00 | 221.78 | 219.60 |
| 63118063 | Default | Celeritas | 107.80 | 110.81 | 215.64 | 225.89 |

On the [same-node worker sweep](gpu_native_experiments.md#regional-worker-sweep)
in job 63121453 the best through-exit clock was 193.23 ms
for regional Celeritas and 215.77 ms for native. Job
63121458 verified the output. The clock includes detector
startup, simulation and file delivery.

In [a second sweep](gpu_native_experiments.md#more-geant4-workers-on-larger-cards)
native won the 32-worker pair in job 63123978. One
Celeritas process finished 25.88 seconds after the
first. Both engines reached their best time in that
sweep at 48 workers per card. Regional Celeritas took
204.20 ms through exit versus 223.25 ms for native.

Native won both pairs in the [storage comparison](gpu_native_experiments.md#checking-auxiliary-output-without-writing-a-second-copy)
of job 63125103. In each pair the Celeritas processes
started their event loops more than 28 seconds apart.
Across the [25 regional comparisons on this sample](https://github.com/murnanedaniel/Geant5/blob/13f9ed103e33160c1ab5c5391136b1aa9073db30/results/gpu-native-2026-12-13/regional-spans.csv),
native was faster through exit in four and in the loop
in three. These are repeated settings and development
variants on the same events. They are not independent
trials. The fastest regional time through exit remained
193.23 ms in job 63121453. The fastest native time was
208.78 ms in job 63121722.

With 32 workers per A100 the native reader was faster than
Celeritas in both launch orders on the same 512 calorimeter
inputs. The [matched results](#longer-matched-run) include
Geant4 continuation, sensitive detectors, truth and DD4hep
event output. The two engines store different truth records.
These runs start at calorimeter input. A complete golden event
starts with HepMC and also includes tracker and hadronic work.

| GPU job | First engine | Native ms/event | Celeritas ms/event | Native saving |
| :--- | :--- | ---: | ---: | ---: |
| 63117460 | Celeritas | 76.15 | 78.08 | 2.5% |
| 63117477 | Native | 77.78 | 81.22 | 4.2% |

The [fresh delivery comparison](#sustained-delivery) includes all
four allocations of the unchanged binary. Their medians
span 9.286 to 9.503 ms per event. This spread exceeds the
margin of the fastest allocation below the target.

The current version uses [Geant4 range curves](gpu_native_experiments.md#testing-the-electron-cut-at-birth)
and preserves [positron annihilation after a late stop](gpu_native_experiments.md#late-annihilation-regression-result).
Earlier candidates lost a daughter in job 63108307 and failed
energy accounting in job 63109120. The later regression in job
63109476 verified that Geant4 rejected both late photons. Those
files were excluded from the independent test.

| Step B requirement | Finding | Job |
| :--- | :--- | ---: |
| Workload | Failed. Only 24 of 38 comparisons were within 20%. | 63109490 |
| Geometry and returns | Real ODD placement tree. Exits, re-entries, recoil and nuclear requests are explicit. | 63109490 |
| Output | Matched 113,234,821 native contributions to the new event files. | 63112424 |
| Physics | Failed to qualify on 512 new pairs after the suspension repair. | 63112424 |
| Cost | One fresh pass series below target. Regional Celeritas led on the complete files. | 63122107, 63123874 |

The live speed reader produced [the same saved collections](#connecting-the-live-reader-to-the-decision)
as the rejected instrumented service on all 512 decision
events. An auxiliary midpoint discrepancy was traced to
the last photon pre-point and resolved in job 63122279.
The separate standalone delivery builds have only their internal
regression checks. Neither speed result has passed the gate.

The [discarded approaches](gpu_native_choices.md) include the checks
and clocks that ruled each one out. The [experiment log](gpu_native_experiments.md) contains predictions,
controls, and the complete [workload comparison](gpu_native_experiments.md#workload-after-restoring-annihilation).
The [step B requirements](gpu_step_ceiling.md#b-complete-showers)
also include the [physics gate](physics_gate.md).

## Full events from HepMC

![Loop and total time for the CPU and GPU launches, including four complete generator files. Job numbers identify each measurement.](img/gpu_native_whole.svg)

Use four simultaneous processes on each node and the first
128 generated events per source from job 63113690. This time
each worker reads the original HepMC, including the beam spot,
tracker and hadronic work. Every event goes through the
production readout and EDM4hep output. The event clock spans
the first start to the last event end on the node. The outer
clock includes launching the images, initialization, the
event loop and process shutdown. Both exclude pre-staging
the PGO stack, post-run verification and reconstruction.

| Job | Audit | Engine | Threads per process | Event loop, node ms/event | Launch through exit, node ms/event |
| :--- | :--- | :--- | ---: | ---: | ---: |
| 63117650 | 63117688 | Geant4 on CPU | 32 | 123.01 | 208.51 |
| 63117944 | 63117948 | Geant4 on CPU | 42 | 117.96 | 206.46 |
| 63117946 | 63117949 | Geant4 on CPU | 64 | 120.31 | 212.98 |
| 63117887 | 63117888 | Native | 32 | 106.90 | 221.78 |
| 63117887 | 63117888 | Celeritas | 32 | 109.00 | 219.60 |
| 63118063 | 63118067 | Celeritas first | 32 | 110.81 | 225.89 |
| 63118063 | 63118067 | Native second | 32 | 107.80 | 215.64 |

Job 63119977 limited Celeritas offload to the barrel
and endcap regions of both calorimeters and their two
absorber regions. The original region builder ran earlier
so Celeritas could find both absorbers. Job 63119906 checked
that change against the CPU control on 16 events. Job
63119510 had requested the regions too late and is excluded.

The [two regional runs](https://github.com/murnanedaniel/Geant5/blob/498dd3c72b88080fb05f0b06215d46e10060004b/results/gpu-native-2026-12-13/whole.csv)
preserved the same inputs. The output audits found that
native matched job 63117887 in all 37 collections and every
raw contribution file, in both launch orders.

| GPU job | Audit | Matched native contributions | Native loop | Regional loop | Native through exit | Regional through exit |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| 63119977 | 63119979 | 110,812,734 | 108.80 | 96.87 | 217.32 | 200.48 |
| 63120763 | 63120767 | 110,812,734 | 104.21 | 98.78 | 216.45 | 199.23 |

The [Celeritas
configuration](https://github.com/murnanedaniel/Geant5/blob/3caf92d9aab952e241c01ff8a5077cf6e499cb0b/results/gpu-native-2026-12-13/63119977/external/configuration.json)
still omits Coulomb scattering and warns about the field
action and imported particle counts. The two engines do
different work. The result compares throughput only.

Each CPU layout on the 128-core node matched the corresponding
512 events of job 63112873 in all 37 collections. Both GPU
runs used the same 64-core node with four A100s. Job 63117888
matched 110,812,734 native deposits in the files. The
[clocks and manifests](https://github.com/murnanedaniel/Geant5/blob/aa87c065d562f4c4f66b5b887bf4912a5cb21e84/results/gpu-native-2026-12-13/whole.csv)
give the original job and audit for each row.

| Stored records, 512 events | CPU job 63117944 | Native job 63117887 | Celeritas job 63117887 |
| :--- | ---: | ---: | ---: |
| Particles | 3,603,972 | 3,617,117 | 1,337,141 |
| Tracker and muon hits | 3,279,033 | 3,291,451 | 4,732,988 |
| Calorimeter cells | 18,949,039 | 19,007,358 | 18,393,598 |
| Calorimeter contributions | 122,523,035 | 122,479,509 | 121,626,253 |

Native offloads calorimeter EM transport. This Celeritas
configuration can also offload outside those regions. Its
field defaults, omitted processes and different treatment of
truth and tracker hits limit the interpretation. This table
measures the cost of the tested setups on identical inputs.
It cannot establish equivalent physics. Job 63117651 failed
the earlier run-key check and is excluded.

### Longer full-event comparison

A longer run reduced the cost of initialization per event.
Use the first 256 events in each of the same four HepMC files.
CPU job 63118166 verified every stock event. Audit 63118677
matched 224,939,602 native contributions. All saved
collections matched in the 512 events shared with job 63117887.
The [complete clocks and file digests](https://github.com/murnanedaniel/Geant5/blob/2be0f793a663cfbfdc4f3b8ced59d3eac6bab686/results/gpu-native-2026-12-13/whole.csv)
also record worker CPU time. The CPU node led on both clocks.

| Job | Engine | Events | Loop ms/event | Through exit ms/event |
| :--- | :--- | ---: | ---: | ---: |
| 63118164 | Geant4 on CPU | 1,024 | 103.86 | 147.78 |
| 63118673 | Native | 1,024 | 105.54 | 188.81 |
| 63118673 | Celeritas | 1,024 | 107.37 | 162.58 |

### Four complete generator files

In [job 63123874](https://github.com/murnanedaniel/Geant5/blob/b4d19cfdb2fb2a3ab904a235a6d2648dbc8a1ce0/results/gpu-native-2026-12-13/whole.csv)
both engines ran all 1,280 events per file. I used the even
input runs from 1032 through 1038. Each process used
one A100 and 32 Geant4 workers. The node ran the trained
native reader first, then Celeritas. Both used the same
[HepMC and CPU library digests](https://github.com/murnanedaniel/Geant5/blob/b4d19cfdb2fb2a3ab904a235a6d2648dbc8a1ce0/results/gpu-native-2026-12-13/63123874/common.sha256).
This was one launch order on development files. It
provides no independent gate events.

| Node ms per event in job 63123874 | Native | Regional Celeritas |
| :--- | ---: | ---: |
| Event loop | 92.53 | 84.21 |
| Rest of process lifetime | 11.65 | 12.76 |
| Launch through exit | **104.18** | **96.98** |

The [file audit](https://github.com/murnanedaniel/Geant5/tree/b4d19cfdb2fb2a3ab904a235a6d2648dbc8a1ce0/results/gpu-native-2026-12-13/63123876)
in job 63123876 checked all event keys, readout, truth
links and parent counts. It matched 1,115,920,111
native EM contributions by cell, time, energy and
multiplicity. Other tracks can add deposits. For the
previously measured prefixes, all 37 collections matched
the earlier run of each engine. Native matched 1,024
events from job 63118673. Celeritas matched 512 events
from job 63119977. These are checks within each engine.

| Stored records in job 63123874 | Native | Regional Celeritas |
| :--- | ---: | ---: |
| Particles | 36,595,724 | 15,508,840 |
| Tracker and muon hits | 33,130,659 | 38,594,510 |
| Calorimeter cells | 190,046,579 | 185,025,669 |
| Contributions | 1,232,398,597 | 1,224,214,466 |

The [regional configuration](https://github.com/murnanedaniel/Geant5/blob/b4d19cfdb2fb2a3ab904a235a6d2648dbc8a1ce0/results/gpu-native-2026-12-13/63123874/external/configuration.json)
used Celeritas 0.7.1 with the field map. It omitted Coulomb
scattering and warned about the field action and particle
import. Native also wrote auxiliary contribution files.
This measures two different implementations on the same
inputs. It does not establish common physics or truth output.

The files are in `Geant5_work/gpu/astra/p3-whole-63123874/`.
The SHA256 of the [file manifest](https://github.com/murnanedaniel/Geant5/blob/b4d19cfdb2fb2a3ab904a235a6d2648dbc8a1ce0/results/gpu-native-2026-12-13/63123876/large.sha256)
in `p3-wholecheck-63123876/large.sha256` is
`13e0a5e1eabead542c6a09b7b7bc1aa7f5dd35b7569ceaf456eea8c19ccca997`.

### Startup and local output controls

Job 63118150 started the GPU service during DD4hep setup.
Job 63118152 matched the native output of job 63117887,
including every contribution. The measured native loop was
slower and the outer clock was also slower than the original.
Celeritas was slower in the same allocation. We cannot assign
the change in loop time to startup scheduling alone.

| Job | Audit | Setup | Loop ms/event | Through exit ms/event |
| :--- | :--- | :--- | ---: | ---: |
| 63118150 | 63118152 | Concurrent native initialization | 136.52 | 247.02 |
| 63118150 | 63118152 | Celeritas in the same allocation | 122.96 | 293.51 |
| 63118750 | 63118752 | CPU with local staging | 116.80 | 218.36 |

The staged CPU run in job 63118750 includes copying the closed
event files and comparing the bytes in the outer clock. It took
more time overall than direct writing in job 63117944.

## Sustained delivery

![Five single-pass trials per schedule with the target and A100 capacity marked.](img/gpu_native_fresh.svg)

### How often did delivery reach 9.3 ms?

The [matched timing panel](https://github.com/murnanedaniel/Geant5/blob/061748fadcf9e45f4e25a36e52495fc1d4bf197a/results/gpu-native-2026-12-13/target-panel.csv)
covers the original refill binary and the compact photon
binary on the same 1,024 events. There were six runs on
five allocations. Job 63121287 tested both. Count an
allocation once when either binary met the target, using
the median of five trials after warmup.

| Delivery clock | Allocations meeting cost | Job IDs |
| :--- | ---: | :--- |
| One pass over 1,024 distinct events | 1 of 5 | 63122107 |
| Four passes over the same events | 3 of 5 | 63121287, 63122107, 63124729 |
| With physics and workload qualification | 0 of 5 | None |

The four-pass clock repeats grouping, upload and hand-back
but avoids draining the device pipeline between passes.
It uses the same physics inputs and random streams again.
These repeated measurements cover only five allocations.
They cannot predict the success rate on future hardware.

### One pass over four complete files

Job 63124925 used the same four generator files as the
full DD4hep comparison in job 63123874. It started from
the [recorded calorimeter inputs](gpu_native_experiments.md#input-and-grouping-checks-for-the-long-delivery-pass).
It processed all 5,120 distinct events once per trial
with one final drain. This separate build and allocation
are outside the repeated 1,024-event panel.

| Job 63124925, four 80 GB A100s | Value |
| :--- | ---: |
| Fresh node ms/event, median | **9.497** |
| Minimum to maximum over five trials | 9.4943 to 9.4998 |
| Longest group latency, ms | 1,253.25 |
| Pinned host GB | 126.11 |
| Untimed preparation and preflight, seconds | 3,062.69 |
| Input roots | 214,806,711 |
| Returned records | 90,993,373 |
| Hit contributions | 1,074,123,561 |
| Cells | 123,048,628 |

All [five measured passes](https://github.com/murnanedaniel/Geant5/blob/b1712b9a12216aaa98e2a175f4ef3745d321c07b/results/gpu-native-2026-12-13/63124925/rates.csv)
missed the cost target. Each pass recomputed the grouping
from the raw inputs. All [200 groups](https://github.com/murnanedaniel/Geant5/blob/b1712b9a12216aaa98e2a175f4ef3745d321c07b/results/gpu-native-2026-12-13/63124925/log)
passed the input, photon flight, ancestry and column checks.
Per-group counts and hit digests stayed constant across
the warmup and five trials.

The [common prefix](https://github.com/murnanedaniel/Geant5/blob/b1712b9a12216aaa98e2a175f4ef3745d321c07b/results/gpu-native-2026-12-13/63124925/common-prefix.json)
had the same event inputs, incident energies and aggregate
counts of track ends, returns, births, hits and cells as
job 63120471. All 40 group memberships changed because
the smaller final groups now occur only at the end of
the complete pass. The order-dependent digests cannot
be compared across those groupings. A standalone return
ends the timed work for that track. The live reader can
continue tracks and admit them again, so its output
counts have a different scope.

### The same refill binary on four allocations

[The control in job 63122107](https://github.com/murnanedaniel/Geant5/blob/88999889f2b4cd1e852478927d6f37d92ce60248/results/gpu-native-2026-12-13/63122107-base/against-63120471.json)
repeated the executable of job 63120471 as the baseline
for a separate layout experiment. It reached the line
without a further code change. All [five single passes](https://github.com/murnanedaniel/Geant5/blob/88999889f2b4cd1e852478927d6f37d92ce60248/results/gpu-native-2026-12-13/63122107-base/rates.csv)
took between 9.284 and 9.288 ms per event. The median
was 0.15% below the target. All other single-pass medians
of this binary were above target.

| Job and arm | GB per A100 | One fresh pass, ms/event | Four continuous passes, ms/event |
| :--- | ---: | ---: | ---: |
| 63120471 | 40 | 9.482 | 9.382 |
| [63121287 control](https://github.com/murnanedaniel/Geant5/blob/1a4c48eb141bb5311938bcb02ab5501af91f1679/results/gpu-native-2026-12-13/63121287-base/against-63120471.json) | 40 | 9.503 | 9.367 |
| [63122970](https://github.com/murnanedaniel/Geant5/blob/1a4c48eb141bb5311938bcb02ab5501af91f1679/results/gpu-native-2026-12-13/63122970/against-63120471.json) | 80 | 9.459 | 9.321 |
| 63122107 control | 80 | **9.286** | **9.174** |

All four clocks used the same 1,024 events. The executable
SHA256 was `45405ffeb71d241c0a64451cdb30ef8e8b2aa47b2cd35ef02684ad14efaa149a`.
Every group matched the original assignment, counts and
digest. The longest [group latency](https://github.com/murnanedaniel/Geant5/blob/88999889f2b4cd1e852478927d6f37d92ce60248/results/gpu-native-2026-12-13/63122107-base/stream.csv)
in the measured trials of job 63122107's control was
1.300 seconds. Its [preflight](https://github.com/murnanedaniel/Geant5/blob/88999889f2b4cd1e852478927d6f37d92ce60248/results/gpu-native-2026-12-13/63122107-base/log)
included independent root expansion, navigation, photon
flights and keyed output comparisons. This control has
its own successful exit and receipts. It cannot validate
other arms in the allocation or establish statistical
equivalence to the CPU.

### Replicating the compact photon queue

Job 63124729 repeated the photon layout from job 63121287
on 80 GB cards. The [executable, input and receipts](https://github.com/murnanedaniel/Geant5/blob/486d787b6ad73c892179cd4567de147a39fbbe29/results/gpu-native-2026-12-13/63124729/against-63121287-photonqueue.json)
matched across allocations. This also matched the original
[uncompressed control](https://github.com/murnanedaniel/Geant5/blob/486d787b6ad73c892179cd4567de147a39fbbe29/results/gpu-native-2026-12-13/63124729/against-63120471.json)
on all 40 group receipts. Both allocations reached the
target with four passes through the same events. Neither
did so on one pass.

| Job, 1,024 events | GB/card | One fresh pass, ms/event | Four passes, ms/event |
| :--- | ---: | ---: | ---: |
| 63121287 photon queue | 40 | 9.392 | 9.270 |
| 63124729 | 80 | 9.328 | 9.207 |

### Earlier replications and changes

Job 63122970 repeated the fresh clock on four 80 GB A100s
with the same executable and input as job 63120471.
All 40 groups had identical assignments, counts and
[receipt digests](https://github.com/murnanedaniel/Geant5/blob/6e0d7d8a09d261b9487f7c126caf8d766a2d0750/results/gpu-native-2026-12-13/63122970/stream.csv).
Both [five-trial medians](https://github.com/murnanedaniel/Geant5/blob/6e0d7d8a09d261b9487f7c126caf8d766a2d0750/results/gpu-native-2026-12-13/63122970/rates.csv)
were above the 9.3 ms target. Continuous timing uses the
same events four times and drains only at the end.

| Job 63122970, four A100s, ms/event | Minimum | Median | Maximum |
| :--- | ---: | ---: | ---: |
| One fresh pass | 9.455 | 9.459 | 9.461 |
| Four continuous passes | 9.309 | 9.321 | 9.347 |

Job 63120471 staged one group ahead on each card. The
[fresh trials](https://github.com/murnanedaniel/Geant5/blob/c3f86e03deef73aa00150c20b569f3d0ca157b25/results/gpu-native-2026-12-13/63120471/rates.csv)
used the same 1,024 distinct events as job 63120186.
Every pass recomputed the assignment and copied all the
input records from host memory. The continuous clock reused
the same events and random streams. It kept the cards busy
between passes and paid for one last drain.

| Job 63120471, four A100s, ms/event | Minimum | Median | Maximum |
| :--- | ---: | ---: | ---: |
| One fresh pass | 9.480 | 9.482 | 9.488 |
| Four continuous passes | 9.380 | 9.382 | 9.384 |

The clock ends at host receipt and excludes decoding and
Geant4 continuation. All [group receipts](https://github.com/murnanedaniel/Geant5/blob/c3f86e03deef73aa00150c20b569f3d0ca157b25/results/gpu-native-2026-12-13/63120471/stream.csv)
matched in work counts and hit digest. The [preflight](https://github.com/murnanedaniel/Geant5/blob/c3f86e03deef73aa00150c20b569f3d0ca157b25/results/gpu-native-2026-12-13/63120471/log)
checked all inputs and the returned states in each group.
Neither clock reached the target.

Job 63120186 combined a smaller last group with the collision
grid selected by the launch search in job 63119371. Both schedules
completed the full [preflight](https://github.com/murnanedaniel/Geant5/blob/a56000779a3c394c392bea9572ac07284116ba41/results/gpu-native-2026-12-13/63120186/log).
The [five trials per schedule](https://github.com/murnanedaniel/Geant5/blob/a56000779a3c394c392bea9572ac07284116ba41/results/gpu-native-2026-12-13/63120186/rates.csv)
do not isolate the effects of the new grouping and grid.

| Job 63120186, node ms/event | Minimum | Median | Maximum |
| :--- | ---: | ---: | ---: |
| Ordinary staging | 9.608 | 9.609 | 9.613 |
| Overlap | 9.557 | 9.605 | 9.618 |

Job 63119829 used the 1,024 distinct events recorded by
job 63119700. Its [five fresh trials per schedule](https://github.com/murnanedaniel/Geant5/blob/3caf92d9aab952e241c01ff8a5077cf6e499cb0b/results/gpu-native-2026-12-13/63119829/rates.csv)
gave a median of 9.693 ms with ordinary staging and 9.682 ms
with overlap. The latter ranged from 9.677 to 9.687 ms.
The clock starts with host records and includes grouping,
upload and final receipt. It excludes decoding the returned
records and continuing the event in Geant4. The [group
counts](https://github.com/murnanedaniel/Geant5/blob/3caf92d9aab952e241c01ff8a5077cf6e499cb0b/results/gpu-native-2026-12-13/63119829/stream.csv)
give 216,110,039 contributions and 18,379,570 returns per pass.
The 43,517,772 input records are in
`Geant5_work/gpu/astra/p3-golden-63119700/extended.bin`,
SHA256 `4f419bd9eda0ee3746843832b5107a500890cd09ee09b4f959a006ba94f522dd`.

On the smaller sample, the [80 GB run](https://github.com/murnanedaniel/Geant5/blob/59c739bba3337750ee9b0bd42c81909fcf6a7df6/results/gpu-native-2026-12-13/63119872/rates.csv)
in job 63119872 took 9.696 ms per event for one pass.
The two separate allocations cannot isolate a hardware effect.

Job 63119219 used compact geometry and refilled photon warps.
The [flight checks](https://github.com/murnanedaniel/Geant5/blob/40de26218fff1eb32776ae5ebf38cc6e7f6fdf2b/results/gpu-native-2026-12-13/63119219/log)
verified all 423,196,352 direct photon flights in preflight.
The lookup shared 32 bit-identical rotation frames across the
indexed geometry. Each group matched the full reference and
the work counts and hit digest of job 63117850.

| Job 63119219 on four 40 GB A100s | Minimum | Median | Maximum |
| :--- | ---: | ---: | ---: |
| Single fresh pass, ms/event | 9.730 | 9.735 | 9.747 |
| Four complete passes, ms/event | 9.736 | 9.740 | 9.745 |

The [fresh trials](https://github.com/murnanedaniel/Geant5/blob/40de26218fff1eb32776ae5ebf38cc6e7f6fdf2b/results/gpu-native-2026-12-13/63119219/rates.csv)
include preparation and the last download. The five one-pass
trials each use all 512 distinct events once. The four-pass
case pays for preparation again each time.

Job 63117850 wrote contribution and cell columns directly on
the GPU. The [transfer preflight](https://github.com/murnanedaniel/Geant5/blob/c44afdae9a95acc077e69da1657b3af6cb8e7184/results/gpu-native-2026-12-13/63117850/log)
checked all twenty groups against full records, including
the owner, time and energy of every contribution. Hit and
cell data fell from 11,656,779,656 to 7,301,588,640 bytes,
a saving of 37.36%. The [one-pass trials](https://github.com/murnanedaniel/Geant5/blob/c44afdae9a95acc077e69da1657b3af6cb8e7184/results/gpu-native-2026-12-13/63117850/rates.csv)
ranged from 10.108 to 10.120 ms per event. The median over
four complete passes was 10.121 ms. The implementation sends
the columns first and checks them while copying ancestry.
Final Geant4 truth remapping and file writing are outside
this clock.

Job 63115107 began with the 512 different events from job
63113690 in host memory. It paid for grouping, packing,
upload, sorting, transferring the output and checking receipt.
Each trial included the last transfer. The five one-pass trials
ranged from 10.356 to 10.366 ms per event. Repeating the entire
pass four times gave a median of 10.353 ms per event.
[Group records](https://github.com/murnanedaniel/Geant5/blob/ff569297bb9932afea6fb2d7d886fcf43c195a6f/results/gpu-native-2026-12-13/63115107/stream.csv)
and [clocks](https://github.com/murnanedaniel/Geant5/blob/ff569297bb9932afea6fb2d7d886fcf43c195a6f/results/gpu-native-2026-12-13/63115107/rates.csv)
give the record counts and timings. The stream file labels each
inner pass as one. The clock file counts complete repetitions.
The preflight decoded both output slots and checked the particle
and hit records. The timed path ends before host decoding and
Geant4 continuation. These input records and event keys differ
from the live Geant4 tracking manager's internal ordering.

| Job 63115107, per complete pass | Records |
| :--- | ---: |
| Terminal tracks | 380,877,123 |
| Returns | 8,969,592 |
| Births | 368,355,850 |
| Deposits | 106,429,165 |
| Cells | 12,253,052 |

Job 63111467 reached **9.231 ms per event through delivery** on
four A100s over twenty passes. That is below the 9.3 ms line for
the sustained clock alone. One pass took 11.415 ms per event.
The five-pass median was 9.538 ms. None of these clocks includes
host decoding or Geant4 continuation.

Job 63112440 repeated the faster configuration on another
allocation. The twenty-pass median was **9.110 ms per event**.
The five-pass median was 9.446 ms. Every partition digest and
record count matched job 63111467.

The long trial repeats 128 distinct events with the same random
streams. Preparing those inputs once took 44.051 ms outside
the clock in job 63111467. Serial preparation of a new bank
would add 0.344 ms per event, enough to exceed the target again.
The [record comparison](gpu_native_experiments.md#combined-concurrent-delivery-result)
also found differences between separately compiled binaries.

![Delivery times for 128 distinct events on four A100s over one, five and twenty passes, including the range of five long trials.](img/gpu_native_resident.svg)

The large-bank tests kept 32 events resident per GPU. Each pass
reused the same inputs and streams. The CPU supplied bank records.
The GPU unpacked them and used interleaved storage to write the
charged queue. During preflight the reader reconstructed every
encoded birth and end and checked against full records. Only the
encoded arrays had to be written during the fastest trial in job
63111275. See the [limits of these measurements](gpu_native_experiments.md#combined-delivery-result).

## Fixed work across one, two and four cards

![Full and particle-only delivery times for one, two and four active A100s in job 63124219](img/gpu_native_refill_widths.svg)

[Job 63124219](https://github.com/murnanedaniel/Geant5/blob/e1bac0b1fcb184dad87836e4b92809fd38751a99/results/gpu-native-2026-12-13/63124219/verified.json)
reassigned the same 40 groups across the active devices.
The full path matched every group receipt from job 63122970.
Throughput grew by **3.97 times** from one to four cards.
The four-card cost was 9.640 ms per event. Even removing
all hit scoring and delivery left 9.510 ms. The measured
difference includes both scoring and changes to the copy
schedule.

This is a different executable and allocation from the
9.286 ms control in job 63122107. It includes the drain
after each set of ten groups per active device. See the
[latency and resource checks](gpu_native_experiments.md#fixed-work-scaling-with-fresh-inputs).

## Scaling with both corrections

Job 63109545 took **10.41 ms per event on four A100s** through
delivery to host memory. The same work took 40.71 ms per event on
one card. That gives 3.91 times the throughput. Turning off hits
still left 10.15 ms per event on four cards. Birth, end and
hand-back records were transferred in both cases.

![Fixed-work scaling with hit output enabled and disabled. The four-card medians both exceed the target.](img/gpu_native_scaling.svg)

Each pass used the same eight groups of 16 distinct events from
job 63107126. One card processed every group. At full width the
groups were split evenly among cards. The warm-up and five
measured trials each ran five passes. The [record tests](gpu_native_experiments.md#fixed-work-scaling-result)
checked decoded values before timing. Neither host decoding nor
further Geant4 work is in this clock.

A separate [paired-request test](gpu_native_experiments.md#joint-submission-result)
in job 63109734 shared GPU launches across live Geant4 workers.
It took 146.54 ms per event versus 151.29 ms with single requests
on the same node. Job 63109754 checked every saved collection.
This is a single pair of timings.

## Delivery after the range fix and before the positron fix

Job 63109131 repeated each measurement five times after warm-up.
The rows show medians. Both layouts include birth, ancestry, end
and return records. The last column omits hit scoring and delivery.

| Four A100s, job 63109131 | One pass (ms/event) | Five passes (ms/event) | Five passes without hits (ms/event) |
| :--- | ---: | ---: | ---: |
| Full records | 13.49 | 11.15 | 10.28 |
| Inherited fields encoded | 12.24 | 10.94 | 10.19 |

The compact format sends a parent index in place of inherited
fields. Job 63109131 reduced birth and end traffic by 37.22%.
The five-pass time fell only 1.89%. The graph already overlaps
the preceding download. The busiest card spent 9.92 ms per event
in transport in the compact run, scaled by the full event count.
[Detailed checks](gpu_native_experiments.md#range-corrected-delivery-and-engine-comparison)
include the reconstruction of all fields before timing. The clock
excludes input grouping, host decoding and Geant4 continuation.

## Bank costs before the range correction

| Work included, four A100s | Job | ms/event |
| :--- | ---: | ---: |
| Repeated bank, hits, track ends and returns | 63107919 | 8.83 |
| Repeated bank, also births and final directions | 63107919 | 9.06 |
| Distinct events, all records, four groups per GPU | 63107919 | 15.13 |
| Distinct events with scoring off | 63107919 | 14.81 |
| Distinct events, two groups per GPU | 63108094 | 14.12 |
| Same events, balanced by incident energy | 63108094 | 12.80 |
| Balanced groups without hits | 63108094 | 12.47 |

The clock starts before uploading the first packet and ends when
the last record reaches the host. Each GPU computed a new bank while
copying out the preceding bank. Delaying the download until after
the new upload prevented contention between the transfers.

The first two measurements use separate random streams for replicas
of 16 generator events. The other rows use 128 different events. Job 63107919
uses eight per GPU at a time. Job 63108094 uses sixteen.
[Balancing the groups](gpu_native_experiments.md#grouping-results)
preserved all 25,163,807 contributions byte for byte. See [transfer scheduling](gpu_native_experiments.md#results-with-opposite-copy-directions-separated).
In job 63107919 the graph produced 2,223,547 returns on the larger
sample. Track continuation beyond the calorimeters requires host
work after the end of the measured interval.

![For the same 128 events, balancing groups and overlapping copies reduced delivery time to 12.80 ms per event.](img/gpu_native_delivery.svg)

## Which work is on the GPU

The first [shower implementation](gpu_showers.md) returned to the
CPU between steps. In the new implementation a CUDA graph repeats
while either species has work left. Each A100 can advance many
events together. The event, track ancestry and step select the
random stream. Thread order and the position in the queue do not
select physics outcomes.

Electrons and positrons carry the scattering history and the
interaction depths left over from the last step. They keep the
Geant4 ionisation and bremsstrahlung rate bounds across steps in
the same material. This is the [rate reuse](gpu_showers.md#charged-step-corrections)
that explained the earlier tungsten shift. The charged update calls
G4HepEm and uses placement-specific limits. It includes single
scattering above the configured transition. A separate navigation
kernel finds the next boundary and the distance available for
a scattering displacement.

A photon carries a sampled optical depth across material boundaries.
Its energy does not change between collisions. The graph can reuse
a bracketing interval from the Geant4 tables, then apply the specific
opacity of each material. At a collision it selects the process and
sends the particle to the appropriate final-state kernel. Nuclear
interactions go to Geant4. No fitted shower or stopping model is used.

The navigator uses the ODD placement tree exported by job 63090933.
A crossing well inside a shared face can go directly to its neighbor.
The other rays use the actual solid boundaries, including inclined
faces, staves and gaps. The optimized search rejects distant layers
using their local coordinates. It retains both neighbors of a point
near a boundary. The tests compare the selected face and distance
with the general navigator on the same export. That comparison
alone cannot establish agreement with the CPU physics.

## Workload against the CPU profile

The stack in job 63109490 is the urgent Geant4 stack, sampled
at ten checkpoints during each event. It grows when Geant4
releases a batch of returned particles and daughters. This
differs from the population waiting inside the GPU graph.
The observer also counts fewer photon callbacks because one
flight can cross several layers. A dropped electron leaves
the GPU before the host would count its birth. These differences
remain in the [workload verdict](gpu_native_experiments.md#workload-after-restoring-annihilation).

![Workload ratios in job 63109490. Four callback and process measurements and all ten live stack checkpoints failed.](img/gpu_native_workload.svg)

## Earlier timing controls

These tests used the earlier, rejected photoelectron angular
sampler. They show which scheduling changes reduced cost. The
corrected measurements above supersede them.

| Experiment | Job | One A100, ms/event | Four A100s, ideal ms/event |
| :--- | ---: | ---: | ---: |
| Earlier packed control, charged and photon | 63094594 | 148.4 | 37.1 |
| Packed photon flights and final states | 63102194 | 10.79 | 2.70 |
| Packed charged steps including grouping | 63102402 | 21.13 | 5.28 |
| Graph, one charged step per thread | 63104020 | 404.12 | 101.03 |
| Graph, separate navigation and buffered photons | 63104718 | 36.09 | 9.02 |
| Graph, append to the deferred photon array | 63104775 | 32.91 | 8.23 |

The first three rows replay recorded inputs on different samples.
They do not have to generate and drain the next generation. The last
three transport all descendants until termination or return and sort
the hit contributions. Those rows use the corrected bank from job
63103922. They differ in the number of events per device and the
schedule. The times are medians of warm passes per GPU, combined
before rounding. No processing of a returned state is included.

Job 63104080 found that retries at irregular boundaries dominated
the early graph. Separating those rays, reducing the layer search
and accumulating enough work before launching the photon kernels
reduced that cost. After those changes, batching too many charged
steps per thread became expensive. Stopped particles left lanes
idle and surviving particles entered different materials. Regrouping
the charged tracks after each step worked well at high occupancy.
[The scheduling tests](gpu_native_experiments.md#irregular-flight-controls)
include the variants that were slower.

### What remains at hand-back

Job 63104775 began with 576,530 roots in 16 bank events. It produced
2,587,083 contributions. The output has a cell ID, energy, time,
location, particle, parent and step. Contributions are sorted within
each event and cell before summation. The graph checks track closure,
rest masses, deposits, energy removed by the approved electron drop,
late tracks and the energy of every returned state.

| Job 63104775, dispositions in one copy of the bank | Count |
| :--- | ---: |
| Track ends | 9,056,993 |
| Exit to another detector region | 140,118 |
| Ambiguous navigation or other fallback | 72,415 |
| Nuclear interaction | 2,042 |
| Recoil ion | 14 |
| All returns | 214,589 |

For example, the transfer of a nuclear interaction is complete when
the host has the particle state and the request. Geant4 must still
generate the final state. An escaping track can return to the
calorimeter later. The standalone clock stops before this occurs.
It also does not run the full DD4hep particle handler.

## Event output and Celeritas

The [asynchronous service](gpu_native_experiments.md#asynchronous-response-result)
lets another event use a GPU workspace as soon as its predecessor
publishes the output counts. A separate bank retains the response
until the copy finishes. The Geant4 worker still waits for its own
records. In job 63112725 this reduced the native clock from 140.85
to 122.91 ms per event. Job 63112731 verified the saved output
and contributions against that control.

The [matched concurrency sweep](gpu_native_experiments.md#host-concurrency-result)
with the repaired reader still favored Celeritas in job 63112483.
The 32-thread case failed the concurrency check and is excluded.

The live path returns step and birth records to the Geant4 tracking
manager. Geant4 assigns track numbers, provides its sensitive
detectors and handles re-entry. DD4hep establishes the truth links.
The compact route omits only playback of subthreshold daughters
that finished on the GPU with no sensitive response, daughter,
late step or return request. They still go through stacking.

### Longer matched run

Job 63113690 recorded 21,490,865 incident tracks in the first
128 events of each of the four development files used by job
63109497. The separate calibration reproduced the first 16 events
of the earlier bank byte for byte. The
[input and library digests](https://github.com/murnanedaniel/Geant5/blob/0fe0b790851b53a466a543537dbf1942f6e7e130/results/gpu-native-2026-12-13/63113872/inputs)
include the common input at
`Geant5_work/gpu/astra/p3-golden-63113690/roots.bin` with SHA256
`7b09c2674f1f7d9ee9c99a64fb1727debb2579dea027a68925b998cac3471ae2`.

Job 63113872 used the asynchronous native reader and the
[recorded Celeritas configuration](https://github.com/murnanedaniel/Geant5/blob/0fe0b790851b53a466a543537dbf1942f6e7e130/results/gpu-native-2026-12-13/63113872/configuration.json).
It measured the elapsed time from the first event start until
the last event ended across all workers. This includes Geant4
continuation. It excludes library startup and making the bank.
Job 63113879 checked both sets of event headers and file counts
and matched 111,028,470 native deposits. The
[output manifest](https://github.com/murnanedaniel/Geant5/blob/0fe0b790851b53a466a543537dbf1942f6e7e130/results/gpu-native-2026-12-13/63113879/large.sha256)
is relative to `Geant5_work/gpu/astra/`.

| Job 63113872 | ms/event | Stored particles | Calorimeter cells | Contributions |
| :--- | ---: | ---: | ---: | ---: |
| Native | 92.29 | 2,082,819 | 13,191,324 | 114,261,861 |
| Celeritas | 81.85 | 405,408 | 12,702,388 | 113,416,508 |

The Celeritas run omitted Coulomb scattering and the optional
photonuclear extension. The field and particle import warnings
persisted. The native run wrote an extra audit file per event.
This comparison measures throughput in those configurations.
Neither output is a physics reference for the other.

### Effect of the host reader and launch order

The direct reader uses the physical path and the interior birth
checks in the [host controls](gpu_native_experiments.md#host-control-results).
Job 63117466 checked the native files of job 63117460 and
job 63117478 checked the reverse-order trial. Each matched
the original native run of job 63113872 in all 37 collections
and all raw contribution files. Each matched 111,028,470
native deposits to DD4hep. These checks establish regression agreement.
The physics gate remains open. The Celeritas limitations above still apply.

| GPU job | CPU audit | Reader | Workers per GPU | Native ms/event | Celeritas ms/event |
| :--- | :--- | :--- | ---: | ---: | ---: |
| 63113872 | 63113879 | Original asynchronous | 16 | 92.29 | 81.85 |
| 63114383 | 63114396 | Original asynchronous | 24 | 86.49 | 80.60 |
| 63114603 | 63114607 | Original asynchronous | 32 | 81.69 | 79.44 |
| 63115260 | 63115267 | Direct | 24 | 80.39 | 78.64 |
| 63117561 | 63117562 | Direct, native first | 24 | 77.21 | 76.93 |
| 63117460 | 63117466 | Direct | 32 | 76.15 | 78.08 |
| 63117477 | 63117478 | Direct, native first | 32 | 77.78 | 81.22 |

The [matched clocks and output manifests](https://github.com/murnanedaniel/Geant5/blob/797510a7b059bc1e8d070e2b004311f47906f8df/results/gpu-native-2026-12-13/long.csv)
include process start and finish spreads. The native lead in
job 63117460 is sensitive to those spreads. Using the longest
individual process interval instead gives 76.11 ms native and
77.25 ms for Celeritas. In job 63117477 the corresponding
figures are 77.76 ms and 81.22 ms. Two allocations cannot
establish a general performance advantage.

### After both physics corrections

Job 63109514 used 16 host threads per A100. The two engines used
the same seeds and production libraries. Job 63109522 checked the
stored counts and truth links. It matched native deposits by cell,
time, energy and multiplicity. The file totals also include other
deposits from Geant4. The native audit writes contribution files
in addition to the event data.

All four workers in job 63109514 activated Celeritas 0.7.1 on
the GPU. They used the RZ field map but reported a missing
field configuration action and selected default field parameters.
The import warned of four particle definitions for three offloaded
species. The offload omits Coulomb scattering and did not enable
the optional photonuclear extension. This limits the comparison
to the measured setups. CPU Geant4 remains the physics reference.

| Job 63109514 | ms/event | Stored particles | Calorimeter cells | Contributions |
| :--- | ---: | ---: | ---: | ---: |
| Native | 151.04 | 503,401 | 3,203,839 | 26,952,362 |
| Celeritas | 106.83 | 98,865 | 3,079,661 | 26,704,204 |

The [service timing](gpu_native_experiments.md#celeritas-after-both-physics-corrections)
includes waiting for the two GPU workspaces on each card. Only
the event-loop wall time is used in the table.

Job 63109514 consumed 4.588 CPU seconds per native event.
The Slurm allocation had 128 logical CPUs. Even fully occupied
they supply only 1.1904 CPU seconds in the target interval.
The [CPU accounting](gpu_native_experiments.md#measured-cpu-work)
includes the runtime and possible active waiting. Reaching the
target in the live loop requires cutting CPU time as well as
accelerating the graph.

### After the range fix only

Job 63109128 measured 183.45 ms per event native and 91.58 ms
with Celeritas. Its output check in job 63109231 gave the same
particle and cell totals as job 63109522. These were different
allocations. The difference in clocks cannot be attributed to
the positron fix.

### Distinct event set before the range correction

Job 63107968 ran both engines on the 128-event bank of job 63107126,
with four CPU threads per card. Job 63108188 checked the files.

| Job 63107968 | ms/event | Stored particles | Calorimeter cells |
| :--- | ---: | ---: | ---: |
| Native | 314.78 | 503,386 | 3,203,878 |
| Celeritas | 147.47 | 98,865 | 3,079,661 |

The input particles were the same. The different saved output
shows why this is a comparison of throughput only. The
[larger bank test](gpu_native_experiments.md#result-of-the-surface-correction)
also exposed an outward photon born at the inner calorimeter
surface. The updated reader checks its zero-length exit and
continues the Geant4 track from the world volume.

Job 63108548 increased the worker count on those inputs.

| Job 63108548, 16 threads per card | ms/event |
| :--- | ---: |
| Native | 180.21 |
| Native with faster reader | 154.46 |
| Celeritas | 88.62 |

Job 63108557
verified all 37 native collections across reader and thread
changes, along with the individual contribution files.

### Repeated event set

| Job 63107414, full bank loop on four A100s | Native, shared workspaces (ms/event) | Celeritas (ms/event) |
| :--- | ---: | ---: |
| Four CPU workers per GPU | 260.24 | 98.52 |
| Sixteen CPU workers per GPU | 126.36 | 84.55 |

Both engines used the same four cards, event assignments, Geant4
seeds and patched DD4hep installation. Job 63107416 verified the
native output bit for bit across worker counts and workspace
layouts. The bank from job 63103922 had 16 events, repeated six
times. The short event loop includes fill and drain. The native
path also writes contribution files for verification. Celeritas
uses its field map, omits Coulomb scattering and does not enable
the optional photonuclear extension. This is a throughput test.
The physics reference is Geant4.

## Checks against Geant4 steps

Job 63107032 found a +9.094% shift in a photoelectron angular
observable. The configured Geant4 angular distribution uses the
incident photon energy. I had supplied the electron energy
after binding loss. The corrected CPU sampler and installed
Geant4 agreed for 1,467,862 emitted electrons with identical
uniform draws in job 63107284. The largest difference in a
direction component was 2.232e-14. See the
[conditional test](gpu_native_experiments.md#measuring-the-angular-correction).

Job 63106912 replayed the original charged boundary sample using
prior states only. The bremsstrahlung bound correction reduced
the path shift from +0.171% to within 0.000001% of zero. The
two-standard-error half-width was 0.0234%. All 987,090 moving
zero steps were accounted for. I report [committed steps and host requests](gpu_native_experiments.md#near-boundary-result-with-no-future-information) separately.

Job 63102402 included tungsten electrons from 1 to 10 MeV. The first
draw gave a +0.0938% change in the mean true path.
Job 63106267 reproduced that path on the CPU, then repeated the
same conditional calculation with 64 fresh random streams. The
[ensemble shift](gpu_native_experiments.md#testing-the-residual-tungsten-shift)
was +0.0293% with a two-standard-error half-width of 0.0473%
across events. This does not exclude a larger effect for the
subset of first steps in the interior.

For photons, job 63103922 restored the walks between calorimeter
entry and the first recorded step. The integrated exposure differed
from the count of interactions by −0.009% with a two-standard-error
half-width of 0.058%. Job 63106469 evaluated the conditional
[process probabilities](gpu_native_experiments.md#conditional-photon-process-check)
at the interaction points. The photoelectric count differed by
−0.026% and the Compton count by +0.021%. The photonuclear count
is too small for that precision. These tests constrain the step
proposal and process selection. They do not establish equivalence
of complete showers.

## Physics decision

### Connecting the live reader to the decision

Job 63118745 ran the asynchronous direct reader on the input
and event keys of job 63112417. In the [output check](https://github.com/murnanedaniel/Geant5/tree/8b780c74dc50ebe0edaefd01e0469557f5077de7/results/gpu-native-2026-12-13/63118749)
job 63118749 found the same 37 collections in every event,
including particle links. This ties the live reader to the
earlier failed decision on those inputs. The sample remains
the original independent test, with no extra statistical power.

The auxiliary files differed in 143 events. The [field audit](https://github.com/murnanedaniel/Geant5/tree/8b780c74dc50ebe0edaefd01e0469557f5077de7/results/gpu-native-2026-12-13/63119370)
in job 63119370 found 181 differing rows out of 113,234,821.
Only the unrounded midpoint coordinates differed, by at most
2.274 × 10⁻¹³ mm. There was no change to the recorded energy,
time, cell or owner. This rules out complete raw identity
between these builds. The differences do not enter the
reconstruction input.

### Recovering the auxiliary positions

The worker can retain the original start of a single-step
photon flight. The device reconstructs the final pre-point
from the end position, direction and distance. The two
computations can round differently. Job 63122279 used
the packet's pre-point only for the auxiliary record, after
requiring the same energy, owner, time and cell. The
[reader counts](https://github.com/murnanedaniel/Geant5/tree/9483506e304998edfeccd8b95a326bc3ac196061/results/gpu-native-2026-12-13/63122279)
identified 181 affected photon records and no other species.

[Job 63122291](https://github.com/murnanedaniel/Geant5/tree/9483506e304998edfeccd8b95a326bc3ac196061/results/gpu-native-2026-12-13/63122291)
verified every raw contribution file against the instrumented
service, covering all 113,234,821 contributions. It also
verified all 37 saved collections on all 512 events.
This replay of the original sample does not change the
physics decision.

### Preserving particle eligibility across suspension

Geant4 may suspend a particle before its first calorimeter hit.
The earlier reader could clear its energy flag while deciding
whether to keep the unfinished track. Job 63112053 preserved
those flags through the final full-truth decision. It recovered
8,857 records on development data. [The deposits stayed
byte-identical](gpu_native_experiments.md#restoring-flags-at-suspension).

Job 63112417 then ran 512 disjoint events with this bookkeeping.
It took 481.81 ms per complete detector event. Job 63112424
verified all deposits, windows and truth links and repeated
the official paired test. The shift in truth count was −0.736%
with a two-standard-error half-width of 1.251%. This different
sample cannot isolate the effect of the repair.

![All 66 quantities were too imprecise to pass. The two nominal failures were tracker hit counts in detector 4.](img/gpu_native_resume.svg)

Job 63112424 found two individual failures in detector 4.
The shift was +2.000% for simulated hits and +2.111% for
digitized hits. Neither remained a failure at the family-wise level.
The [precision proposal](gpu_gate_precision.md) discusses how to
study the problem while retaining the [unchanged gate](physics_gate.md).

### Before the suspension repair

Job 63109500 matched all 1,024 events in job 63109497 against the
official CPU reference with the approved electron drop. Every
event passed the file, window and truth-link checks. The full
simulation in job 63109497 took **477.76 ms per event** on four
cards, including the rest of the detector and audit work.
This is a separate clock from the input-bank comparisons.

![Paired intervals for selected totals and all four nominal failures. No interval lies inside the equivalence band.](img/gpu_native_gate.svg)

The mean total calorimeter energy differed by +0.030% in job
63109500. The interval of two standard errors extended from
−0.345% to +0.405%. The point estimate lies inside the tolerance.
The data are also compatible with shifts outside it.

| Job 63109500, individual failures | Shift (%) | Two standard errors (%) |
| :--- | ---: | ---: |
| Tracker simulation hits, detector 2 | +2.194 | 1.619 |
| Digitized tracker hits, detector 2 | +2.135 | 1.600 |
| Truth particles | −1.115 | 0.833 |
| Photon particle-flow energy | −1.501 | 1.357 |

At the family-wise level the test did not establish a shift
beyond tolerance for any quantity. It also did not establish
equivalence. The tightest half-width was 0.1087% for the matched
fraction. Job 63109500 gave zero estimated power at zero shift
under the gate formula for every quantity.

An [exploratory breakdown](gpu_native_experiments.md#influence-of-the-paired-events)
in job 63111652 found fewer truth particles in all four files.
The deficit ranged from 1.04% to 1.19%. The two tracker count
changes had a correlation of 0.997 across events. This follow-up
leaves the original verdict unchanged.

### How much more precision would be needed?

The full reference used by job 63109500 has 102,400 events.
At that size and unchanged paired variance, only 13 quantities
would have at least 90% power. The relative charge-over-momentum bias
had the largest sample estimate, about 3.23 million pairs. At
the available reference size it would require roughly a 5.62-fold
reduction in the standard deviation of paired differences.

These [planning calculations](gpu_native_experiments.md#precision-estimates-from-the-new-test)
assume unchanged variance and zero true shift. More copies of the
same bank provide no new pairs. Further validation would have to reduce
the variance of differences between matched events and diagnose
the truth and photon energy shifts on separate data.

### Earlier comparison

The first candidate failed. Job 63104136 reconstructed all 128
pairs from job 63104132. The comparison used the official CPU Geant4
reference with the decision 0012 electron drop. It found four individual
failures, none surviving family-wise correction, and 62 unresolved
quantities. No quantity passed. The result retains the time window,
protected hits and the full truth rule. The readback in job
63104136 compared DD4hep with a host calculation from the GPU
step records. A [separate check](gpu_native_experiments.md#direct-hit-readback)
reads the device contribution array directly.

Job 63105524 projected the observed paired variance to the size
of the available reference. Only 13 of 66 quantities reached 90%
projected power at zero shift. More precise tracking or a coupled
random stream may reduce the variance, but this requires measurement
on a new sample. The [newer test](gpu_native_experiments.md#independent-decision-after-the-late-positron-fix)
excluded the files used to diagnose both the stacking failure and
the lost positron rest mass.

## Allocation record

The [Slurm accounting](https://github.com/murnanedaniel/Geant5/blob/36d086029383ef2160424b190d3f71b8339ad1cc/results/gpu-native-2026-12-13/accounting.csv)
through job 63124925 covers 610 requests, including
failed and cancelled work. Total use was 53.5625 node-hours
against the cap of 60. Phase 3 used 47.6753 hours in
addition to 5.8872 already charged. All requests ended
before the hold at 55 hours. The [chronology](https://github.com/murnanedaniel/Geant5/blob/36d086029383ef2160424b190d3f71b8339ad1cc/results/gpu-native-2026-12-13/chronology.csv)
checks author and committer times against Slurm submission
for each listed prediction. A blank start denotes a request
that never started.

## Reproduction

The code is in `bench/gpu/native`. The source of each prediction and
its Slurm submission time are in `results/gpu-native-2026-12-13/chronology.csv`.
The [data inventory](gpu_native_experiments.md#data-inventory) gives
the manifests for files kept outside Git. The [cross-build comparison](gpu_native_experiments.md#cross-build-check)
explains why the schedule checks use a control in the same executable.
