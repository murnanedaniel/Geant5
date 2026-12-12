# Review of PR 129 — GPU throughput ceiling

**The experiment justifies one bounded exact-electron experiment. It does not establish that the GPU approach has passed the kill rule.** The measured scheduling performance is encouraging, the workload validation failed, and the Celeritas comparison substantially overstates the evidence for feasibility.

I checked the [PR at `dfa3932`](https://github.com/murnanedaniel/Geant5/pull/129), including the compressed cost map, record summary, worker logs, all 13 replay JSONs, CUDA sources and earlier two-pass results. This was a read-only review. I did not rerun the CUDA benchmark.

## 1. Arithmetic

### Kill line

The twelve calorimeter EM rows sum to **982,827,340 steps and 1,725.5969 CPU-seconds**.

| Quantity | Recomputed | Page |
|---|---:|---:|
| All steps/event | 4.797683 M | 4.80 M |
| Calorimeter EM steps/event | 3.839169 M | 3.84 M |
| Share of steps | 80.021% | — |
| Share of stepping time | 61.629% | 61.6% |
| Share of event CPU time | **56.815%** | 55.6% |
| Share of event-cycle CPU time | **55.628%** | — |
| EM cost using 83.6 node-ms | 46.505 ms | 46.5 ms |
| Budget at 5× | 9.301 ms | 9.3 ms |
| Required per node | 412.77 M/s | 410 M/s |
| Required per A100 | **103.19 M/s** | 103 M/s |
| Effective time per step | 9.691 ns | — |

The proposed kill line is arithmetically correct **using the event-cycle denominator**. The page needs three corrections.

- **Rename the 55.6% row.** It is 1,725.5969 / 3,102.01. The event CPU denominator of 3,037.213 gives 56.8%.
- **Remove “87.0 (83.6 without it)”.** The [cost-map implementation](https://github.com/murnanedaniel/Geant5/blob/dfa3932/bench/bench.py#L546-L579) runs 64 profiled and 64 plain workers together. The 86.95 ms is their combined steady rate, over 512 event executions. The actual paired profiler overhead is 1.0978×. The 83.6 figure comes from separate production-length jobs.
- **Call 46.5 ms an attribution estimate.** The [drop profile](https://github.com/murnanedaniel/Geant5/blob/dfa3932/docs/benchmarks/drop_profile.md#L47-L66) gives 79.85 ms of event-loop work and 83.6 ms of total node time. Applying the measured cycle share to the work alone gives 44.42 ms, an 8.88 ms budget and **108.04 M/s/A100**. I would retain 103.19 M/s as the stated task threshold and show 108 M/s as the work-only sensitivity.

The ±5 percentage-point sensitivity gives 94.68–113.38 M/s. The original 97 M/s estimate also checks out.

The remaining CPU cost under the page's attribution is **37.1 ms**, rather than 39 ms.

### Replay rates and node-ms

I reproduced all 13 reported rates from `(steps_e + steps_gamma) / ms_median`. The following separates the two different time calculations.

| Run | M steps/s/A100 | Replay ms/event ÷ 4 | Projected node-ms at 3.839 M |
|---|---:|---:|---:|
| Queue K4, 1 event | 52.86 | 14.48 | 18.16 |
| Queue K4, 4 events | 115.15 | 4.61 | 8.34 |
| Queue K4, 8 events | 166.16 | 2.98 | 5.78 |
| Queue K4, 32 events | 242.16 | 2.30 | **3.96** |
| Queue K1, 8 events | 134.82 | 3.68 | 7.12 |
| Queue K16, 8 events | 136.17 | 3.64 | 7.05 |
| Queue K4, sort 10, 8 events | 166.89 | 2.97 | 5.75 |
| Queue K16, 32 events | 167.46 | 3.33 | 5.73 |
| Warp, 8 events | 18.71 | 26.51 | 51.30 |
| Warpfill, 8 events | 2.82 | 176.02 | 340.64 |
| Warpfill, 32 events | 5.10 | 109.28 | 188.03 |
| Single step, 8 events | 533.77 | 1.43 | 1.80 |
| Single step, 16 events | 531.42 | 1.39 | 1.81 |

The page's headline replay numbers are correctly rounded. **Neither time column is a measured four-GPU production time.** The last column additionally assumes equivalent step costs despite the failed workload check.

For the 32-event queue, the distinction is particularly important:

- Measured batch time is 294.839 ms on one A100.
- Measured approximate shower time is 9.214 GPU-ms/event.
- Ideal four-GPU approximate shower time is 2.303 node-ms/event.
- Scaling to the same 32 events' recorded step count gives 3.631 node-ms/event.
- Scaling to the separate 256-event profile gives 3.963 node-ms/event.

That last operation is precisely a linear workload extrapolation. The design explicitly prohibited it following a failed check. Keep the calculation as a clearly labelled counterfactual.

### Workload check

Using exact totals from `logs_rec.txt`, the record summary and `queue_k4_e32.json`:

| Quantity | Record | Replay | Difference |
|---|---:|---:|---:|
| Steps/event | 3.5171 M | 2.2312 M | **−36.6%** |
| Charged steps/event | 2.4153 M | 1.4819 M | **−38.6%** |
| Photon steps/event | 1.1018 M | 0.7493 M | **−32.0%** |
| Charged/photon ratio | 2.192 | 1.978 | −9.8% |
| Steps/root | 85.89 | 54.49 | **−36.6%** |
| Secondaries/step | 0.3307 | 0.3822 | +15.6% |
| Secondaries/event | 1.1631 M | 0.8528 M | **−26.7%** |
| Draws/step | 13.1044 | 9.4771 | **−27.7%** |
| Draws/event | 46.089 M | 21.146 M | **−54.1%** |
| Planes/photon step | 4.008 | 3.012 | **−24.8%** |
| Sensitive deposit/event | 16.084 GeV | 9.789 GeV | **−39.1%** |

The five published rows are correct. Round the draw deficit to 28%.

**Add the omitted rows.** In particular, the charged/photon ratio obscures large deficits in both populations. Planes traversed were explicitly part of the acceptance criterion, and that check fails too.

Process frequencies also warrant publication. Rayleigh accounts for 1.24% of recorded steps against 0.212% of replay steps. Conversion accounts for 0.92% against 1.65%. The charged-process counters need a common classification before comparison because the replay separates range and step-function limits from ionisation.

The recorded particle counts, root counts, quantiles, event range and bitwise comparison otherwise check out.

## 2. Go or stop

The 32-event rate is 2.347× the kill line. That is a ratio between the measured surrogate rate and the required official-equivalent rate. Its interpretation depends entirely on workload fidelity.

The replay generates only 46% of the recorded random draws per event. It also omits substantial geometry, tracking and output work. There is no measurement establishing how much these omissions cost together, or how they affect register pressure, occupancy and queue depletion.

I would replace the outcome paragraph with:

> The approximate queue replay reaches 242 M replay steps/s/A100 at 32 events and 166 M at eight. It fails the workload criterion and was not recalibrated. The kill decision therefore remains open. The result justifies one bounded experiment with exact charged transport on the recorded shower population. We defer a full-engine decision and the separate hadronic GPU experiment until a representative shower measurement passes the workload check. We discontinue the tested warp implementation because it is 8.9 times slower than the queue at eight events.

That is the right size of commitment.

**Dropping design 2 is reasonable as a resource decision.** The implementation tested is particularly unfavourable to it, however. Its entire 1,024-track stack per warp is in global memory, with only the top index in shared memory. The small-group and shared-stack designs were never tested. The median history length alone cannot establish lane utilisation.

Also change the claim that spills are processed one at a time. [The code](https://github.com/murnanedaniel/Geant5/blob/dfa3932/bench/gpu/ceiling/replay.cu#L260-L280) appends them individually using atomics and processes the overflow list in another parallel launch. The 32-event warpfill run reports two launches. The cause of its extreme slowdown remains unmeasured.

Finally, 8 node-ms for EM alone requires **120 M/s/A100**. Even a valid pass at 103 M/s fails the whole-event target with everything else free. At 200 M/s the EM budget is 4.80 ms, leaving 3.20 ms.

## 3. Celeritas comparison

**This is the most misleading part of the page.** Remove the 8.7 ms headline entry and the claim that Celeritas meets items 1–4 by construction.

The [two-pass study](https://github.com/murnanedaniel/Geant5/blob/dfa3932/docs/benchmarks/gpu_two_pass.md#L312-L349) reports a different unit of work.

| Celeritas measurement | Native device rate | Node-ms/event | Rate expressed using 3.839 M official steps/event |
|---|---:|---:|---:|
| Eight-event kernel timing, 164 GPU-ms | 56.7 M/s | 41.0 | 23.4 M/s |
| 32-event step iterations, no hits | 81.9 M/s | 28.4 | 33.8 M/s |
| Very-large-batch extrapolation, no hits | 110.7 M/s | 21.0 | 45.7 M/s |

The last column is an equivalent-rate convention for comparing event costs. The earlier bank, drop settings and transport configuration still differ.

The page calculates 8.7 ms by applying the native Celeritas rate to 3.84 M steps, effectively granting it the elimination of millions of steps without measuring the replacement work. The earlier study estimates **4.49 M** of the 5.23 M photon boundary crossings as eligible for its proposed walk.

There is a second problem. The [earlier physics gate](https://github.com/murnanedaniel/Geant5/blob/dfa3932/docs/benchmarks/gpu_two_pass.md#L19-L32) found:

- GPU versus Geant4 on the same second-pass records — 24 failures, 26 unresolved, 16 passes.
- Complete GPU two-pass route versus ordinary Geant4 — 16 failures, 49 unresolved, one pass.

Those results directly contradict the claim of established equivalence. Matching Geant4's random-draw counts is also unverified.

Delete the claims that Celeritas is in the second band and that a factor of 2.2 measures the available specialisation margin. Retain Celeritas as an engineering reference with its native event cost and limitations.

## 4. Replay-code findings that affect the result

These deserve explicit treatment beyond the existing list of approximations.

| Priority | Finding | Concrete change |
|---|---|---|
| High | [Secondary RNG keys](https://github.com/murnanedaniel/Geant5/blob/dfa3932/bench/gpu/ceiling/physics.cuh#L247-L256) depend on parent key, parent counter and PDG. Both annihilation photons receive identical keys, roots and initial counters. | Include a unique child ordinal in the stream identity. Test sibling stream independence and rerun. |
| High | [Charged fluctuations](https://github.com/murnanedaniel/Geant5/blob/dfa3932/bench/gpu/ceiling/physics.cuh#L307-L319) multiply `loss` by `eloss / max(loss, 1e-12)`. For ordinary positive values the sampled fluctuation cancels algebraically. | Use a properly normalised fluctuation model. Validate the loss distribution and its tails. |
| High | [Boundary crossing](https://github.com/murnanedaniel/Geant5/blob/dfa3932/bench/gpu/ceiling/physics.cuh#L328-L389) selects the boundary using the incident direction, scatters the particle, then determines the next slice from the changed direction. A reversal can select the wrong slice. | Preserve the incident crossing orientation and relocate consistently after scattering. Test grazing and reversing tracks. |
| High | [Pair conversion](https://github.com/murnanedaniel/Geant5/blob/dfa3932/bench/gpu/ceiling/physics.cuh#L426-L487) interpolates a positive cross section below \(2m_e\), between the table points near 1 and 1.3895 MeV. It can enqueue a zero-energy positron. The queue skips it while the warp calls `stepCharged` on it. | Enforce physical thresholds after interpolation and handle at-rest positrons consistently in both schedulers. |
| High | [Single-step replay](https://github.com/murnanedaniel/Geant5/blob/dfa3932/bench/gpu/ceiling/replay.cu#L174-L185) zero-initialises interaction lengths and MSC history. `rinit` remains zero on ordinary non-first steps. `PushNull` discards descendants and the final track state is unused. | Describe this as a partial-state microbenchmark. Restore history and consume final states and secondary kinematics through a validated output buffer. |
| Medium | The Compton secondary threshold is written as `tb.cut_e[m] * 0.0 + 1e-4`. The charged ionisation condition applies the electron threshold to positrons too. | Implement the intended process-specific cuts and report secondary spectra and accepted/drop counts. |
| Medium | [Timing collection](https://github.com/murnanedaniel/Geant5/blob/dfa3932/bench/gpu/ceiling/replay.cu#L284-L310) divides the final repetition's counters by the median repetition's time. Earlier losses and caps are overwritten on reset. | Capture counters and time per repetition, check invariants and report the median of individual rates. |

The queue and warp already disagree slightly on identical eight-event inputs: 10,404,453 versus 10,404,471 charged steps, and 212 versus 240 late tracks. These differences are negligible for the scheduler ranking but deserve investigation before claiming scheduler-independent physics.

### Additional reporting corrections

- **The winning queue is unsorted within particle type.** `sort_every=0`. It is a double-buffered array-of-structures queue with host-controlled launches. The material/energy sorting test improves the median by 0.44%, within the observed variation.
- **Single-step replay skips states.** It excludes 204,838 of 24,557,903 inputs at eight events and 401,948 of 47,746,315 at sixteen. These include nonpositive-energy and unplaceable states. The reported 530 M/s is for accepted states.
- **Zero lost tracks is a limited invariant.** The 32-event shower run excludes 68 roots, terminates 344,203 stack exits and reports 2.91 million MeV left or cut, about 12.1% of initial energy. The record contains 374,396 reentries. `reentries_skipped=0` counts duplicate kind-2 entries, while kind-4 reentries are ignored separately.
- **Truth and scoring are traffic approximations.** The cell accumulator uses a 24-bit hash shared across events. Truth contains a partial secondary record, with no track-end records or complete reconstructible ancestry. The sensitive-energy sum remains useful for workload validation.
- **The record is less complete than the design section states.** [Geant5StepRecord.cpp](https://github.com/murnanedaniel/Geant5/blob/dfa3932/bench/plugin/src/Geant5StepRecord.cpp#L49-L65) has no independent walk record, secondary drop flag, separate true/geometrical path fields or transport history. Draw counts are differences between stepping-action calls. The identity job compares engine counts, without checking final engine state.
- **Batch size and event composition change together.** The 1-, 4-, 8- and 32-event queues transport 3.061, 2.122, 1.984 and 2.231 M replay steps/event respectively. Repeat the batch sweep over partitions of the same 32 events before attributing the entire gain to queue occupancy.

I would also relabel the design section as the original plan and expand the deviations section accordingly.

## 5. What a real-physics run has to show

The existing five items are sensible objectives. They are insufficient as an acceptance test.

I would replace them with two explicitly separate milestones.

### A. Bounded exact charged-step experiment

1. **Reference state.** Record or reconstruct the material-cut couple, physical placement, safety, previous step, residual interaction lengths, MSC state, boundary status and true/geometrical path. Include stopping and at-rest positrons.
2. **Physics coverage.** Implement the official charged models, including the high-energy branch, discrete processes, production cuts, absorber drop, time limits, secondary initialisation and relocation.
3. **Conditional equivalence.** Compare process selection, path length, loss, angular and lateral distributions, secondary multiplicities and spectra, stopping and annihilation by particle, material, energy and boundary proximity. Predeclare tolerances, minimum statistics and treatment of unresolved bins.
4. **RNG workload.** Compare means and quantiles, including the recorded 99th and 99.9th percentiles. Require independent streams. Identical mean draw counts alone cannot demonstrate equivalent physics.
5. **Cost.** Report exact charged-step time and the additional time over the corresponding approximate implementation on identical inputs.

There are 2.599 M charged steps/event in the cost map. Even granting free photon transport and all other work, the 9.301 ms budget permits **14.32 ns per charged step**. The 200 M/s milestone permits **7.39 ns** under the same generous assumption. These are useful early rejection bounds for the charged experiment, subject to implementation diagnostics.

The charged experiment can reveal an unaffordable component. It cannot decide the full-shower throughput band by itself.

### B. Complete shower acceptance

| Requirement | Acceptance evidence |
|---|---|
| Workload fidelity | Every prespecified workload quantity within 20%, including separate charged/photon counts, process shares, walk lengths, secondaries, RNG tails, sensitive contributions and live-population distributions. Recalibrate or reject on failure. |
| Geometry and conservation | Real navigation and field where required, explicit exit/reentry and fallback handling, accounted energy including rest masses, zero unexplained losses or caps. |
| Output | Correct event-specific cell IDs, timed ordered contributions, ancestry, endpoints, truth ownership and the official readout window. |
| Physics | Paired full-event comparison under the [project's physics gate](https://github.com/murnanedaniel/Geant5/blob/dfa3932/docs/benchmarks/physics_gate.md#L104-L133), with power and unresolved quantities reported. Separate calibration and validation samples. |
| Performance | Repeated warm measurements across fixed event sets, kernel-only and output-inclusive times, measured four-GPU scaling, peak memory, latency, queue drain, utilisation and spills. |
| Decision | Apply the 103.19 and 200 M/s bands only to validated complete showers. Specify the production batch and memory/latency limits before timing. |

The 20% workload tolerance is a screening criterion. The project's much tighter physics gate remains essential.

## Publication recommendation

The study is valuable as an exploratory scheduler benchmark. Its strongest result is that the approximate particle-separated queue reaches 242 M steps/s/A100 and substantially outperforms the tested warp implementation. Its most important negative result is that the surrogate fails the workload check in several independent ways.

I would publish those findings now after correcting the page and PR summary, explicitly leaving the kill decision open. A corrected, recalibrated replay is required to restore a claim about the throughput ceiling or the decision bands.

publish after changes
