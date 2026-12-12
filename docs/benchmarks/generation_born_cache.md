# Event generation: a cache of repeated colour-linked Born calls

Screen B (`generation_colour_born.md`, PR 152) found that 45% of the calls of the colour-linked Born routines `SB_SF_kkk`
repeat the last call of the same routine with the same momenta, and that these calls give the same outputs whenever the
strong coupling is the same. In CPU time they are 1.2 node-ms per event. The coordinator approved building a cache
keyed on all inputs, on top of the Born copies, helicity reuse A and four helicities per call. The gate is bit-identical
results and a CPU-time saving of at least 1 node-ms per event, within 1 node-hour.

## Design

`bench/generation/bsf/cache_patch.py` changes `sborn_sf.f` of each subprocess. A routine `SB_SF_kkk` computes its two
outputs, `WGT_COL` and the split-order array `AMP_SPLIT_CNT`, from these inputs:
- the saved Born amplitudes `SAVEAMP` of the helicities that the filter `GOODHEL(:,NFKSPROCESS)` keeps,
- that filter,
- the factor `IDEN_VALUES(NFKSPROCESS)`,
- the split-order filter `KEEP_ORDER_CNT`,
- constants.

Its checks also read `P_BORN`, `SAVEMOM` and `CALCULATEDBORN`.

1. One snapshot per subprocess holds the shared inputs: `SAVEAMP` of the kept helicities, the filter, `IDEN` and
   `SAVEMOM` and `KEEP_ORDER_CNT`. Before every call the present values are compared with the snapshot bit for bit. If anything differs, the
   snapshot is replaced and its version number advances.
2. Each routine stores its outputs, the version at which they were computed and its `P_BORN`.
3. A call uses the stored outputs only if the version is the present one, `P_BORN` is the same bit for bit and
   `CALCULATEDBORN` is set. Otherwise it calls the routine and stores the outputs.

The strong coupling enters through `SAVEAMP`, so it needs no place of its own in the key. A call that is not a hit runs
the routine with its own checks of `CALCULATEDBORN` and `SAVEMOM`. A hit needs the same `SAVEMOM` and `P_BORN` as the
stored call, which passed those checks.

In shadow mode (`#bsfcacheshadow`) every hit also calls the routine, compares both outputs bit for bit, and gives back
the stored ones. `CPU_TIME` measures the cost of the cache (comparison and storing) and the time of the calls that a hit
would skip. The cache mode (`#bsfcache`) skips them.

## Prediction (written before the job)

Plan `bench/generation/bsf/bsf_cache.plan`: one node, the build without the cache and with it in shadow mode, 24 runs
of 500 events each with the same seeds.

- Hits: about 45% of the calls, as in the check of PR 152.
- Saving: the repeated calls were 1.2 node-ms per event in CPU time. The comparison with the snapshot reads about
  10,000 numbers per call in `P0_gg_ttxgg`, a few microseconds against about 100 microseconds per call, so it costs
  about 0.1 node-ms.

| Prediction | Low | Best guess | High |
|---|---|---|---|
| CPU-time saving, node-ms per event | 0.9 | 1.1 | 1.2 |
| Hits that differ from a new call | 0 | 0 | 0 |
| LHE files that differ from the build without the cache | 0 | 0 | 0 |

The gate at 1 node-ms is inside the range, so the cache may fail it.

## Result of the shadow run

Job 63082413, one node, 28 minutes, 0.46 node-hours. Both builds ran 24 runs of 500 events with the same seeds; all
runs succeeded. Counters: `results/generation-born-cache-2026-12-12/shadow/cache.txt` and `cache.json`
(`bsf/cache_analyse.py`).

| Shadow counters, all subprocesses | Value |
|---|---|
| Calls of `SB_SF_kkk` | 28,402,308 |
| Hits | 12,818,500 (45%) |
| Hits whose new call differs in either output | 0 |
| CPU time of the calls a hit skips | 1,332 s |
| CPU time of the cache (comparison and storing) | 283 s |
| CPU time of the processes with counter files | 17,321 s, 86% of the node CPU |

- The cache with all inputs in the key gave the same outputs as a new call in every hit, bit for bit.
- The 24 LHE files of the shadow build are identical to those of the build without the cache
  (`lhe_compare.txt`). In shadow mode the stored outputs are returned, so this checks the outputs that the cache
  would give.
- Saving: in cache mode a hit skips the call and keeps the cost of the cache. Without the cache the processes would use
  17,038 s (17,321 less the cost). The saving is the skipped time less the cost, 1,049 s. That is 6.2% of their CPU,
  or 1.14 node-ms per event of 18.5.
  Counted against the CPU of the whole node, with the 14% not covered by counter files taken as saving nothing, it is
  5.2%, 0.97 node-ms. The gate of 1 node-ms lies between the two.
