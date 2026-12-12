# One charged step on an A100

WP5, 12 December 2026. Can we afford the electron and positron steps in the calorimeters of the Open Data Detector?
This is [step A](gpu_step_ceiling.md#what-a-real-physics-run-has-to-show). A step is one call to the Geant4 stepping action,
including a call for a positron at rest.

The candidate passed the cost check and failed the physics gate. Job 63090881 took 8.481 ns per charged input against the
14.3 ns limit. Job 63090919 found 4,606 failures in the step comparison. Even in the interior
of tungsten plates the path lengths and energy loss differed. The candidate stops here.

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
options. We keep worker zero in a pool of 16 processes with 16 threads each. The timing and validation
records (jobs 63085096 and 63087865) use seed 3001. The replacement calibration (job 63090866) uses
seed 93001. Every process reads the same golden inputs. The other workers do not increase the number of independent events.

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

A later integration smoke test (job 63090548) also exposed a difference in the rest mass.
The original replay used 0.51099895 MeV for the electron mass in its own functions.
The pair threshold exported from Geant4 in job 63089993 implies 0.51099891 MeV, the value used
by G4HepEm. Both paths in the repeat use the latter value.

The stepping tables and the interpolation in the Wentzel branch,
the recoil mass from the element and the displacement near a surface can change the distributions.
A cost measurement alone establishes no statistical agreement.

## CPU record

Job 63085096, worker zero. The pinned and instrumented runs gave identical output excluding the event-header wall-clock timestamp in all 37 collections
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

## Cost passed after correcting the materials and at-rest initialization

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

Job 63089671 repeated the timing with the corrected indices. I withdraw that timing too.
Review of commit 5dd3c7d6 found that annihilation at rest read the output energy before
initialization. The value could come from a previous batch or uninitialized memory.
The repeat sets the energy from the input before branching. Each device first tests
256 at-rest calls with a previous energy of 7.25 MeV in each output slot, then repeats
with NaN. Each test uses the actual charged kernel.

Job 63090881 used build 63090874 and the aligned inputs from job 63085096. All four
devices passed both regression tests. The kernel also checked every recorded at-rest
annihilation for two photons with the electron rest energy and opposite unit directions.
The sum of the four median times on A100-SXM4-40GB devices was 276.4025 ms. Dividing
by the charged count gives 8.481 ns per input. The rate per A100, aggregated over four
partitions, was 117.9 million official charged steps/s. This is 1.34 times the lower shower
requirement of job 63064978 and 0.82 times the higher one.

| Partition of job 63090881 | Charged steps | Median ms | ns per step | Million steps/s per A100 |
| :--- | ---: | ---: | ---: | ---: |
| 0 | 8,377,205 | 71.0668 | 8.483 | 117.9 |
| 1 | 5,699,349 | 48.3467 | 8.483 | 117.9 |
| 2 | 7,952,301 | 67.2310 | 8.454 | 118.3 |
| 3 | 10,562,603 | 89.7580 | 8.498 | 117.7 |

Job 63090881 produced one finite result per input and included every at-rest step. The partial control
on the same input arrays took 1.414 ns per input. It still skips zero energy and positions outside its
stacks. The measured cost ratio of 6.00 includes the change in coverage and the writes of the final
state and daughters. The control cannot measure a physics speedup.

In job 63090881 the occupancy limit from CUDA was 18.75%. The compiler in job 63090874 reported
158 registers per thread and no spill loads or stores. It also reported a stack frame of 424 bytes.
Job 63090881 used 248 bytes of input per step and reserved 392 bytes of output including the two daughter
slots. Those sizes give the memory layout. Actual memory traffic and achieved occupancy were not measured.
There was no queue of live tracks. In three steps the kernel selected a handoff for nuclear physics.
The drop count was zero in job 63090881. The record includes descendants of photon steps
with the official drop applied on the CPU.

The prediction gave too much weight to the earlier Celeritas time. We timed a single kernel with all
states ready, no search for a boundary and no queue to drain. There is no timing that separates these effects.
The result justified testing equality.

### Work in the timed kernel

| Operation | Treatment in job 63090881 |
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
| Geant4 user step limiter | Excluded |
| Hits, cell identifiers, hand-back and truth output | Excluded from step A |

Job 63045412 gives 2.60 million charged steps per event. With perfect balance across four A100,
the time of job 63090881 scales to 5.51 ms per event. Against the 9.3 ms allowance that leaves
3.79 ms per event for geometry, photons and output together, or 5.83 ns per charged input on one A100.
This is a budget for step B conditional on retaining the measured charged cost.

## Gate calculation

I withdrew the original comparisons of job 63088017. In addition to the at-rest bug,
the input slices in jobs 63085096 and 63087865 both start at local event zero.
The shared initial seed meant the CPU streams could overlap despite different input events.

Job 63090866 used seed 93001 for the new calibration record. It covers golden offsets 0 to 15.
Job 63090919 computed the deciles from 32,391,885 steps in 445 calibration strata.
Job 63087865 used seed 3001 and the next 112 events for validation. In both samples
every collection of worker zero matched the pinned CPU control apart from the event-header
timestamp. The timing sample keeps its original seed and serves only for cost.
Job 63090907 used the same binary as timing job 63090881 and fresh Philox keys.
Both jobs printed the SHA256 of the executable before launch. Both reported
`b5c31284a56bf790f03f35adb378ed6ebf8d5d8801f8ed51872ef24577a70ade`.
All 3,555,144 at-rest calls passed the new conservation checks. An additional kernel
saved the output of each step for comparison.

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
63085096. The initial location differed for 469 moving inputs. The detailed comparison
required a second valid calorimeter placement. Two inputs had an outside or ambiguous
result and were excluded from that comparison. All 467 remaining inputs took a zero-length step in Geant4. Computing the exit from the recorded
placement also gave zero. Starting in the other placement reproduced the distance from the separate
Geant4 navigator in the replay within a micrometre in every one of these cases.

I checked the paths of the validation replay after that finding. In job 63090919, step 6,
44,436,333 moving inputs started with Geant4 boundary status. Of those, 987,090 had a CPU
geometric length below 1e-9 mm. For every one, both the separate navigator query and the GPU
step exceeded that length threshold. In 957,696 cases the GPU moved over a micrometre.
A fresh directional search at a surface can skip the step that the continuing track takes to
leave the current volume. This diagnostic uses the recorded step outcomes only for comparison.

## The charged step failed the gate

Job 63090919 matched 287,650,722 CPU and GPU steps from 112 events. It found failures in
the physical quantities as well as the random draw counts. The step failed before the downstream
test. The timing therefore gives the cost of this candidate. The experiment leaves open whether
a statistically equal implementation can meet the cost target.

| Comparisons in job 63090919 | Pass | Fail | Unresolved |
| :--- | ---: | ---: | ---: |
| Mean lengths, loss, deflection and displacement | 238 | 330 | 1,692 |
| Cumulative fractions at calibration deciles | 1,531 | 3,719 | 15,090 |
| Limiting process | 130 | 299 | 2,735 |
| Stopping | 34 | 13 | 405 |
| Secondary counts by species | 12 | 94 | 1,702 |
| Secondary energy spectra | 0 | 146 | 12,510 |
| Random draws by charge | 0 | 5 | 1 |
| Total | 1,945 | 4,606 | 34,135 |

Job 63090919 tested 90 quantities in each of 452 occupied strata, plus the draw comparisons.
Several quantities share the same steps and deciles often coincide. The rows count comparisons,
including empty secondary categories, and are correlated. Among unresolved comparisons, 5,400
had too few events and 9,540 had too few observations. The other reasons in the analysis were
a zero reference, too few tail observations, an indeterminate error and an interval overlapping
the tolerance. The CSV on CFS gives the reason per comparison.

### Electrons in tungsten

Take electrons between 1 and 10 MeV in TungstenDens24. Select a safety from 0.001 to 0.1 mm. Job 63090919 matched 14,272,554 such steps across all 112 events.
The intervals below are relative shifts in percent, with two standard errors on either side.
Power is the estimated probability of resolving agreement if the true shift were zero.

| Quantity in job 63090919 | CPU | GPU | Shift (%) | Interval (%) | Power |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Mean true length (mm) | 0.119318 | 0.119517 | +0.167 | +0.133 to +0.200 | 0.99993 |
| Mean geometric length (mm) | 0.071249 | 0.071383 | +0.189 | +0.165 to +0.213 | >0.99999 |
| Mean energy loss (MeV) | 0.302483 | 0.303080 | +0.197 | +0.132 to +0.263 | 0.704 |
| Mean lateral displacement (mm) | 0.042175 | 0.042247 | +0.172 | +0.134 to +0.209 | 0.99915 |
| Fraction limited by multiple scattering | 0.785538 | 0.787560 | +0.257 | +0.246 to +0.269 | >0.99999 |

All five intervals lie above the tolerance. These are interior steps, so the boundary effect above
cannot explain the whole discrepancy. The fraction limited by multiple scattering differs by
over 40 standard errors in this bin (job 63090919). The test does not isolate which model or
table causes the shift.

### Random draws

The CPU counter measures draws between stepping actions, including the start of a track for the
first step. The GPU counts calls to the uniform generator during the replay. How a sampler uses
uniform variates can change these numbers even if its distribution agrees.

| Job 63090919 | CPU | GPU | Shift (%) | Standard error (%) | Power | Decision |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| Electron mean | 15.363 | 16.269 | +5.893 | 0.017 | 0.99990 | Fail |
| Electron p99 | 32 | 31 | −3.125 | 0.648 | 0 | Fail |
| Electron p99.9 | 37 | 35 | −5.405 | 1.057 | 0 | Fail |
| Positron mean | 18.069 | 18.337 | +1.481 | 0.032 | 0.719 | Fail |
| Positron p99 | 35 | 34 | −2.857 | 0.111 | 0 | Fail |
| Positron p99.9 | 47 | 47 | 0 | 1.030 | 0 | Unresolved |

Job 63090919 counted 223,490,142 electron and 64,160,580 positron inputs. A power of zero
means that even a shift centered on zero would have an interval wider than the tolerance.
Large differences can still fail the test.

### Scope of the result

The Geant4 step limiter set the length of 49,473 CPU steps in job 63090919.
The kernel omitted that limiter. The analysis groups those calls with nuclear interactions in
the other process category. Nuclear final states, hit production and subsequent steps after a
different outcome are outside the replay. The comparison covers one conditional step on the
original shower states. It gives no measurement of the change in reconstructed events.

## Reproduction and records

The scripts in `bench/gpu/exact` use the site's pinned Geant4 and DD4hep image, the PGO3 archives
and the local G4HepEm checkout. The records and build products stay on CFS. Results for this run
are in `results/gpu-exact-step-2026-12-12`. The initial prediction and interval rules are in
commit `450a0bbe`.

| Stage | Program and arguments | Jobs in this study |
| :--- | :--- | :--- |
| CPU calibration and control | `record.sbatch` | 63084861 stopped, 63085096 with the replacement export described above, 63090866 new deciles |
| CPU validation and control | `validation.sbatch CAL` | 63087865 |
| CPU index check | `align.sbatch CAL VAL` | 63089643 |
| Compile for the A100 on a CPU node | `build.sbatch` | 63085064 first build, 63085140 timed build, 63087882 added gate output, 63090874 repeat |
| Cost | `run.sbatch ALIGN/CAL BUILD` and `report.py` on the aligned CPU directory and timing directory | 63085429 withdrawn, 63089671 superseded, 63090881 repeated after review |
| Untimed output after a cost pass | `gate.sbatch ALIGN/VAL BUILD` | 63087919 cancelled before allocation, 63089039 withdrawn, 63090907 repeated after review |
| Paired distributions | `analyze.sbatch CAL VAL GATE` | 63088017 withdrawn, 63090919 repeat |
| Boundary diagnostic | `zero_steps.py` on the validation record and GPU output | 63088017 step 3, 63090919 step 6 |

Replace the capitalized arguments with the corresponding job numbers. The alignment directory links
the unchanged state and reference files and stores the remapped placements. In the original run
I launched validation after the initial cost result. The corrected timing used the same charged kernel.
The original analysis read the debug output through a directory link from the cancelled job's path.
For the repeat, use the aligned timing sample for cost and the new calibration sample only for deciles.
The per-event sums and full comparison CSV require access to CFS at Perlmutter.

The four partitions of a timing run each have a `device-*.log`. The `charged ms` rows give the five
times and the medians. The `counts` fields are named in `report.py`. The gate CSV on CFS contains CPU and GPU
values, relative shifts and standard errors in percent, power as a probability and the reason for each
unresolved comparison. A missing estimate is written as `nan`.

The withdrawn comparison from job 63088017 is archived on CFS in
`/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/compare-63088017/`.

| File | SHA256 of the compressed file |
| :--- | :--- |
| `sums.txt.gz` | `47987be26e90a3736aff7743275146158fe7ac3522b421cc6a94021349b16243` |
| `gate.csv.gz` | `e5f0b53443a222ed978c8f64a62584ba41c3121cf549f821bab96a8b43c95efa` |

The replacement files from job 63090919 are on CFS in
`/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/compare-63090919/`.

| File | SHA256 of the compressed file |
| :--- | :--- |
| `sums.txt.gz` | `77d0db8a1435d512d1f57c0dc4ee2d0af8c0b73f08e59e9c96fa37478c75937b` |
| `gate.csv.gz` | `fccb05ba4ca7d889c330e39ec0312f12b3deb0138b76a3a6b2786188ad8a20d3` |

To repeat the analysis of job 63090919, decompress `sums.txt.gz` from CFS and the two files `draws.txt.gz` and
`deciles.txt.gz` from the repository's `compare-63090919` directory into a work directory.
Run `bench/gpu/exact/gate.py` there with NumPy. The script reads `sums.txt`, `draws.txt` and
`deciles.txt`. Use `check_gate.py gate.csv` to check counts, shifts, interval decisions and power.
The scripts use the event count of job 63087865.

Step A used 2.175 node-hours from Slurm elapsed time, including the failed and superseded jobs
in the table. The account includes any short diagnostic or build that ran inside the same allocation.
The separate shower smoke allocations are outside this total.
