# PR 138 review

**The 25.5 node-ms measurement is credible. The attribution of the saving, the perf breakdown and the GPU conclusion need changes before publication.**

I reviewed the [PR](https://github.com/murnanedaniel/Geant5/pull/138) read-only, including the raw compressed cost maps, perf report, worker logs and the additional GPU projection in commit `dc18d87`. I also verified that the prediction predates the job.

## 1. Recomputed results

The headline timing table checks out. Using `1000 × outer_wall_s / total_events` and the steady rates from the pool JSONs gives the following.

| Node-ms/event | Node 0 | Node 1 | Mean |
|---|---:|---:|---:|
| O, outer | 85.261 | 85.390 | 85.326 |
| X, outer | 25.350 | 25.582 | 25.466 |
| X, steady | 22.994 | 23.245 | 23.120 |
| O − X | 59.911 | 59.809 | **59.860** |
| X, outer minus steady | 2.357 | 2.336 | **2.346** |

X saves **70.15%** of outer time.

Two rounding corrections are needed. O − X rounds to **59.9**, and the outer-minus-steady residual rounds to **2.3**. The page subtracts already-rounded means. O is 2.06% above 83.6, with node 1 slightly outside the stated range.

I independently aggregated both [official](https://github.com/murnanedaniel/Geant5/blob/750cf68a7ab063f2e7c9fce67610d83c7c25d75f/results/gpu-ceiling-2026-12-11/record_63045412/costmap.json.gz) and [X](https://github.com/murnanedaniel/Geant5/blob/1661e5cb6f765fa6c281bcfa885193476261bdd8/results/rest-of-geant4-2026-12-12/node1/costmap.json.gz) cost maps.

| Part | Official s/event | X s/event | X share | X node-ms |
|---|---:|---:|---:|---:|
| Calorimeter non-EM | 2.3573 | 2.2919 | 64.991% | 15.026 |
| Outside EM | 1.4861 | 0.7183 | 20.369% | 4.709 |
| Outside other | 0.3533 | 0.3541 | 10.042% | 2.322 |
| Outside stepping | 1.1799 | 0.1621 | 4.597% | 1.063 |
| Calorimeter EM | 6.7406 | 0 | 0% | 0 |

All published cost-map rows reproduce at the displayed precision.

Three qualifications matter.

- The 15.0 row includes muons, neutrinos and other non-EM particles. Label it **calorimeter non-EM**, predominantly hadronic.
- The 75-to-38 GB result is summed worker RSS. Actual peak node-used memory averaged **169.9 to 72.4 GB**.
- Steady loop time includes some thread idle time. The original [drop-profile accounting](https://github.com/murnanedaniel/Geant5/blob/1661e5cb6f765fa6c281bcfa885193476261bdd8/bench/jobs/retrain_summary.py) separates that idle time. The prediction and measured breakdown therefore use slightly different denominators.

The 46.5 figure is also a whole-node attribution, `83.6 × 55.63%`. Applying the share to the prediction's event work gives **44.4**.

## 2. Why the prediction missed

**The outside-EM explanation is plausible and well supported directionally. The outside-stepping explanation is substantially overstated.**

The complete cost maps give:

| Observable | Official | X | Reduction |
|---|---:|---:|---:|
| Outside EM steps/event | 532,923 | 179,029 | **66.4%** |
| Outside EM CPU s/event | 1.486 | 0.718 | **51.7%** |
| Calorimeter non-EM steps/event | 347,470 | 347,490 | effectively zero |
| Outside non-EM steps/event | 78,121 | 78,182 | effectively zero |
| Outside-stepping residual s/event | 1.180 | 0.162 | 86.3% |

The PR body's claim that half the outside EM **steps** disappear is incorrect. Half the time disappears, and two-thirds of the steps disappear.

The spatial evidence supports shower leakage. For example, EM steps in the muon endcap fall from 44.16 million to 2.00 million across the profiled events. Tracker and world counts also fall. Particle ancestry remains unmeasured. The two cost maps additionally use different seeds and DD4hep prefixes.

### The largest attribution problem

The [step profiler](https://github.com/murnanedaniel/Geant5/blob/1661e5cb6f765fa6c281bcfa885193476261bdd8/bench/plugin/src/Geant5BenchPlugin.cpp#L12-L20) explicitly excludes its own bookkeeping from the intervals charged to steps. That bookkeeping enters the event-cycle-minus-stepping residual.

| CPU s/event | Official | X |
|---|---:|---:|
| Reported outside-stepping residual | 1.180 | 0.162 |
| Profiled minus plain event CPU | 1.056 | 0.148 |
| Between-event time in plain workers | 0.252 | 0.041 |

The measured profiler overhead falls by **0.908 s/event**, comparable to the entire **1.018 s/event** fall in the residual. Direct subtraction would also be unreliable because profiling changes execution costs.

There is independent evidence of real output savings. The threaded logs show approximately 241,029 → 16,718 contributions per event, 37,294 → 12,899 cells, and 4.965 → 1.058 MB of output.

That supports a substantial reduction in event work. It does **not** establish that 6.9 node-ms of hits, contributions and truth work disappeared or would transfer to a GPU. Remove that numerical attribution or measure it independently.

## 3. Can X be trusted?

**Yes, as a stopped-transport benchmark, with a remaining specificity gap.**

I verified the committed logs individually. All 32 X processes and 16 P processes have the six-region resolution, expected drop limits, appropriate Geant4 and DD4hep paths, and successful completion. The plugin hashes match across nodes.

The evidence is stronger than the four explicit gate checks suggest. The complete X cost map contains **zero calorimeter EM steps across all 256 profiled events**, alongside 88,957,347 calorimeter non-EM steps. Every threaded X and P process also reports zero gamma slab walks.

The [gate](https://github.com/murnanedaniel/Geant5/blob/1661e5cb6f765fa6c281bcfa885193476261bdd8/bench/gate/em_stop_plates.py) correctly guards against an empty profile and unrecognised absorber classes.

Remaining weaknesses in [rest_node.sh](https://github.com/murnanedaniel/Geant5/blob/1661e5cb6f765fa6c281bcfa885193476261bdd8/bench/jobs/rest_node.sh#L43-L57) are worth fixing.

- **Over-stopping can pass.** Killing additional outside EM particles would satisfy the zero-inside requirement. Region resolution establishes that names exist, without establishing that every stop occurred at the intended boundary.
- Threaded runs lack bank summaries. A process-wide resolution message does not independently validate every action or thread.
- C checks four profiled workers and accepts as few as one. It also bypasses the general pool log checks.
- Several checks count matching lines across files rather than validating each worker separately. The library check tests only the Geant4 path.

I would add end-of-run bank counters for born, entered and found-inside particles in threaded runs, validate the stop location independently, and run the plate gate over all 64 profiled workers.

The stable non-EM counts and surviving outside EM population make a gross accidental speedup unlikely. I would retain the timing result.

## 4. Perf grouping

I reapplied the ordered patterns to the [raw perf report](https://github.com/murnanedaniel/Geant5/blob/1661e5cb6f765fa6c281bcfa885193476261bdd8/results/rest-of-geant4-2026-12-12/node0/perf_flat.tsv.gz). All **2,201,988 samples** reproduce.

| Group | Recomputed share | Node-ms |
|---|---:|---:|
| Hadronic physics | 32.373% | 7.485 |
| Navigation | 26.232% | 6.065 |
| Stepping and tracking | 16.555% | 3.827 |
| Electromagnetic physics | 8.538% | 1.974 |
| Math library | 4.148% | 0.959 |
| Allocator and libc | 3.405% | 0.787 |
| Random numbers | 2.874% | 0.664 |
| Scoring | 0.740% | 0.171 |
| Truth | 0.581% | 0.134 |
| Output | 0.311% | 0.072 |
| Unassigned | 4.242% | 0.981 |

The arithmetic is sound. **The classification has material errors.**

Actual examples from this run:

| Symbol | Samples | Assigned | Appropriate group |
|---|---:|---|---|
| `Rk4::rhs` | 50,027 | Stepping | Field propagation |
| `G4UrbanFluctuation::SampleGlandz` | 18,442 | Stepping | EM physics |
| `Geant4Output2EDM4hep::saveCollection` | 632 | Scoring | Output |
| `Geant4Output2EDM4hep::saveParticles` | 454 | Truth | Output |
| `__dynamic_cast` | 18,289 | Allocator/libc | C++ runtime |

The first example alone changes navigation from **26.23% to 28.50%, or 6.06 to 6.59 node-ms**. Its implementation is explicitly in [Geant5ConstantField.h](https://github.com/murnanedaniel/Geant5/blob/1661e5cb6f765fa6c281bcfa885193476261bdd8/bench/plugin/src/Geant5ConstantField.h#L23-L56).

The main problem is matching the complete demangled signature, including argument types, combined with broad library fallbacks. Generic Lorentz-vector operations also receive a stepping attribution without caller evidence. Bank routines land in EM physics.

The 4.2% unassigned share measures coverage, not accuracy. Preserve the preregistered split, add a corrected split with explicit symbol overrides and a shared-utilities category, and inspect the largest assigned symbols in each group.

## 5. GPU transport conclusion

The strategic conclusion is justified. **Calorimeter EM offload alone looks insufficient for an 8 node-ms target.** The experiment supports prioritising calorimeter non-EM transport as well.

The stronger claims need qualification.

- X measures a destructive removal of shower transport with no replay or bank writing. A faithful handoff must account for returning particles, hits, truth associations, output, synchronization and any other shower descendants.
- O − X is the net saving of this intervention. It includes changes in memory pressure, profiler-independent event work and scheduling. It cannot all be treated as transferable GPU work.
- The measured CPU node has 128 physical cores. The proposed four-A100 node has 64, as the [GPU step ceiling](https://github.com/murnanedaniel/Geant5/blob/750cf68a7ab063f2e7c9fce67610d83c7c25d75f/docs/benchmarks/gpu_step_ceiling.md) acknowledges. Carrying 25.5 unchanged onto that host requires an explicit assumption.

The new GPU rate table is arithmetically consistent with its assumed 11.96 ms budget. For 3.84 million steps and four GPUs, I obtain 8.03, 9.64 and 12.06 × 10⁷ steps/s/A100 for handover costs of 0, 2 and 4 ms. The corresponding 2.3× sequential and 3.3× perfectly overlapped gains are illustrative scenarios. The evidence does not establish them as achievable gains.

One further detail on the O drift hypothesis added in `dc18d87` — 478 of the 482 profile warnings concern changed source locations. Four report counter or control-flow mismatches. The plugin explanation should remain explicitly untested.

## Recommendation

Keep the measurement and failed prediction. Correct the arithmetic and labels, disclose the profiler-overhead confound, repair the significant perf misclassifications, and present the GPU numbers as conditional scenarios. The existing data are sufficient for a useful publication with those changes.

publish after changes