- The cost of the cache is the comparison of the saved amplitudes `SAVEAMP` with the snapshot before every call: up to
  159 x 64 complex numbers in `P0_gg_ttxgg`. A version number advanced wherever `SAVEAMP` is written would replace that
  comparison by one integer, and remove most of the 283 s. That would put the saving near 7.5%, about 1.4 node-ms.
  This is not built.

| Prediction | Low | Best guess | High | Measured |
|---|---|---|---|---|
| CPU-time saving, node-ms per event | 0.9 | 1.1 | 1.2 | 0.97 to 1.14 |
| Hits that differ from a new call | 0 | 0 | 0 | 0 |
| LHE files that differ | 0 | 0 | 0 | 0 |

## Variant with a version number of the saved amplitudes

The coordinator counts the gate on the CPU of the whole node, so the cache above, at 0.97 node-ms, does not pass. The
variant replaces the comparison of `SAVEAMP` with a version number.

- `bench/generation/bsf/saveamp_version.py` finds every routine of every Fortran file of the process that declares
  `COMMON /TO_SAVEAMP/`, under any local name, and every statement in it that names the array. After each statement
  that assigns to it, it adds `G5SAV_VER = G5SAV_VER + 1`. It stops on any other use that could write: a `CALL` with
  the array as an argument, `DATA`, `EQUIVALENCE`, `READ`, or a form it does not know. The list of writes goes to
  `saveamp_writes.json` in the process.
- On the official process with the Born copies, helicity reuse A and four helicities per call, 470 files declare the
  block. It found 4 write statements in each of the 28 `born.f`: the zeroing in `SBORN_SPLITORDERS`, the copy from
  the Born cache in `SBORN_SPLITORDERS`, and the two stores of amplitudes in `BORN`. The other files only read it.
- `cache_patch.py` modes `vcache` and `vshadow` key on that number in place of the comparison of `SAVEAMP`. The rest
  of the key is unchanged.

Plan `bench/generation/bsf/bsf_cachev.plan`: the variant in shadow mode, 24 runs of 500 events with the seeds of job
63082413. The LHE files are compared with those of the build without the cache from that job.

### Prediction (written before the job)

| Prediction | Low | Best guess | High |
|---|---|---|---|
| CPU time of the cache, s (283 before) | 10 | 30 | 80 |
| Net saving, share of the node CPU | 5.9% | 6.5% | 6.8% |
| Net saving, node-ms per event of 18.5 | 1.05 | 1.2 | 1.25 |
| Hits that differ, LHE files that differ | 0 | 0 | 0 |

### Result of the version-number variant

Job 63083372, one node, 14 minutes, 0.23 node-hours. All 24 runs succeeded, and their LHE files are identical to those
of the build without the cache in job 63082413 (`vshadow/lhe_compare.txt`).

No process reached the 500 hits after which it writes its counter file, so the run gives no measured hit rate, only
that no process had 500 hits, against 45% of the calls in the first shadow run. The likely reason is in the design. The repeats that the first cache found come
mostly from another FKS configuration, and between two such calls `SBORN_SPLITORDERS` rewrites `SAVEAMP`: it zeroes the
array and recomputes it, or copies it back from the Born cache, with the same values. Each write advances the version,
so the key differs although the inputs are the same. The comparison of the contents in the first cache is what let
those calls hit.

### Second variant: the version advances only when the contents change

`saveamp_version.py --end` (modes `ecache` and `eshadow` of `cache_patch.py`) keeps the check of every write by script.
It requires every write to lie in `SBORN_SPLITORDERS` or `BORN` of `born.f`, and `BORN` to be called only from
`SBORN_SPLITORDERS`; on this process both hold. It then calls `G5SAV_CHK` before each exit of `SBORN_SPLITORDERS`, 56 in
28 files. `G5SAV_CHK` compares `SAVEAMP` with its copy from the last check, bit for bit, and advances the version only
if they differ. The colour-linked routines read `SAVEAMP` only between calls of `SBORN_SPLITORDERS`, so the version
describes the contents they read.

The comparison now runs once per Born call instead of once per colour-linked call. Its cost depends on how many Born
calls there are per colour-linked call, which no job has counted.

| Prediction (written before the job) | Low | Best guess | High |
|---|---|---|---|
| Hits, share of the calls | 44% | 45% | 46% |
| CPU time of the cache, s (283 in the first run) | 30 | 120 | 300 |
| Net saving, node-ms per event, share of node CPU | 0.75 | 1.1 | 1.25 |
| Hits that differ, LHE files that differ | 0 | 0 | 0 |

### Result of the second variant

Job 63083843 (shared with the Born screen, `generation_born_screen.md`), 24 runs of 500 events. All runs succeeded, and
the 24 LHE files are identical to those of the build without the cache in job 63082413
(`results/generation-born-screen-2026-12-12/lhe_compare.txt`).

