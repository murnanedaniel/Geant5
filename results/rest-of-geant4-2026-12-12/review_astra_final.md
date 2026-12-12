Reviewed [PR 138 at `66af3f9`](https://github.com/murnanedaniel/Geant5/pull/138), read-only. I recomputed the timings, both compressed cost maps and all 2,201,988 perf samples.

## 1. Previous review

| Point | Status |
|---|---|
| 59.9 saving and 2.3 residual | Applied |
| O drift and prediction range | Partly applied — per-node percentages differ |
| Calorimeter non-EM label | Partly applied — old label remains in Method |
| Node memory versus worker RSS | Applied |
| Steady-loop idle-time denominator | Applied |
| 46.5 whole-node versus 44.4 event-work attribution | Not applied |
| Outside-EM steps versus time | Applied |
| Leakage hypothesis, ancestry and differing builds/seeds | Applied |
| Profiler bookkeeping confound and removal of 6.9 attribution | Applied |
| Independent output-work evidence | Applied |
| Full cost-map and threaded slab-walk evidence | Applied |
| Over-stopping limitation | Applied |
| Threaded bank counters and independent stop-location validation | Not applied |
| All-worker plate gate, per-worker and library checks | Not applied |
| Preserve original perf grouping and add corrected grouping | Applied |
| Correct perf misclassifications and inspect largest symbols | Partly applied |
| Net saving versus transferable work | Applied |
| Faithful handoff requirements | Applied |
| CPU/GPU host core-count difference | Applied |
| Conditional GPU gains | Applied |
| Plugin hypothesis explicitly untested | Applied |

## 2. Added sections

**GPU kill line.** The revised budget is 11.972 ms. Recomputed rates in \(10^7\) steps/s/A100 are:

| GPU work | H = 0 | H = 2 | H = 4 |
|---|---:|---:|---:|
| 3.839 M steps | 8.02 | 9.62 | 12.04 |
| 4.193 M steps | 8.76 | 10.51 | 13.15 |

Close to the published values. The Celeritas multiples check out.

**One material inconsistency.** Returning albedo adds approximately 5.30 host node-ms. The first row therefore achieves only **3.47×** on the complete shower work under sequential accounting. A genuine 5× requires deducting that cost from the budget, giving rates of **14.38, 20.53 and 35.88** in the same units. The PR body omits this qualification entirely.

The perfectly overlapped gain is 3.3506×, rounding to 3.4× using unrounded measurements.

**O drift.** Mean +2.064%, node 0 +1.987%, node 1 +2.142%. The 549 changed lines in PR 132 and 482 warnings check out. The four substantive warnings concern two functions. The plugin hypothesis and proposed paired test are appropriately sized. The ranking of date effects is unsupported.

## 3. Remaining unsupported claims

- [Opening](https://github.com/murnanedaniel/Geant5/blob/66af3f9/docs/benchmarks/rest_of_geant4.md#L3-L6) — X establishes a universal host floor.
- [Method and checks](https://github.com/murnanedaniel/Geant5/blob/66af3f9/docs/benchmarks/rest_of_geant4.md#L26-L57) — every process uses seed 3001 (actually 3001–3016), and every stated check covers every pool.
- [Drift](https://github.com/murnanedaniel/Geant5/blob/66af3f9/docs/benchmarks/rest_of_geant4.md#L119-L130) and PR body — both nodes were 2.1% high. Input is on `/global/cfs`, undermining the local-I/O argument.
- [Attribution](https://github.com/murnanedaniel/Geant5/blob/66af3f9/docs/benchmarks/rest_of_geant4.md#L150-L175) — unchanged non-EM time, measured reduction in memory traffic, and 46.5 as isolated step time. Calorimeter non-EM CPU time fell 2.8%. Memory occupancy was measured.
- [Perf](https://github.com/murnanedaniel/Geant5/blob/66af3f9/docs/benchmarks/rest_of_geant4.md#L182-L211) — `accurateLoop` was already navigation. `constantChord`, `shortChord`, `ZeroDriver` and related field routines remain in stepping. Moving those 31,634 samples gives **6.6 navigation and 2.0 stepping**, versus 6.2 and 2.4. Another 8,192 `__do_dyncast` samples remain in allocator/libc.
- [GPU section](https://github.com/murnanedaniel/Geant5/blob/66af3f9/docs/benchmarks/rest_of_geant4.md#L224-L260) and PR body — the handback row satisfies the stated complete-shower 5× target.

The benchmark itself remains credible. Fix the handback accounting and remaining perf attribution before publication. Neither requires another job.

Merge: no
