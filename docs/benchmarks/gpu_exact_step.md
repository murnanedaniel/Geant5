# One charged step on an A100

WP5, 12 December 2026. Can we afford the electron and positron steps in the calorimeters of the Open Data Detector?
This is [step A](gpu_step_ceiling.md#what-a-real-physics-run-has-to-show). A step is one call to the Geant4 stepping action,
including a call for a positron at rest.

## Prediction before submission

I expect 19 ns per charged step on one A100. I allow a range of 9 to 40 ns. That gives 53 million steps/s
(range 25 to 111 million). In [job 62943697](gpu_step_ceiling.md#what-we-know-already) the estimate for a Celeritas
charged step was 12.3 ns. I allow about half as much again for the full list of models, the state of each process
and the handling of secondaries. The low end allows for batching independent steps without waiting for a shower to
finish. At the high end, threads of a warp may spend much of the step waiting for a few long scattering or radiation
samples. These are estimates.

Stop at the first valid measurement above 14.3 ns. Even with photons and all other work free, the
2.60 million charged steps per event of job 63045412 would then take more than the allowance of 9.3 ms on four A100
(up to rounding). The threshold corresponds to 69.93 million charged steps/s per A100. For comparison,
[job 63064978](rest_of_geant4.md#the-gpu-kill-line-again-with-what-showers-cause) gives two requirements for the
whole shower, 88 million official steps/s per A100 with albedo on the GPU and 144 million with albedo back on the host.
The central prediction is 60% and 37% of these rates. A charged step alone cannot establish a shower rate.

## Measurement plan

Record the whole shower in a CPU run of the official configuration. Check the output against the pinned plugin.
Keep the material and cuts, placement, boundary status and safety, previous step, interaction lengths, multiple
scattering history, true and geometric lengths and the slab walks. Include roots, descendants and tracks that return.

Use the FTFP_BERT charged models with separate transportation and scattering. Include Urban and energy loss fluctuations,
Møller and Bhabha, both bremsstrahlung branches, WentzelVI and single scattering above 100 MeV, annihilation,
production cuts, secondary creation, the [electron drop](../decisions/0012-dropped-electrons.md),
the [late limit](../decisions/0011-late-track-limit.md) and relocation. Use independent random streams.
Do not use the recorded outcome to choose a process or a length.

Time one step per recorded charged input in device memory. Split the sample across four A100. For each device
warm up once and take the median of five CUDA event times over its fixed inputs. Divide the sum of the four
medians by the total charged count. Report the individual rates too. Exclude file reads, transfers, table construction
and detector output. Check coverage, occupancy, spills and queue traffic before a decision. Compare with the old
partial kernel on the same inputs as a timing control only. If the cost exceeds the limit, stop before testing equality.

## Rules for the physics comparison if cost passes

Compare with Geant4 on the same states, separately by charge and material, in these bins.

| Quantity | Separate bin | Edges for the rest |
| :--- | :--- | :--- |
| Kinetic energy (MeV) | At rest | 0.1, 1, 10, 100, 1000 |
| Safety (mm) | Boundary | 0.001, 0.1, 1 |


Use the limiting process fractions, stopping probability, mean true and geometric length, energy loss, deflection,
lateral displacement, secondary counts by species and secondary energy spectra in the same energy bands.
For continuous quantities also compare cumulative fractions at the deciles of an independent CPU calibration sample.
Compare mean, p99 and p99.9 of the random draw count by charge. Job 63045412 gave means of 15.4 for electrons
and 18.1 for positrons.

For each quantity use the relative shift from the CPU value and two standard errors from resampling paired events.
Report sample sizes, errors and the probability of resolving equality for zero shift under a normal approximation.
With standard error SE in fractional units the probability is `max(0, 2 Φ(0.001 / SE − 2) − 1)`.
Require at least 100 independent events and 10,000 observations per bin. Require 100 observations in each tail tested. Mark smaller bins, zero denominators and
indeterminate errors unresolved. Pass only if the entire interval is inside ±0.1%. An interval wholly outside
fails. All other intervals are unresolved. Keep all bins in the report. An unresolved result cannot establish equality.

Step comparisons alone cannot establish downstream agreement. Require the same interval test for every
[downstream quantity](physics_gate.md) in paired full events under [decision 0005](../decisions/0005-physics-gate-design.md).

## Implementation

The programs are in `bench/gpu/exact`. The observer build uses the source of the pinned benchmark plugin
(0386e72) with probes in the lean electron manager and the slab walk. The control uses the original binary.
Both use PGO3 with the drop, the time limit, the readout window, both slab walks and the zero and constant field
options. We keep worker zero, seed 3001, in a pool of 16 processes with 16 threads each. Every process reads the
same golden inputs. The other workers do not increase the number of independent events.

The recorder reads the residual interaction lengths and their mean free paths before the processes compete.
It also reads the Urban range at entry, range factor, minimum step and first step flag. We save the length
before the continuous processes act and the physical length after scattering in a separate reference file.
The GPU only reads the input states, placements and tables.

For each straight ray a second Geant4 navigator on the CPU finds the first surface and the placement across
it. The GPU compares the proposed geometric length with this distance and selects the placement after the step.
It limits lateral displacement in the local frame of a box or trapezoid. For other shapes it uses the remaining
safety from the start of the step. The input check rejects any nonzero field. This gives the replay the benefit
of free boundary searches. A shower calculation would need a navigator on the device.

We use the device functions of G4HepEm (9127109) for the range and loss tables, Urban scattering, fluctuations,
ionisation and bremsstrahlung. We call them separately to keep the single Geant4 step. Above the Urban limit
we implement mixed Wentzel scattering using material terms from Geant4. We interpolate in log energy and
evaluate the Mott ratio as a polynomial in the square root of one minus the scattering cosine. We sample the
two annihilation photons in the pair rest frame. Each input has its own Philox stream. Each thread can write
two daughters into fixed slots. Electronuclear interactions compete for the step and set a handoff flag
at selection. The replay excludes their hadronic final states.

These choices need validation. In particular the stepping tables and the interpolation in the Wentzel branch,
the recoil mass from the element and the displacement near a surface can change the distributions.
A cost measurement alone establishes no statistical agreement.

## CPU record

Job 63085096, worker zero. The pinned and instrumented runs gave identical output in all 37 collections
on all 16 events. The engine counts, lean manager counts and photon walk totals agree too. All six regions
are present, including both absorber regions. We matched every charged input to its reference by event,
track and step. The field was zero throughout the charged sample.

| Count in job 63085096 | Total |
| :--- | ---: |
| Stepping calls for electrons, positrons and photons in the calorimeters | 47,084,911 |
| Charged calls, the denominator for timing | 32,591,458 |
| Of those, positrons at rest | 395,398 |
| Of those charged calls, kinetic energy at least 100 MeV | 680,030 |
| Charged calls with different geometric and physical lengths | 31,997,211 |
| Photon slab walks | 3,910,532 |
| Planes crossed in those walks | 61,079,800 |

Job 63084861 stopped on a segmentation fault in the separate table process. In job 63085096 the
stack trace from the same failure showed a deallocation in `InitElectronData`. The PGO3 patch for the
material cache changes the size of `G4CrossSectionDataStore`, which G4HepEm allocates on the stack.
Rebuilding G4HepEm against PGO3 and repeating the export in step 2 of job 63085096 worked.
Step 3 checked the record. Slurm marked the job failed because the script returned the error
of the first table process after the identity check.

## Cost passed after correcting the materials

I withdrew the 8.466 ns timing from job 63085429. It triggered the gate before I found a material
index mismatch during a separate geometry check (job 63089496). Geant4 can assign different indices to
material and cut couples in separate processes. The recorder and table exporter of job 63085096 ran
in separate processes. Matching indices alone put some tracks in the wrong material.

Job 63089643 joined each step to its placement and matched material names to the exported tables using
the elements and production thresholds. Of the calibration steps, 14,061,345 needed new indices.
All 287,650,722 validation steps from job 63087865 already had the right indices. That check covers
the inputs of GPU gate job 63089039. The CPU calibration deciles use the original Geant4 outcomes.

| Material, job 63089643 | Index in calibration record | Index in exported tables | Steps remapped |
| :--- | ---: | ---: | ---: |
| G10 | 11 | 13 | 4,687,412 |
| GroundOrHVMix | 12 | 14 | 2,004,936 |
| siPCBMix | 13 | 11 | 7,197,556 |
| Polystyrene | 14 | 12 | 171,441 |

Job 63089671 repeated the timing with the corrected indices. The binary from job 63085140,
input states from job 63085096, partitioning and random streams were the same as in the first timing.
The first timing used 80 GB devices and the repeat used 40 GB devices, so a difference in timing
cannot be assigned to the materials alone.
On four A100-SXM4-40GB the sum of the four median times was 277.9092 ms. Dividing by the charged
count gives 8.527 ns per input, below the prediction and the stop line. The corresponding rate
is 117.3 million official charged steps/s per A100. That is 1.33 times the lower shower requirement
of job 63064978 and 0.81 times the higher one.

| Partition of job 63089671 | Charged steps | Median ms | ns per step | Million steps/s per A100 |
| :--- | ---: | ---: | ---: | ---: |
| 0 | 8,377,205 | 71.0868 | 8.486 | 117.8 |
| 1 | 5,699,349 | 48.2702 | 8.469 | 118.1 |
| 2 | 7,952,301 | 67.0959 | 8.437 | 118.5 |
| 3 | 10,562,603 | 91.4563 | 8.659 | 115.5 |

Job 63089671 produced one finite result per input and included every at-rest step. The partial control
on the same input arrays took 1.414 ns per input. It still skips zero energy and positions outside its
stacks. The measured cost ratio of 6.03 includes the change in coverage and the writes of the final
state and daughters. The control cannot measure a physics speedup.

In job 63089671 the occupancy limit from CUDA was 18.75%. The compiler in job 63085140 reported
158 registers per thread and no spill loads or stores. It also reported a stack frame of 424 bytes.
Job 63089671 used 248 bytes of input per step and reserved 392 bytes of output including the two daughter
slots. Those sizes give the memory layout. Actual memory traffic and achieved occupancy were not measured.
There was no queue of live tracks. In three steps the kernel selected a handoff for nuclear physics.
The recorded drop count for this kernel was zero. The record includes descendants of photon steps
with the official drop applied on the CPU.

The prediction gave too much weight to the earlier Celeritas time. We timed a single kernel with all
states ready, no search for a boundary and no queue to drain. There is no timing that separates these effects.
The result justified testing equality.

### Work in the timed kernel

| Operation | Treatment in job 63089671 |
| :--- | :--- |
| Urban multiple scattering and energy-loss fluctuations | Timed, using G4HepEm with the recorded Urban history |
| Møller and Bhabha ionisation | Timed, with thresholds from each material and cut couple |
| Seltzer-Berger and high-energy bremsstrahlung | Timed, with separate samplers below and above the model transition |
| WentzelVI and single Coulomb scattering | Timed step limit, angular sampling, recoil and displacement. The CPU precomputes material terms |
| Positron annihilation in flight and at rest | Timed, including directions, energies and polarizations of both photons |
| Production cuts | CPU precomputes material and cut tables. The GPU applies the thresholds in sampling and secondary creation |
| Secondary setup | Timed writes of kinematics, placement, time and ancestry to fixed slots. Tracking the daughters is excluded |
| Electron drop, decision 0012 | Timed range and plate-distance test on eligible daughters |
| Time limit | Timed check of retarded time at the end of the step |
| Boundary and relocation | CPU precomputes distance and the neighbor. Selection on a crossing and limiting the lateral move are timed |
| Hits, cell identifiers, hand-back and truth output | Excluded from step A |

Job 63045412 gives 2.60 million charged steps per event. With perfect balance across four A100,
the time of job 63089671 scales to 5.54 ms per event. Against the 9.3 ms allowance that leaves
3.76 ms per event for geometry, photons and output together, or 5.78 ns per charged input on one A100.
This is a budget for step B conditional on retaining the measured charged cost.

## Gate calculation

The calibration inputs are the golden events at offsets 0 to 15 (job 63085096). The deciles from
these events cover 443 strata (job 63087865). Job 63087865 ran the next 112 golden events with the same
CPU options. The output of worker zero matched the pinned control bit for bit in all 37 collections.
GPU job 63089039 used the binary of build job 63087882 and the validation sample of job 63087865. A GPU thread starts from the corresponding CPU state. We use the same
kernel as for timing, with fresh Philox keys. The additional kernel saves the outputs for comparison.

We match steps by event, track and step number. We group them by charge, material, pre-step safety
and energy as specified above. At each edge the upper bin includes the edge. The separate boundary bin
uses the Geant4 step status. We measure deflection in radians and displacement perpendicular to the
incoming direction. Loss is the change in kinetic energy. Stopping includes a positron waiting to
annihilate. The secondary spectra are counts per input in each energy band. We compare the process
that limited the step, including a discrete process whose final sample was rejected.

Use 2,000 paired bootstrap samples of events for the errors. For a percentile, take the first draw
count at which the cumulative fraction reaches the target. Count both tails at a cumulative threshold.
For rare process and secondary bins require at least 100 occurrences on each side. Keep an empty
category, an uncalibrated decile and a zero bootstrap error unresolved. Intervals and power are per
quantity. The step gate can reject a candidate before a full shower and downstream test.

### A difference at boundaries

An independent geometry check (CPU job 63089733) used the first 10,000 rows from each thread of job
63085096. For 467 moving tracks, locating the starting point with its direction picked another
calorimeter volume. All 467 took a zero-length step in Geant4. Computing the exit from the recorded
placement also gave zero. Starting in the other placement reproduced the distance from the separate
Geant4 navigator in the replay within a micrometre in every one of these cases.

I checked the paths of the validation replay after that finding. In job 63088017, step 3,
44,436,333 moving inputs started with Geant4 boundary status. Of those, 987,090 had a CPU
geometric length below 1e-9 mm. For every one, both the separate navigator query and the GPU
step exceeded that length threshold. In 957,696 cases the GPU moved over a micrometre.
A fresh directional search at a surface can skip the step that the continuing track takes to
leave the current volume. This diagnostic uses the recorded step outcomes only for comparison.
