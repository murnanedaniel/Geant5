# Review of PR 129 at `f46b00c`

**The revised conclusion is justified. The kill decision remains open, and the evidence supports one bounded exact charged-step experiment.** The revision corrects most of the earlier review. The rerun confirms the scheduler ranking and the substantial workload mismatch.

There are still two important technical problems. The partition experiment changes the random streams when it changes the batch size, and the boundary fix leaves a path that can propagate a charged particle backwards in time. Several reporting errors also remain.

I verified the [PR head](https://github.com/murnanedaniel/Geant5/pull/129), the revised page, the CUDA sources, the compressed cost map, the record summary and worker logs, all 32 rerun JSONs, and the previous replay results. This was a read-only review. I did not execute the CUDA benchmark.

Line references below are to `f46b00c`.

- [Page — `gpu_step_ceiling.md`](https://github.com/murnanedaniel/Geant5/blob/f46b00c/docs/benchmarks/gpu_step_ceiling.md)
- [Physics — `physics.cuh`](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/physics.cuh)
- [Replay — `replay.cu`](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/replay.cu)
- [Job — `gpu_ceiling.sbatch`](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/jobs/gpu_ceiling.sbatch)
- [Rerun results — 63060859](https://github.com/murnanedaniel/Geant5/tree/f46b00c/results/gpu-ceiling-2026-12-11/replay_63060859)

## 1. Disposition of the previous review

### Arithmetic

| Previous finding | Status | Evidence |
|---|---|---|
| Distinguish event-cycle and event CPU shares | **Addressed** | Page 54–56 gives 61.6%, 55.6% and 56.8% with the correct denominators. |
| Remove the misleading 87.0 versus 83.6 comparison | **Addressed** | Page 60–62 explains the mixed profiler pool and separate production jobs. |
| Describe 46.5 ms as an attribution estimate | **Addressed** | Page 57, 62–64. |
| Show the work-only sensitivity of 108 M/s | **Addressed** | Page 63–64. |
| Correct the remaining CPU cost | **Addressed** | Page 90 gives about 37 node-ms. |
| Retain the original threshold and sensitivity | **Addressed** | Page 66–73, 337–345. |
| Separate replay time from extrapolation to official steps | **Partly addressed** | Page 14–29 distinguishes the workloads and explicitly acknowledges the failed check. Lines 21–23 still call ideal four-GPU times measured. |
| Publish the omitted workload rows | **Addressed** | Page 261–271 includes all eleven rows. |
| Publish process-frequency discrepancies | **Partly addressed** | Page 276–277 gives Rayleigh and conversion. Comparable charged-process classifications and the full process comparison are still absent. |
| Report the failed recalibration requirement | **Addressed** | Page 273–275 and 350–353 explicitly state that recalibration did not happen and that no band has been established. |

I recomputed the twelve cost-map rows again. They give 982,827,340 steps and 1,725.5969 CPU-seconds. The resulting arithmetic is sound.

| Quantity | Recomputed |
|---|---:|
| Official calorimeter EM steps/event | 3.839169 M |
| Event-cycle share | 55.6283% |
| Event CPU share | 56.8151% |
| Attributed EM cost | 46.5053 node-ms |
| Fivefold budget | 9.3011 node-ms |
| Required throughput/A100 | 103.1917 M/s |
| Work-only sensitivity | 108.0379 M/s |
| ±5 percentage-point sensitivity | 94.68–113.38 M/s |
| Remaining CPU cost | 37.0947 node-ms |

### Go or stop

| Previous finding | Status | Evidence |
|---|---|---|
| Leave the kill decision open | **Addressed** | Page 9, 26–30, 350–353. PR body line 11 agrees. |
| Authorise only the bounded charged experiment | **Addressed** | Page 350–353. |
| Defer the full engine and hadronic experiment | **Addressed** | Page 352–353. |
| Drop the tested warp implementation without generalising to the design family | **Addressed** | Page 250–252, 353 explicitly identifies untested alternatives. |
| Correct the description of overflow processing | **Addressed** | Page 250–252 correctly describes the second launch and leaves the slowdown unexplained. |
| Explain the 120 M/s minimum and 3.2 ms remaining at 200 M/s | **Addressed** | Page 347–348. |

The outcome paragraph is now substantially what I recommended. The eight-event queue/warp rate ratio is **9.159×**.

One inconsistency remains in the decision framework itself, discussed below.

### Celeritas

| Previous finding | Status | Evidence |
|---|---|---|
| Remove the 8.7 ms headline | **Addressed** | Page 20 gives about 21 node-ms for 9.3 M native steps. |
| Distinguish native steps from official-equivalent steps | **Partly addressed** | Page 20, 26, 77–88. The numerical conversion is correct, but the explanation omits the factor of four and still conflates distinct workloads. |
| Remove the claim of equivalence by construction | **Addressed** | The previous claim has been deleted. Page 293–327 now requires validation. |
| Report the earlier physics-gate failures | **Not addressed** | Page 20 and 77–88 still describe the result as full physics without disclosing the earlier failures. |
| Remove the second-band placement and 2.2× specialisation margin | **Addressed** | Neither claim remains in the results or decision. |
| Qualify the proposed removal of boundary crossings | **Not addressed** | Page 87 still overstates the number of crossings removed by the walk. |

The comparison is much improved, but I would still revise it before publication.

### Replay-code findings

| Previous finding | Status | Evidence |
|---|---|---|
| Identical annihilation-photon RNG streams | **Partly addressed** | Physics 45, 248–257 adds a child ordinal and removes the deterministic sibling duplication. No independence or collision test is supplied. |
| Algebraically cancelled fluctuations | **Partly addressed** | Physics 315–327 now samples fluctuations with meaningful normalisation. Distribution and tail validation remain absent. |
| Crossing orientation after scattering | **Partly addressed** | Physics 165–182, 332, 398 uses the incident orientation for slice selection. The ECal-to-HCal handoff still has a reversal fault. |
| Below-threshold conversion and zero-energy positrons | **Addressed** | Physics 436–439, 501–507 enforces the threshold and handles low-energy conversion products within the common physics function. |
| Partial-state single-step replay | **Partly addressed** | Page 247–249 describes the limitation. Replay 48, 63–67, 183–187 still discards descendants and final state and lacks transport history. |
| Process-specific secondary cuts | **Partly addressed** | Physics 477 and page 282–283 clarify the Compton threshold. Physics 363 still applies the electron threshold to positrons. No secondary-spectrum validation is supplied. |
| Associate each repetition's counters with its own timing | **Partly addressed** | Replay 219–226, 299–301, 320–321 correctly calculates individual rates and their median. Caps and most counters still describe only the final repetition. |
| Investigate scheduler-dependent physics differences | **Partly addressed** | Page 255 reports the surviving charged-step discrepancy. Its cause remains unexplained. |

### Additional reporting corrections

| Previous finding | Status | Evidence |
|---|---|---|
| Identify the winning queue as unsorted | **Addressed** | Page 245–246. The measured sorting difference is indeed below 1%. |
| Describe the actual queue layout and launch scheme | **Partly addressed** | Page 245 identifies particle separation and host control, but omits the double-buffered array-of-structures layout and incorrectly says the host launches each step. Replay 71–78, 238–264. |
| Report excluded single-step states | **Partly addressed** | Page 247–249 gives the eight-event exclusion. The sixteen-event exclusion is omitted. |
| Qualify zero lost tracks | **Partly addressed** | Page 222, 253–254 gives root exclusions, exits and reentries. Energy attribution and the assertion about caps need correction. |
| Describe truth and scoring approximations | **Partly addressed** | Page 289–290 identifies the shared hash and missing endpoints. Physics 232–235 also shows that the secondary record lacks reconstructible ancestry. |
| Describe limitations of the step record | **Addressed** | Page 286–288 and 300–302 discuss missing fields, draw attribution and the engine identity check. |
| Repeat the batch sweep over fixed event partitions | **Partly addressed** | Job 35–39 implements partitions. The one-event sweep covers only eight events, and the RNG identities change with partitioning. |
| Relabel the design as the original plan | **Partly addressed** | Page 9–11 establishes the chronology and 279–291 expands deviations. The heading and present-tense claims at 117–178 still read as implemented behaviour. |

### Real-physics section

This is one of the strongest improvements.

| Previous recommendation | Status | Evidence |
|---|---|---|
| Separate charged-step and complete-shower milestones | **Addressed** | Page 293–327. |
| Reconstruct reference transport state | **Addressed** | Page 300–302. |
| Specify official charged physics coverage | **Partly addressed** | Page 303–304 includes the high-energy bremsstrahlung branch but does not explicitly require high-energy MSC, single scattering or secondary initialisation. |
| Conditional distributions, tolerances, power and unresolved bins | **Addressed** | Page 305–307. |
| RNG tails and independent streams | **Addressed** | Page 308–309. |
| Cost comparison on identical inputs | **Addressed** | Page 310. |
| Early charged-step rejection bounds | **Addressed** | Page 312–314. I obtain 14.317 and 7.387 ns. |
| Complete workload screen | **Addressed** | Page 320, 326–327. |
| Navigation, conservation and fallback | **Partly addressed** | Page 321 covers navigation, reentries and conservation. Field handling where required and fallback accounting remain implicit. |
| Production output | **Partly addressed** | Page 322 covers event-specific cells, timing, ancestry and endpoints. Ordered contributions and truth ownership should be explicit. |
| Full-event physics gate and independent validation | **Addressed** | Page 323, 326–327. Explicitly requiring paired events would strengthen it. |
| Performance acceptance | **Partly addressed** | Page 324 includes most requirements. Queue drain, utilisation, spills, measured scaling and predetermined memory/latency limits are missing. |
| Apply bands only to validated showers | **Addressed** | Page 326–327. |

## 2. Verification of job 63060859

### Run count and hardware

Two straightforward factual errors precede the numerical results.

- **Page 12 says 80 GB.** All 32 JSONs identify `NVIDIA A100-SXM4-40GB`. The [GPU inventory](https://github.com/murnanedaniel/Geant5/blob/f46b00c/results/gpu-ceiling-2026-12-11/replay_63060859/gpus.txt#L1-L4) confirms four 40 GB cards. The previous job used 80 GB cards.
- **Page 221 says 33 runs.** There are 32 JSONs and [32 successful status entries](https://github.com/murnanedaniel/Geant5/blob/f46b00c/results/gpu-ceiling-2026-12-11/replay_63060859/status.txt#L1-L32). The job script schedules 4 + 6 + 6 + 16 = 32 runs.

All 32 JSONs have equal minimum and maximum step totals over repetitions, zero `lost_all_repeats`, and zero final `capped`.

### Rates and node-ms

I reproduced all 32 rates from the step counts and median times to the precision of the stored JSONs. The following covers the individual configurations outside the partition sweep.

| Run | M steps/s/A100 | GPU-ms/event | Ideal ÷4 node-ms | At 3.839 M steps |
|---|---:|---:|---:|---:|
| Queue K4, 32 | 241.636 | 9.310 | 2.328 | 3.972 |
| Queue K4, 8 | 166.772 | 11.890 | 2.972 | 5.755 |
| Queue K1, 8 | 127.493 | 15.553 | 3.888 | 7.528 |
| Queue K16, 8 | 145.151 | 13.660 | 3.415 | 6.612 |
| Queue K4, sort 10, 8 | 166.112 | 11.937 | 2.984 | 5.778 |
| Queue K16, 32 | 173.313 | 12.980 | 3.245 | 5.538 |
| Warp, 8 | 18.208 | 108.899 | 27.225 | 52.713 |
| Warpfill, 8 | 2.780 | 713.238 | 178.309 | 345.244 |
| Single step, 8 | 529.845 | 5.745 | 1.436 | 1.811 |
| Single step, 16 | 527.748 | 5.607 | 1.402 | 1.819 |

The headline numerical values round correctly. Page 233's K1 rate is slightly high at the stated precision. Use 127.5 M/s or \(1.27\times10^8\), instead of \(1.28\times10^8\).

Sorting changes throughput by **−0.396%**, consistent with page 245–246.

The warpfill slowdown relative to warp is **6.55×**. I would report 6.5× on page 251.

For the [32-event K4 run](https://github.com/murnanedaniel/Geant5/blob/f46b00c/results/gpu-ceiling-2026-12-11/replay_63060859/queue_k4_e32.json#L20-L63), the four distinguishable times are:

| Interpretation | Time |
|---|---:|
| Measured one-GPU batch | 297.921 ms |
| Measured one-GPU approximate shower/event | 9.310 ms |
| Ideal four-GPU approximate shower/event | 2.328 node-ms |
| Counterfactual at the same 32 events' recorded step count | 3.639 node-ms |
| Counterfactual at the 256-event cost-map step count | 3.972 node-ms |

The last three are projections. The first projection assumes perfect four-GPU scaling. The other two additionally assume transferable step costs despite the failed workload check.

### Partition ranges

| Events/batch | Sets | M/s range | Median M/s | GPU-ms/event range | Ideal node-ms range |
|---|---:|---:|---:|---:|---:|
| 1 | 8 | 25.101–57.920 | 48.399 | 35.687–52.229 | 8.922–13.057 |
| 4 | 8 | 92.585–147.888 | 115.358 | 16.064–22.741 | 4.016–5.685 |
| 8 | 4 | 153.409–184.732 | 171.058 | 11.919–15.346 | 2.980–3.837 |
| 16 | 2 | 198.729–225.148 | 211.938 | 9.593–11.413 | 2.398–2.853 |
| 32 | 1 | 241.636 | 241.636 | 9.310 | 2.328 |

Page 228–232 is substantially correct, with three qualifications.

1. The lower time at eight events is **11.9**, not 12.0 ms.
2. The largest within-size rate ratio is **2.308×**, not 2×. It occurs in the one-event sweep.
3. The headline 166.772 M/s is the standalone first-eight-event run. The median of the four partitions is **171.058 M/s**, and their aggregate throughput is **171.170 M/s**.

The rate intervals are completely separated between adjacent batch sizes, even including the observed event-composition variation in the medians. That is useful evidence for the batching benefit.

### Workload check

I used the actual record totals and the 32-event K4 counters.

| Quantity | Record | Replay | Recomputed difference | Page |
|---|---:|---:|---:|---:|
| Steps/event | 3.51708 M | 2.24964 M | −36.04% | −36% |
| Charged steps/event | 2.41525 M | 1.49638 M | −38.04% | −38% |
| Photon steps/event | 1.10183 M | 0.75326 M | −31.64% | −32% |
| Charged/photon | 2.1920 | 1.9865 | −9.37% | −9% |
| Steps/root | 85.890 | 54.941 | −36.03% | −36% |
| Secondaries/step | 0.33071 | 0.38193 | +15.49% | +15% |
| Secondaries/event | 1.16313 M | 0.85919 M | −26.13% | −26% |
| Draws/step | 13.1044 | 8.1824 | −37.56% | −38% |
| Draws/event | 46.0893 M | 18.4074 M | −60.06% | −60% |
| Planes/photon step | 4.008 | 3.0264 | −24.49% | −24% |
| Sensitive deposit/event | 16.0843 GeV | 9.7268 GeV | −39.53% | −40% |

**All eleven published rows check out. Nine exceed 20%.**

The additional process figures check out too.

- Rayleigh — 150,941 / 71,988,429 = **0.2097%**.
- Conversion — 1,188,876 / 71,988,429 = **1.6515%**.

The ratio of replay to recorded draws per event is now **39.94%**, down from approximately 46% in the first replay. The corrected replay remains a poor workload match.

The assertion on page 218 that comparable rates changed by less than 10% also checks out. The largest change is +9.58% for the first single event. There are twelve comparable configurations, since the 32-event warpfill test was omitted from the rerun. The hardware change should be disclosed alongside this comparison.

## 3. Review of the code fixes

### High — Partitioning changes the random streams

[Replay 164–179, 195–202](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/replay.cu#L164-L202) and [Physics 82–84](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/physics.cuh#L82-L84).

The new `--skip` option skips files, but the file key still depends on the number of events already processed in the current invocation.

```cpp
const unsigned fileKey = hash3(unsigned(events), 77u, 1u);
```

Similarly, the root identity is assigned from the current invocation's `roots.size()`.

Both identities restart when a partition starts. Consequently, an event run with `--skip 16` receives different Philox streams from that same event inside the full 32-event batch.

The JSONs demonstrate the effect directly.

| Batch size | Recorded steps across 32 events | Accepted roots | Replay steps | Replay draws |
|---|---:|---:|---:|---:|
| 4 | 112,546,670 | 1,310,284 | 71,629,509 | 586,288,040 |
| 8 | 112,546,670 | 1,310,284 | 71,684,666 | 586,308,895 |
| 16 | 112,546,670 | 1,310,284 | 71,616,012 | 586,086,998 |
| 32 | 112,546,670 | 1,310,284 | 71,988,429 | 589,035,900 |

The 16-event partitions produce **372,417 fewer steps** than the full batch, a 0.517% difference.

This is too small to explain the broad throughput trend. It does prevent the experiment from isolating scheduling on identical stochastic showers.

**Fix:** derive the stream identity from a stable record/event identifier and the original track identifier, independent of partition boundaries, queue positions and batch-local root numbering. Require summed physics counters to agree across partitions.

The existing sweep can be published with this qualification. A controlled scheduling comparison requires a rerun.

### High — The boundary fix can now propagate a particle backwards in time

[Physics 165–182](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/physics.cuh#L165-L182), [332–357](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/physics.cuh#L332-L357), [397–400](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/physics.cuh#L397-L400).

The new `ddIn` correctly determines which internal slice boundary was reached.

The outer ECal boundary requires more work. The handoff to the HCal is selected using `ddIn > 0`, but the flight distance uses the scattered direction.

```cpp
const double ddn = t.u[0] * cs + t.u[1] * sn;
s = (h.start - (t.x[0] * cs + t.x[1] * sn)) / ddn;
...
t.t += s / kC;
```

An outward-arriving particle scattered inward has `ddIn > 0` and `ddn < 0`. The computed distance is negative.

Using the [actual barrel dimensions](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/tables.h#L99-L117), the ECal outer plane is at 1492.4 mm and HCal starts at 1600 mm. A scattered depth component of −0.5 gives a flight distance of **−215.2 mm** and a time increment of **−0.718 ns**.

A grazing direction can also produce an unbounded distance. The endcap calculation uses an absolute direction component and can propagate an inward-moving particle towards the wrong location.

This is a real defect in the revised path. The JSONs do not establish how often it occurred.

**Fix:** perform consistent relocation with the outgoing direction, reject negative or nonfinite travel distances, and handle a reversal at the outer boundary explicitly. Add internal-plane, barrel-handoff, endcap-handoff and grazing tests, including a monotonic-time invariant.

### Medium — The fluctuation is now sampled, but its claimed mean is approximate

[Physics 75–79, 315–327](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/physics.cuh#L315-L327).

The old cancellation has been removed. The analytic mean for the truncated \(1/E^2\) distribution is correct.

Remaining concerns:

- The `p3 > 16` branch replaces the transfer distribution with a Gaussian approximation having a fixed relative spread.
- The Poisson sampler itself uses a rounded Gaussian above mean 16.
- The final `fmin(t.e, ...)` truncates the distribution and biases its mean near stopping.
- The Gaussian factor can become negative. There is no explicit nonnegative lower bound on the final loss.

The last case should be guarded even if rare. More importantly, the comment that the mean is kept needs qualification.

I would describe this as a corrected, approximate fluctuation model pending validation. Page 218's unconditional “All are fixed” goes too far.

### Medium — Sibling duplication is fixed, stream uniqueness is unverified

[Physics 248–257](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/physics.cuh#L248-L257).

`nchild` is properly initialised on new tracks and incremented on the parent. The two annihilation photons now receive distinct keys for the same parent and counter.

The key remains a 32-bit hash within a root. Different branches can collide, and the implementation supplies no collision or correlation test. The comment that every child has its own stream is stronger than the demonstrated guarantee.

The immediate defect is corrected. The independent-stream acceptance requirement remains outstanding.

### Medium — Conversion threshold fixed, with a new counting convention

[Physics 436–439, 496–508](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/physics.cuh#L436-L508).

The post-interpolation threshold is correct. The common conversion code also avoids enqueueing a zero-energy positron.

However, the revised implementation directly deposits conversion products at or below 1 keV. A low-energy positron annihilates inline, without being represented as a positron secondary, stopped track or intermediate truth record.

The energy treatment is reasonable for this approximation. The resulting secondary multiplicity, stopping and ancestry counters have a different meaning. Document that difference, especially since secondary counts are part of the workload check.

The existing pair sampler also assigns the lower-energy member systematically to the electron and the higher-energy member to the positron. That pre-existing approximation deserves attention before any charge-resolved physics comparison.

### Medium — The production-cut issue remains

[Physics 363–365, 477](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/physics.cuh#L363-L365) and [tables.h 77–78](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/tables.h#L77-L78).

The Compton edit removes a redundant multiplication by zero. It leaves the numerical threshold unchanged.

The charged code still requires

```cpp
lim == kIoni && t.e > 2 * tb.cut_e[m]
```

for both species, although the tables use a maximum transfer of `e` for positrons and `0.5 * e` for electrons.

The cross section can therefore select an ionisation interaction that the subsequent positron sampling condition refuses to perform.

### Medium — Repetition accounting is incomplete

[Replay 219–226, 295–326](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/replay.cu#L219-L226).

The median-rate calculation is correct for these runs. It now uses the counters belonging to each repetition.

The remaining defects are specific:

- `rep()` discards the cap counter and all physics counters except the total number of steps.
- `capped`, `spills`, species counts, production counts and energy values describe the final repetition.
- The exit status still uses `lost`, instead of `lostAll` or an aggregate invariant failure.
- The code reports the minimum and maximum total steps without enforcing equality.

Equal total steps do not prove equal species counts or absence of caps in earlier repetitions.

Add per-repetition cap and invariant checks. Until then, page 221 should say that the final counters show zero caps and that all measured repetitions report zero queue losses.

### Scheduler discrepancies remain

The rerun confirms the following for identical eight-event inputs.

| Counter | Queue | Warp | Queue − warp |
|---|---:|---:|---:|
| Charged steps | 10,393,229 | 10,393,171 | +58 |
| Photon steps | 5,469,475 | 5,469,470 | +5 |
| Draws | 128,438,643 | 128,437,882 | +761 |
| Secondaries | 6,114,327 | 6,114,322 | +5 |
| Stopped | 2,217,827 | 2,217,824 | +3 |
| Late | 219 | 219 | 0 |

The different K values and sorting produce identical aggregate physics counters in the queue runs. Warp and warpfill agree with each other.

The remaining difference is negligible for the scheduling recommendation. Its cause should be investigated before claiming scheduler-independent physics.

## 4. Remaining incorrect or misleading statements

### 4.1 Four-GPU times are still called measured

**Page 21–23 and PR body 7–9.**

Page 291 explicitly confirms that no run used all four GPUs on one batch. Replay 322–323 calculates the four-GPU field by division.

Replace the headline labels with, for example:

| Configuration | Measured GPU-ms/event | Ideal four-GPU node-ms | Counterfactual at 3.84 M |
|---|---:|---:|---:|
| Queue, 32 | 9.31 | 2.33 | 3.97 |
| Queue, 8 | 11.89 | 2.97 | 5.76 |
| Warp, 8 | 108.90 | 27.22 | 52.71 |

The PR body needs the same correction. It currently provides less warning about these extrapolations than the page.

### 4.2 Celeritas still needs three corrections

**Page 20, 26, 77–88 and PR body 6.**

First, the 21 node-ms figure is the very-large-batch extrapolation of step iterations without hits. The measured 32-event iteration time was 28.4 node-ms, and the corresponding steady event loop was 38.9 node-ms. The [two-pass study, lines 312–324](https://github.com/murnanedaniel/Geant5/blob/f46b00c/docs/benchmarks/gpu_two_pass.md#L312-L324), makes this distinction.

Second, the equivalent throughput calculation requires the factor of four:

\[
\frac{3.839169\times10^6}{4(0.021)}
=45.70\times10^6\ \text{steps/s/A100}.
\]

Dividing by node time alone, as page 26 says, gives 182.8 M/s **per node**.

Third, the previous physics gate had 24 failures in the matched second-pass comparison and 16 failures in the complete two-pass comparison. See [two-pass lines 19–32](https://github.com/murnanedaniel/Geant5/blob/f46b00c/docs/benchmarks/gpu_two_pass.md#L19-L32).

I would label the entry “Celeritas 0.7.1, earlier transport configuration, no hits, large-batch extrapolation” and add the gate results.

Page 87 also needs correction. The [walk estimate](https://github.com/murnanedaniel/Geant5/blob/f46b00c/docs/benchmarks/gpu_two_pass.md#L121-L130) covers 4.49 M of 5.23 M photon boundary crossings. That is 48.3% of the 9.3 M device steps, so the assertion that most device steps are crossings removed by the walk is inaccurate.

### 4.3 Exit energy is conflated with all terminated energy

**Page 253–254.**

The calculation

\[
2{,}743{,}990 / 24{,}064{,}600 = 11.403\%
\]

is correct.

The numerator is `left_or_cut_MeV`. It includes energy associated with exits, time cuts and capped tracks. The [charged termination code](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/physics.cuh#L396-L411) and [photon termination code](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/gpu/ceiling/physics.cuh#L449-L455) share this accumulator.

The page cannot attribute the full 11.4% to the 352,016 exits.

There is also an approximately **8,510 MeV** residual between the reported initial energy including positron mass and deposited plus terminated energy. That is about 0.035% of initial energy. Escaping positron rest-mass accounting is one possible contribution. The current counters cannot establish the complete explanation.

### 4.4 The queue description is internally inconsistent

**Page 171–173, 228–235, 245–246.**

The implemented queue is double-buffered, particle-separated, array-of-structures, with up to K steps per track per kernel launch.

The host launches each queue iteration. K4 does not require a host launch for every step. Sorting is triggered every ten queue iterations for queues exceeding 1,024 entries, including iteration zero.

These details matter because queue traffic and launch overhead are central to this experiment.

### 4.5 The single-step headline still implies complete input coverage

**Page 24, 227, 247–249.**

| Events | Recorded states | Accepted states | Excluded |
|---|---:|---:|---:|
| 8 | 24,557,903 | 24,353,065 | 204,838 |
| 16 | 47,746,315 | 47,344,367 | 401,948 |

Use “one partial step per accepted recorded state” in both tables. State both exclusion counts and explicitly mention that the resulting track state and secondary kinematics are unconsumed.

### 4.6 The record and cost-map event sets overlap

**Page 60.**

The claim that the two step counts come from different events is imprecise.

The [record job](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/jobs/step_record_node.sh#L30-L35) and [cost-map job](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/jobs/step_record_node.sh#L64-L67) use the same golden input and base seed. The [worker layout](https://github.com/murnanedaniel/Geant5/blob/f46b00c/bench/bench.py#L455-L476) starts both at input event zero, with different worker partitioning and seeding.

The samples have different sizes and overlap in input events. They are not disjoint samples.

### 4.7 Some causal conclusions exceed the instrumentation

**Page 218–219, 239–241, 250–252.**

The revised fluctuation sampler provides a plausible explanation for the reduction in draws. Multiple physics changes occurred together, so the exact contribution was not isolated.

Similarly, a short live queue is a plausible explanation for poor single-event performance. Page 290 confirms that live-track counts were not collected. Queue depletion, occupancy, register pressure and launch overhead have not been separated experimentally.

Present these explanations as hypotheses.

### 4.8 The decision framework is now circular in places

**Page 296–327, 331–343, 350–353.**

The new acceptance section correctly says that bands apply only after a validated complete-shower run. The old outcome table still prescribes an exact electron experiment as the response to a second-band measurement.

Under the revised sequence, exact charged transport is already needed to reach that measurement.

I would label lines 331–335 as the original decision plan and give the current sequence explicitly:

1. Run the bounded charged experiment now.
2. Reject or revise the implementation if the charged cost alone fails the generous upper bound, after performance diagnostics.
3. Require a validated complete-shower measurement before assigning a throughput band.
4. Use the validated result to decide whether to pursue remaining transport and full-engine integration.

The current page also says both experiments operate on recorded roots. The first experiment needs conditional **charged pre-step states**, including descendants throughout the shower. Roots alone cannot supply the required distribution of charged transport histories.

### 4.9 The study still presents an optimistic proxy as an established ceiling

**Page 1–7 and PR body line 1.**

The kernels implement useful approximations, but the experiment has established neither a physical throughput ceiling nor a rigorous upper bound on alternative implementations.

The title can remain as the research question. The introduction should describe the result as an exploratory throughput measurement of two approximate implementations.

## 5. Publication recommendation

The revised page is substantially closer to publication. The most important conclusions are now defensible:

- The approximate queue reaches **241.6 M replay steps/s/A100** at 32 events.
- It outperforms the tested warp implementation by **9.16×** at eight events.
- Nine of eleven published workload quantities fail the screening criterion.
- The experiment supports one bounded charged-transport investigation.
- The kill decision remains open.

Before publication I would require the hardware and run-count corrections, removal of the measured four-GPU labels, qualification of the partition experiment, the remaining Celeritas corrections, and explicit disclosure of the unresolved boundary and validation issues.

I would repair the boundary handoff and partition-independent RNG identities before using a further rerun as controlled evidence. The existing rerun can still be published as an exploratory scheduler result with those limitations clearly stated. Full recalibration remains necessary before drawing conclusions about the throughput bands.

publish after changes
