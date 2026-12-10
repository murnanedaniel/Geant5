# Field and navigation results, 2026-12-09

- `62934587/paired_pgo_vs_nullfield.json`, `62936337/paired_pgo_vs_nullfield.json`: the null field
  on the profile-guided build, 32 paired one-thread workers with 8 golden events each. The log of
  every null-field worker states that the null field was set.
- `62934587/gate_plain_build_not_nullfield.*`: **not a test of the null field.** The option did not
  reach the container (`G5_STEERING_ARGS` was missing from the list in `stack/run_in_image.sh`), so
  all 8 runs are the plain profile-guided build against the reference. It shows how far the chain
  after Geant4 moves the 66 quantities when the simulated hits are the same: 14 are unresolved at 0.1%.
- Job 62936337 was cancelled for the same fault. 30 of the 32 workers of its helix arm had aborted
  (GeomNav0003), so no helix timing from that job is kept.
- `62940065/`: null field against null field with the uniform-field helix in the tracker, profile-guided
  build, 32 paired one-thread workers with 8 golden events each. Both changes are stated in the log of every
  worker that used them. No physics gate of the helix has been run.
- `62938086/`: gate of the null field on the profile-guided build, 8 runs, 10,240 events, without the 25 ns window:
  0 fail, 2 pass, 64 unresolved at 0.1%. All 32 threads of every run stated the null field, and
  `hits_differ.json` counts the events whose simulated quantities differ from the stock reference.
- `62943520/`: the production stack (pgo-tlsp-name-tbbmalloc) with the 25.5 ns track limit: as is (0), with the null
  field (1), with the null field and the helix (2). 32 paired one-thread workers with 8 golden events each, all
  options stated in every log.
- `62938086/check_outputs.json`: bench/gate/check_outputs.py without its test of window.json, which this gate did not
  have: passed, 160 tables of two samples read in full.
- `62943494/`: node test of the gate with the 25 ns window, null field on the production stack, 6 runs.
- `62946725/`: null field on the slab walk without a time limit, long run: 16 x 16 threads, 1,024 events per process,
  start-up included, one pool after the other on one node. 140.0 node-ms per event with the walk, 121.6 with the walk
  and the null field. The null field was stated by 0 and 256 of 256 threads. One pool per arm.
- `event-order/`: batch 2 of the null-field gate (runs 1024 to 1034, 7,680 events) with the events sorted by event
  number before digitisation (`readout_window --event-order`, commit 8c776b9). Jobs 62948919 and 62948920, two attempts:
  the content of all 60 parquet tables and of every event collection agrees; the time stamps and the run and
  configuration metadata differ (`compare_a1_a2.json`). Job 62948921: the sorted stock reference; on run 1024 sorting
  changes no event (`same_events.json`), and one pass equals two (`one_pass.json`).
  Gain for the gate: none. 22 means have 2 se below 0.1% at 102,400 events with and without sorting. The estimate of
  `order_gain.py`, 23 of 58 with a clear gain for the particle-flow energy, was wrong: 20 of 7,680 events carry most of
  that variance, and the sorted samples have such events too. The two gate files are for this comparison only, not a verdict.
- `gate-null-80/`: the planned gate of the null field, 80 runs, 102,400 paired events, 25 ns window with the keep rule.
  Candidate: production stack, 25.5 ns limit, null field. Reference: stock Geant4 (summaries of job 62936784).
  0 fail, 21 pass, 45 unresolved at 0.1% (`gate.txt`). Batches: 62943494 (b00), 62945134 (b01, b03 to b13) and 62946672
  (b02r). The first attempt at batch 2 was rejected by a check that was too strict, and its repeat is used; the simulated
  quantities of the two are equal in every event. `options_active_*.json`: the option in all threads of all 80 runs.
  `null_against_limit_only`: a later, secondary comparison with the limit-only sample of job 62936784, not a verdict.
  `options_active_b02_first_attempt.json`: the check that rejected the first attempt at batch 2 under the old rule (no late hit at all).
  `b02_against_b02r.json`: both attempts event by event, all 7,680 equal in the simulated quantities.
  `null_field_lines_80_runs.json`: the "set" lines of every envelope in the stored logs of all 80 runs, made after the gate.
- `pflow-diagnostic/`: made after the result of the gate, changes no verdict (`bench/pflow_outliers.py`, its cut and its share of events
  committed before it was run). `events_80_runs.json`: contribution of the 267 event pairs with the largest difference.
  `objects_8_runs.json`: the shifts with and without charged objects above the cut of 0.10, on the 8 runs of job 62938086 (job 62952001, `pflow_objects.sh`).
  `flags_80_runs.json`: which fit quantities mark the charged objects far above the true momentum, 80 stock runs (`charged.py` in job 62951512, `flags.py` in job 62953775).
- `62952741/`: this branch merged with main (`5ec001a`) against main (`1e24ac2`), null field off in both. Both plugins compiled in the image.
  256 golden events, bit-identical with the options of the full stack and without options. Then the new code alone: null field with the zero-field
  driver, and the helix on top of the null field, 32 events each. The helix covers 94 subtrees and refuses 20 that share volumes with the region
  outside. The timings of jobs 62940065 and 62943520 were made before that correction, with 114 subtrees and none refused.
