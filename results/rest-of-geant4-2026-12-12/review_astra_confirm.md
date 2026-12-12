Confirmed [PR 138 at `38e942e`](https://github.com/murnanedaniel/Geant5/pull/138), read-only. Recomputed all 2,201,988 perf samples.

### 2. Added sections

- GPU budget, rates and Celeritas multiples — Applied.
- Albedo handback cost and complete-shower 5× target — Applied, including PR body.
- Perfect overlap rounding to 3.4× — Applied.
- O drift, plugin evidence, proposed test and removal of date ranking — Applied.

### 3. Unsupported claims

- Universal host floor — Applied.
- Seeds and check coverage — Applied. Open limits disclosed.
- Per-node drift and CFS input — Applied.
- Non-EM time, memory occupancy and 46.5 versus 44.4 attribution — Applied.
- Perf classification — **Partly applied.** `__do_dyncast` fixed. [Line<false>](https://github.com/murnanedaniel/Geant5/blob/38e942e/bench/plugin/src/Geant5ZeroField.h#L54) and [Rk4::one](https://github.com/murnanedaniel/Geant5/blob/38e942e/bench/plugin/src/Geant5ConstantField.h#L48) leave 3,182 field samples in stepping. Corrected totals remain **6.6 navigation, 2.0 stepping**.
- GPU handback qualification — Applied.

### New issues

- [GPU table](https://github.com/murnanedaniel/Geant5/blob/38e942e/docs/benchmarks/rest_of_geant4.md#L245-L255) retains the old four-column header above the new five-column header, breaking Markdown rendering.
- The 8.0 × 10⁷ rate is the previous **59.9-based** calculation. Calling it the rate of the 46.5 step ceiling is incorrect.

The handback blocker is resolved. Finish the perf correction and fix the GPU table and wording before publication. No new job needed.

Merge: no
