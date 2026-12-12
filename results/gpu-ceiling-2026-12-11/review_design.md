**The experiment is worth doing for 2.5–10 node-hours. I would change the design before writing CUDA.** The largest risks are measuring the wrong shower population, underpricing the physics, and treating a prototype's measured throughput as an upper bound.

## 1. Arithmetic

The arithmetic is sound, conditional on the cost attribution.

| Quantity | My calculation |
|---|---:|
| Charged EM steps/event | 2.36 M |
| Photon steps/event | 1.10 M |
| Total EM steps/event | 3.46 M |
| EM CPU cost | 44.5 node-ms |
| Budget at 5× | 8.90 node-ms |
| Required per node | 389 M steps/s |
| Required per A100 | **97.2 M steps/s** |
| Effective GPU time per step | **10.3 ns** |

Two qualifications:

- The drop counts are detector-wide, and the 4.3 ms saving includes indirect effects. Attributing both entirely to calorimeter EM is a reasonable first estimate.
- The record replaces the step-count estimate only. It cannot establish CPU cost. Repeat the particle/region timing on the official build, preferably independently of stack unwinding. The lost-thread checks are encouraging but insufficient.

Use 97 M/s provisionally. Show sensitivity to ±5 percentage points in the original CPU share, which gives roughly 89–107 M/s.

## 2. Prediction

My priors for **complete shower kernels**, in millions of official-equivalent steps/s/A100:

| Design | Low | Central | High | Central node-ms |
|---|---:|---:|---:|---:|
| Sorted queue | 70 | **150** | 300 | 5.8 |
| Warp per history | 12 | **45** | 120 | 19.2 |

These are engineering estimates, not confidence intervals.

The Celeritas measurement is the better anchor. Even granting the entire estimated 53 ms saving from the walk, 111 GPU-ms remain before accounting for the walk itself. The large-batch extrapolation improves matters considerably, but it already assumes excellent occupancy.

I would credit specialization and fusion with roughly 2–3× over an efficient equivalent-work baseline. Your 300 M/s central prediction requires 3.33 ns per complete step. That is ambitious.

The FLOP argument is weak. FP64 transcendental functions, integer RNG instructions, dependent gathers, rejection loops, register pressure and divergent branches determine the effective instruction throughput. Neither peak FP64 nor nominal HBM bandwidth establishes a useful prediction here.

## 3. Is this an honest ceiling?

**As written, it is an optimistic performance model.** A slow implementation cannot establish that a faster implementation is impossible.

