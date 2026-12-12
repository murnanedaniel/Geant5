## 1. Second-review dispositions

| Point | Status |
|---|---|
| Hardware and run count | Applied |
| Rates, rounding and partition ranges | Partly applied |
| Partition-independent RNG | Applied — exact aggregate agreement for 4–32 events |
| Boundary handoff | Partly applied — guard fixed, regression tests absent |
| Fluctuation model | Partly applied — guarded and qualified, unvalidated |
| Sibling RNG independence | Partly applied — duplication fixed, independence unverified |
| Conversion counting and charge asymmetry | Applied |
| Positron ionisation threshold | Applied |
| Repetition accounting | Partly applied — energy counters excluded |
| Scheduler discrepancies | Partly applied — disclosed, unexplained |
| Four-GPU projections | Applied |
| Celeritas comparison and gate failures | Applied |
| Exit-energy attribution | Applied |
| Queue implementation description | Applied |
| Single-step coverage and exclusions | Applied |
| Record/cost-map overlap | Applied |
| Causal qualifications | Applied |
| Decision sequence and charged inputs | Applied |
| Exploratory framing | Applied |
| Process-frequency comparison | Partly applied |
| Truth-record limitations | Partly applied |
| Real-physics acceptance requirements | Applied |

## 2. Unsupported statements at `7f45379`

- **Page and PR — “every physics counter” agrees across repetitions.** The comparison stops before `cSpills`, excluding `cEdep` and `cEout`. Energy equality was never checked.
- **Page — comparable rates moved less than 10% across three replays.** The first single event increased from 52.857 to 60.617 M/s (+14.7%). One four-event partition increased 29.0% between the last two jobs.
- **Page and PR — partition agreement without qualification.** Only sizes 4, 8 and 16 cover all 32 events. Singletons cover eight. Aggregate equality also does not establish individual shower identity.
- **Page — all 68 excluded roots were outside the stacks.** The counter also includes nonpositive-energy roots.
- **Page — all remaining recorded secondaries were dropped when made.** The recorded difference exceeds the logged drop count by 1,649.

The exploratory conclusion is sound. Correct the factual overclaims before publication. No further benchmark rerun is necessary for that purpose.

Merge: no
