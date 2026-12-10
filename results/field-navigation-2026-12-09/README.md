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