Again no process reached 500 hits, so again the run gives no measured hit rate. `G5SAV_CHK` compares the whole array,
all 64 helicity columns. Two possible reasons, which no job has checked. First, `SBORN_SPLITORDERS` zeroes all columns and then fills only
those of the helicities that the filter of the current FKS configuration keeps. So the columns outside the filter differ
between FKS configurations, while the columns the colour-linked routines read are the same. The first cache compared
only the columns kept by the filter of the reader, which is why it found its hits. Second, a column can change and come
back to the same values between two colour-linked calls (A, then B, then A). The version advances twice, while the
first cache compares the contents and finds a hit.

### Third variant: one version per helicity column

`saveamp_version.py --end --cols` (modes `ccache` and `cshadow` of `cache_patch.py`) keeps the script check of every
write and the 56 calls of `G5SAV_CHK` at the exits of `SBORN_SPLITORDERS`. `G5SAV_CHK` now goes column by column: a
column that differs from its copy, bit for bit, gets the next value of a counter as its own version. `G5C_LOOK` compares
the versions of the columns kept by the present helicity filter with those of the snapshot, together with the rest of
the key as before (filter, `IDEN`, `KEEP_ORDER_CNT`, `SAVEMOM`, `P_BORN`, `CALCULATEDBORN`). Columns outside the filter
no longer matter. A column that goes from A to B and back to A between two calls still misses, where the first cache
hits.

The check still compares every column of `SAVEAMP` once per Born call, 159 x 64 complex numbers in `P0_gg_ttxgg`, so
its cost moves from the colour-linked calls to the Born calls rather than going away. In `cshadow` mode it times itself.
The counter files of the cache are now written every 2000 calls (before: every 500 hits) and at once after a differing
hit, so a run with few hits still gives a hit rate. Each counter file also carries the check time of its process at the
same moment, so saving and cost cover the same part of the process; the last calls after the last write are in neither.
A process that never reaches 2000 calls writes `g5savc_<pid>_log.txt` every 1000 checks instead, and its check time
counts as cost with no saving (`bsf/cache_analyse.py`).

The shadow run uses the build it would join in the paired official run: Born copies, A, four helicities per call in the
real emission, and the Born screen in vector mode (`bsf/bsf_cachec.plan`, 24 runs of 500 events, seeds of job 63082413,
LHE files compared with its `ref24_n0`). The net saving is converted to node-ms per event as before, against the CPU of
the whole node without the cache.

| Prediction (written before the job) | Low | Best guess | High |
|---|---|---|---|
| Hits, share of the calls | 15% | 35% | 45% |
| CPU time of the column check, s | 100 | 250 | 500 |
| CPU time of the rest of the cache, s (283 in the first run) | 40 | 80 | 150 |
| Net saving, node-ms per event | -0.2 | 0.65 | 1.1 |
| Hits that differ, LHE files that differ | 0 | 0 | 0 |

The low end, all low cases together, is a net loss. The best guess misses the gate of 1 node-ms. The run is the last one of the cache budget (0.3 node-hours, about 1.3 in
all).

### Result of the third variant

Job 63085151 ran on one node for 0.24 node-hours. An earlier submission, 63084885, used 10 s: it skipped both steps
because their allowances exceeded its time limit. All 24 runs succeeded, and their LHE files are identical to those
of the build without the cache in job 63082413 (`cshadow2/lhe_compare.txt`). Counters: `cshadow2/cache.txt`.

| Shadow counters, all subprocesses | Value |
|---|---|
| Calls of `SB_SF_kkk` | 27,356,000 |
| Hits | 0 |
| Checks of `SAVEAMP` (Born calls) | 26,259,517 |
| CPU time of the column check | 248 s |
| CPU time of the rest of the cache | 79 s |
| Net saving | -327 s, about -0.3 node-ms per event |

- No call hit. In every process the version of the snapshot advanced once per round of colour-linked calls, so each
  round found a new state. In `P0_gg_ttxgg` there are about 15 Born calls per round, which fits the second reason
  above: between two rounds `SBORN_SPLITORDERS` runs at other momenta and rewrites the columns, which later return to
  the same values. The content compare of the first cache finds those hits; a version cannot. No job has checked this
  directly.
- The column check costs about 250 s for no saving. The node CPU of the pack is also 971 s above that of the same
  build without the cache in job 63083843, on another node, so the measured cost may be an underestimate.
- The prediction (best guess 35% hits, 0.65 node-ms) was wrong on the hits; the cost was within its range.

The variant fails the gate and does not join the official run. Of the three keys, only the content compare finds the
repeats, and its cost leaves 0.97 node-ms on node CPU. The cache budget is spent (about 1.2 node-hours).