The most important correction concerns the shower roots. Your [earlier bank measurement, section 2](https://github.com/murnanedaniel/Geant5/blob/main/docs/benchmarks/gpu_two_pass.md) found that **95% of roots were born inside the calorimeters, carrying 46% of the energy**. An entry-only bank invalidates the experiment, especially the warp design.

Include these costs:

| Component | Minimum credible implementation |
|---|---|
| RNG | Actual Philox generation and FP64 conversion, conditional draws, rejection tails, Gaussian and Poisson sampling. Measure distributions of draws. |
| Tables | Realistic material-cut couples, energy indexing, interpolation, dependent lookups and table sizes. |
| Charged transport | Competing process limits, residual interaction lengths, true/geometrical path conversion, MSC displacement, safety, relocation, fluctuations and stopping. |
| Photons | Actual multi-plane walk with cross-section updates per crossed material, interaction selection, secondary kinematics and Rayleigh sampling. |
| Geometry | Module transforms, lateral exits, grazing tracks, gaps, boundary tolerances and an explicit fallback cost. Include field transport wherever required. |
| Secondaries | Full initialization, cuts, `safe03`, allocation, queue insertion, annihilation at rest, and transport of descendants. |
| Scoring and truth | Sensitive-volume selection, segmentation, timed contributions, ancestry, track endpoints, ordering and sufficient output traffic. |

The proposed Urban-only treatment also misses the high-energy Wentzel and single-scattering branch of [Geant4 11.3 standard EM](https://raw.githubusercontent.com/Geant4/geant4/v11.3.0/source/physics_lists/constructors/electromagnetic/src/G4EmStandardPhysics.cc). Include its measured frequency and representative cost.

An atomic cell sum is insufficient. Your earlier study already demonstrated that contribution order affects digitisation. Time an ordered-output variant.

Conversely, charging every step for scoring, every track for worst-case RNG, or transporting photons separately through every plane would be unnecessarily pessimistic.

**Remove the 20% linear rescaling rule.** Equal step counts can conceal entirely different workloads. Compare charged/photon counts, process frequencies, planes traversed, secondaries, RNG quantiles, sensitive hits and live-population distributions. Reject or recalibrate a mismatched surrogate.

## 4. Two-day implementation strategy

**Design 1 — my preferred bet**

- Start with separate persistent charged and photon queues. Include an unsorted baseline. Your Celeritas particle sort actually lost performance.
- Use SoA, separate hot and cold state, preallocated buffers and warp-aggregated reservations for secondaries.
- Refill continuously across events. Sweep approximately 64k–1M active tracks.
- Try splitting rare discrete interactions from the fused kernel if register pressure is high. Try coarse energy buckets before material sorting.
- Measure spills, active lanes, queue traffic and the drain tail. Include all partitioning and refill time.

**Design 2 — worth a cheap test**

- First simulate lane occupancy from the recorded shower trees. Compute useful lane-steps divided by issued lane slots.
- Use persistent warps, register-resident active tracks, ballots and shuffle-based allocation. Keep a small shared-memory stack and a lossless global overflow path.
- Test 4-, 8-, 16- and 32-lane groups. Small histories will dominate the root count.
- Avoid reserving a large worst-case shared stack per warp. It can destroy residency.

The historical bank implies roughly 80 current-equivalent steps per root on average, with an extremely skewed distribution. A GeV shower's maximum population is a poor predictor of utilization.

Both schedulers should call the **same device physics routines**. Two days is plausible for the scheduler comparison. Implementing all the listed physics surrogates credibly in that time is much less plausible.

## 5. Record and identity

Add:

- Event, root, track and step IDs, creator process, secondary IDs and ordering.
- Pre/post position and time, step status, termination reason, material-cut couple, physical placement and boundary information.
- Previous step length, interaction-length state, MSC history and true versus geometrical length where available.
- Secondary directions, positions, times, cut/drop decisions, hit contributions and truth owner.
- Walk entry state, number of skipped planes, material sequence and exit reason.

Two project-specific traps:

1. [G5StepDump](https://github.com/murnanedaniel/Geant5/blob/main/bench/plugin/src/Geant5StepDump.cpp) uses floats. Preserve doubles for boundary-sensitive replay.
2. [G5SlabWalk](https://github.com/murnanedaniel/Geant5/blob/main/bench/plugin/src/Geant5SlabWalk.cpp) performs process queries and random draws before ordinary stepping, and increments the track step number for skipped planes. Instrument the manager explicitly. Count actual stepping-action calls separately.

Use the official retarded-time limit and readout window. Record internally born roots using the existing [EM bank logic](https://github.com/murnanedaniel/Geant5/blob/main/bench/plugin/src/Geant5EmBank.cpp), without killing them.

`bitwise.py` is necessary and strong for stored output. Also compare final RNG states, track/step counts and rolling transition hashes. Invisible absorber histories can change without changing stored output.

The 7 GB estimate allows only 127 bytes/step. Budget substantially more, especially if storing actual random values.

## 6. Decision rule

Retain the original 5× kill rule, but distinguish it from feasibility of the PI's target.

| EM budget | Required M steps/s/A100 |
|---|---:|
| 8.9 ms — original kill rule | 97 |
| 8 ms — consumes the entire target | 108 |
| 5 ms | 173 |
| 4 ms | 216 |
| 3 ms | 288 |

At 97 M/s, even free hadronic transport cannot reach 8 ms.

I would use three outcomes:

- **Below 97 M/s** — stop after confirming workload fidelity, saturation and absence of obvious implementation bottlenecks.
- **97–200 M/s** — permit one tightly bounded exact-electron experiment. The whole-engine case remains weak.
- **Above 200 M/s** — pursue exact charged transport and parallel hadronic feasibility measurements.

Report both kernel-only and output-inclusive rates, with repeated warm measurements and a four-GPU scaling check.

Finally, settle what *exact* means. Preserving conditional physics laws permits independent Philox streams. Reproducing the original Geant4 event stream bit-for-bit imposes much stronger ordering and numerical constraints. Neither proposed scheduler demonstrates that capability.

**Verdict — proceed after changes.** Fix the root population and slab accounting, remeasure CPU attribution, strengthen the physics and truth workload, replace aggregate rescaling with workload validation, and add a separate 200 M/s milestone for whole-engine feasibility.
