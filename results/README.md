# Results

Result files of the benchmark suite, one directory per measurement campaign and, inside it, one per Slurm job.
Every JSON file names the job, the git commit, the image digest and the host. `bench/report.py` turns a campaign
into the tables and plots under `docs/benchmarks/`.

## baseline-2026-12-08

The as-shipped baseline of the golden unit (deliverable D0.1), discussed in `docs/benchmarks/baseline.md`.

| Job | QOS, nodes | Content |
|---|---|---|
| 62875347 | interactive, 4 | throughput repeats, another seed, pinned run, thread scaling, memory, packing, single thread, cost map, reproducibility, single particles, geantinos, output sizes, fingerprints, gate samples |
| 62875653 | debug, 2 | cross-check on the input and layout of the imported ledger row |
| 62876004 | debug, 1 | `perf` profile, Geant4 and DD4hep from source with bit-identity checks |
| 62876519 | interactive, 2 | event generation, one long run of the production layout |

Large files are compressed. `plugin_files.tar.gz` holds the per-worker files of the benchmark plugin, which
`bench/report.py` reads for the tail-free rates and the event-time fits; unpack it next to the JSON files.
`equivalence_seed1001_vs_seed2002.*` in job 62875347 was recomputed from the two gate samples after the
equivalence tool gained primary quantities and a multiplicity correction (commit history of `bench/gate`).

To regenerate the tables and plots:

```bash
cd results/baseline-2026-12-08
for j in 62875347; do (cd $j && tar xzf plugin_files.tar.gz && gunzip -k *.json.gz); done
stack/run_in_image.sh python3 bench/report.py 62875347 62875653 62876004 62876519 --out /tmp/report
```

Two caveats on provenance. The benchmark plugin binary used in job 62875347 was built one commit before the two
time-stamp fields for `perf` were added to its source; nothing else differs. The pinned run of that
job started after `bench/bench.py` gained the `long_run` fields, while the job recorded its starting commit.

Units: result fields named `..._mb` and `..._gb` hold MiB and GiB.

## telemetry-2026-12-08

Call tree, step phases, hardware counters, scaling and allocations of the golden unit, discussed in
`docs/benchmarks/telemetry.md`. `telemetry.json` (schema `geant5-telemetry/1`, `bench/telemetry/schema.json`) is
assembled from the job directories with `bench/telemetry/assemble.py`.

| Job | QOS, nodes | Content |
|---|---|---|
| 62882401 | interactive, 3 | frame-pointer builds and their bit-identity checks, call graphs with and without the step context, `perf stat` and sampled counters, allocation counts, full-node counters |
| 62908145 | debug, 1 | step profile of all 1,024 golden events (64 workers x 16 events, and the same without the profiler); `crosstable-62908145/` holds the cost map, and the subdetector x particle x process table made from the plugin files by `bench/telemetry/crosstable.py` |
| 62882069 | interactive, 2 | single particles without and with the step profiler (its golden-unit runs failed: input directory not mounted) |

`perf.data`, the symbol trees, the step context logs and the allocation dumps are not kept here (about 2 GB); they
are on the scratch file system of the job. The call trees were recomputed from them after the phase and component
rules were refined (twice, the second time after review of PR 24). `stacks.folded.gz` are folded stacks for any flame graph tool.

## chain-2026-12-08

The stages after Geant4 (WP3), discussed in `docs/benchmarks/chain.md`. All jobs ran in the debug QOS.

| Job | Nodes | Content |
|---|---|---|
| 62883037 | 4 | the golden unit for the chain: stock Geant4, one quarter of the golden inputs per node, outputs kept |
| 62883038 | 4 | merge of the golden unit into 16 runs (`golden_sha256.txt`); tracking reference, repeat, scratch, 32 runs per node (without the cache mount) |
| 62886018 | 4 | Pandora reference (two halves), repeat, no merge; tables reference and on the unmerged slices; packaging (without the cache mount) |
| 62887094 | 4 | tracking packing: 32 runs x 16 threads on scratch, 32 x 4, 48 x 4, 64 x 2 (incomplete, `digi_c64t2_reconstructed.json`) |
| 62889165 | 4 | packaging with the cache mount, one container per node; Pandora 16 runs x 8 slices without merge, slices on CFS; two tracking pools and part of a tables pool were killed (see chain.md) |
| 62889990 | 4 | tracking reference with the cache mount, 64 runs x 4 threads; tables 32 and 48 runs per node |
| 62891067 | 4 | packaging of 32 runs; Pandora 16 x 8 without merge on scratch; tables on the 8-slice Pandora outputs, on CFS and on scratch; 64 x 4 tracking on scratch |
| 62892009 | 4 | tables 48 runs per node and packaging, both on scratch; fingerprints of two tracking pools on CFS (did not finish in the time limit) |

`<role>.json` is the stage result of `bench/chain/stage.py` (per-unit records and a node time series inside),
`cfg_<role>.yaml` the stage config it ran, `fp_<role>.json.gz` the content fingerprints of its outputs
(`bench/chain/fingerprint.py`), `cmp_*.json` the comparisons. The packaging results count 17,000 events for 17
chunks; the last chunk holds 384, and `bench/chain/chain_report.py` recomputes the per-event figures over 16,384.
## generation-2026-12-08

Event generation of the golden unit inside the pinned image, many runs per node (issue #14), discussed in
`docs/benchmarks/generation_packed.md`.

| Job | QOS, nodes | Content |
|---|---|---|
| 62882327 | debug, 1 | smoke test of the process in `sw:pr-9` and of the levers |
| 62883241 | interactive, 4 | one lever per node: Release 1 procedure in the image, 16 runs per node, the same with `nevt_job = 50`, the same with 4,375 events per run; a packing-density probe |

The `git_commit` field of the 62883241 files names commits from before a rebase: `59e2f9b` is now `202a3e5` and
`de90906` is now `7a83866`. `bench/generation/` and `bench/jobs/generation_job.sh` are identical between each
pair; the rest of the difference is main, merged in by the rebase.

Per node: the result file (`<label>.json`), and in `<label>/` the node samples, the per-run result files and cards
(`runs.tar.gz`) and the MadGraph log of the first run. `physics/` holds the comparison with Release 1 per layout (`compare_pack16x16_nevt50.json`, `compare_pack16x16.json`,
`compare_ev4375.json`; `compare_ev17500.json` pools three layouts that share seeds and is kept only as a record) and the per-run
FxFx cross-sections and merging survivals of the Release 1 production job 43808127. The HepMC output itself (about
40 kB per event) stays on `$PSCRATCH`.

## generation-followups-2026-12-09

Follow-ups of the packed generation (issue #14) and the pairing questions of issue #39, discussed in
`docs/benchmarks/generation_packed.md`, section "Follow-ups".

| Job | QOS, nodes | Content |
|---|---|---|
| 62908295 | debug, 1 | smoke test of the follow-up job: one timing pair of 500 events, one pack of 4 runs |
| 62910565 | interactive, 4 | the ledger layout on four nodes at once; three layouts at 7,000 events per run; the Release 1 process and the image process on one node with the time per task; split against unsplit with the same 16 seeds |

`build_comparison/` holds the build options and process cards of the two processes, the options MadGraph writes in
`sw:pr-9` with and without `output_dependencies = external`, and the time per task of the two grid steps.
`62910565/pair_match/` holds the parton-level event matching per seed and the gate result of split against
unsplit. The channel logs of the timing pair (15 MB), the LHE files and the HepMC output stay on disk outside the
repository.

## generation-born-2026-12-10

Copying repeated Born matrix elements, discussed in `docs/benchmarks/generation_born.md`.

| Job | QOS, nodes | Content |
|---|---|---|
| 62961166 | debug, 1 | `pairs_62961166.txt`: pairs of single channel jobs and grid steps with (b) and without (a) the patch, with checksums and the CPU per task |
| 62965404 | interactive, 2 | `-O3` against the same with the patch on one node, the patch at `-O3` against the patch with `-march=znver3` without fused multiply-add on the other. Ended early to free the slot, after four complete packs |
| 62969557 | regular, 2 | the same two comparisons with the packs in another order |
| 62988746 | regular, 1 | `fdtest_62988746/`: one pack of 24 runs for 18 minutes with the scripts of the failed job 62971776, open files of the container file system every 10 s |
| 62992446 | regular, 2 | 24 runs per node: `-march=znver3` without fused multiply-add, with and without the patch, opposite order on the two nodes |

`login_two_patch_versions.txt` compares the patch before and after the stored couplings were set to zero at the start. `login_channels.txt` is from a login node, with the number of Born calls and of copies. `id_*.json` is the comparison record by record, `split_*.json` the node-time split,
and `task_timers.json` MadGraph's own timers.

## generation-profile-2026-12-10

Where the CPU of event generation goes, and two changes that keep the parton events we compared, discussed in `docs/benchmarks/generation_profile.md`.

| Job | QOS, nodes | Content |
|---|---|---|
| 62950091 | interactive, 2 | profile of `-O3` and `-O3 -march=znver3` on one node; the build without fused multiply-add next to the one with it on the other |
| 62960686 | interactive, 2 | `-O3`, the build without fused multiply-add, and the same with 24 runs per node, with the same seeds within a node and other seeds on the second |

`prof_*` are the sample counts per function, their groups (`bench/generation/gen_profile_groups.py`) and the pack results. The counts hold no
sampling period, so shares between programs are wrong in them (see the page). `task_timers_62945517.json` has MadGraph's own timers of job 62945517
(`bench/generation/gen_task_timers.py`). `split_*.json` is the node-time split, `identical*.json` the comparison record by record
(`bench/generation/gen_identical.py`), and `generation_phase.json` the CPU of the channel jobs. The shower of all runs of `o3_n1` failed, so
that file has no events. `shower_failure/` has the evidence for the cause: the shower times of that pack, the downloads of the PDF set in all packs
(`bench/generation/gen_pdf_downloads.py`), and two sweeps of the reproduction in the image with its scripts.

## generation-o3-2026-12-10

Compiler options of the Ninja process, discussed in `docs/benchmarks/generation_packed.md`, section "Compiler options".

| Job | QOS, nodes | Content |
|---|---|---|
| 62945517 | interactive, 3 | the default build, `-O3` and `-O3 -march=znver3` on every node with the same seeds |

`62945517/` holds the result file and the node-time split of every pack, and the events compared run by run
(`events_paired.json`). `gate_gen_*_rule0007.json` are the gate results of the 48 runs of each build,
`cross_section_pooled.json` the cross-section of all image runs, and `false_rejection.json` the rate at which the rule of
decision 0007 rejects a good build.

## generation-ninja-2026-12-09

The golden process rebuilt in the image with the Ninja loop library, discussed in `docs/benchmarks/generation_packed.md`,
section "The process rebuilt with Ninja".

| Job | QOS, nodes | Content |
|---|---|---|
| 62917694 | interactive, 1 | MadGraph writes the process, compilation |
| 62917708 | regular, 1 | grid run, failed after 2 min (IREGI not in the new container) |
| 62918896 | regular, 1 | grid run, 498 channels, 11 h 27 min |
| 62931213, 62932304, 62932659 | debug, 1 | smoke tests of the measurement scripts; the last one did not start its container |
| 62941020 | interactive, 4 | Ninja against the present process in the ledger layout, with the processes changing nodes; three chunk sizes; single runs of both processes and of COLLIER |

`build/` holds the process card, the link line, the stage times and the time per task of the grid steps. `node_split/`
holds the node time by part for the nodes of jobs 62883241, 62910565 and 62941020. `62941020/match/` holds the
parton-level event matching. `62941020/cpu_by_seed.json` holds the CPU of the paired seeds. `gate_gen_ninja16x16_nevt50_rule0007.json` is the gate
result of the ledger row. `gate_gen_ninja_both_sizes_rule0007.json` adds the runs of 7,000 events, and
`gate_first_call_wrong_xs_input.json` is the first call, with a wrong cross-section input. Job 62941020 also timed
compiler options, which are not part of this study. Process tarball, channel logs, LHE and HepMC files stay outside the repository.

## physics-gate-2026-12-08

The reference sample of the physics gate and its first uses (`docs/benchmarks/physics_gate.md`).

| Job | QOS, nodes | Content |
|---|---|---|
| 62908101 | interactive, 4 | Geant4 for the 80 reference runs, 102,400 events |
| 62910945 | interactive, 4 | chain, stopped after a minute (seed replay of the v23 config) |
| 62911058 | debug, 8 | tracking, Pandora, tables and summaries of the 80 runs |
| 62911514 | debug, 1 | the tables of run 1040 again |

`reference_runs.txt` and `input_SHA256SUMS` name the generator files, `reference_g4_runs.json` the seed, host and
times of every Geant4 run, `chain_62911058/` the stage records per node. `reference_means.json` and
`power_replicas.json` hold the means and what the sample resolves.

| File | Content |
|---|---|
| `gate_gen_*.json` | the generation layouts of job 62883241 against Release 1, 0.1% rule |
| `gate_gen_*_rule0007.json` | the same under the rule of decision 0007 |
| `gate_stock_dd4hep_golden1024.json` | the stock DD4hep replicas against the reference |
| `gate_chain_determinism_golden1024.json` | the chain run twice on one Geant4 file: identical |

The gate files were written again on 2026-12-09 with the tool as it is after the review of the pull request:
events named by generator file and position, declared coverage, a fixed list of quantities, interval verdicts.
No new jobs were needed. The per-event summary and the full outputs are not in the repository, and the full
outputs are not kept (addendum to decision 0005).

## exact-2026-12-08

WP2 exact speedups (`docs/benchmarks/exact_*.md`), from `bench/jobs/exact_job.sh`. Each job directory has one
subdirectory per candidate patch. The jobs ran at the commits tagged `exact-<job id>`.

| Job | QOS, nodes | Content |
|---|---|---|
| 62884802 | debug, 3 | builds, one-thread gate (256 events); its paired timing is confounded by pinning (see the pages) |
| 62885738 | debug, 3 | builds, one-thread gate repeated, paired timing with interleaved pools |
| 62888074 | interactive, 4 | long runs (16 x 8, 1,024 events per worker) of the stock image build and the first version of each candidate; allocation counts |
| 62892183 | debug, 3 | threaded gate (16 x 8) on DD4hep with the per-event seeding patch |
| 62906408 | interactive, 4 | the patches after review: one-thread gate with paired timing, threaded gate; its cross-section patch had two wrong names in its allow-list and is not used |
| 62907968 | debug, 2 | suspend test of the truth handler, present patch and first version; candidate fingerprints made after the time limit (`digest_note.txt`) |
| 62907997 | interactive, 4 | long runs of the stock image build and each patch after review; gate and paired timing of the cross-section patch with the allow-list by name; allocation counts |
| 62909064 | debug, 1 | threaded gate of the cross-section patch with the allow-list by name |
| 62910750 | debug, 1 | one-thread gate and paired timing of the cross-section patch with the allow-list by exact type (the present patch) |
| 62910923 | debug, 1 | threaded gate of the present cross-section patch |
| 62911001 | interactive, 2 | long runs of the stock image build and the present cross-section patch |
| 62916679 | debug, 1 | the three patches together: threaded gate (16 x 8) on the seeding patch |
| 62916680 | interactive, 2 | the three patches together: one-thread gate, paired timing, long run, allocation count; long run of the stock image build |
| 62917637 | debug, 2 | the three patches together: one-thread gate with the suspend test; memory check of four builds on one node (control, truth handler, truth handler without the adopt change, the three patches) |

`plugin_files.tar.gz` holds the per-worker files of the benchmark plugin; `bench/paired_timing.py` reads them.

## build-level-2026-12-09

Build-level candidates on the combined exact build (`docs/benchmarks/build_level.md`), from
`bench/jobs/buildopt_role.sh`. One directory per job, one `build-<variants>` directory per node, with the gate
pools, fingerprints, comparisons and paired timings of the variants named in it.

| Job | QOS, nodes | Content |
|---|---|---|
| 62921184 | debug, 2 | screen and one-thread gate: LTO, link options, LTO with link options, TBB allocator; the LTO node reached the time limit after its fingerprints |
| 62922401 | debug, 3 | one-thread and threaded gate of link options and LTO with link options; instrumented build and training run for the profile; first TLS build (failed in the DD4hep configure) |
| 62922672 | debug, 2 | profile-guided build, both gates; TLS `initial-exec` with and without preloading |
| 62922744 | debug, 1 | stock image build against the same under the TBB allocator, with the order-insensitive comparison |
| 62923165 | debug, 1 | BOLT base build, failed (too many open files at 256 build jobs) |
| 62923237 | interactive, 4 | long runs: stock, combined, LTO with link options, profile-guided |
| 62923253 | debug, 2 | BOLT on LTO with link options: instrumented run and rewrite; TLS preloaded, both gates |
| 62923594 | debug, 2 | BOLT, both gates (the second node did not start: log file name too long) |
| 62923936 | debug, 1 | BOLT on the profile-guided build: instrumented run and rewrite |
| 62924166 | debug, 2 | profile-guided with BOLT and with TLS preloaded, both gates |
| 62924497 | debug, 1 | `-march=znver3` with and without FMA contraction |
| 62924947 | debug, 1 | sensitive detectors created in name order, under glibc and the TBB allocator, against the combined build (`docs/benchmarks/hit_order.md`) |

`llvm-bolt` was built in job 62922691 (debug, 1 node; no result files beyond its log).

## calo-steps-2026-12-09

The calorimeter stepping study (`docs/benchmarks/calo_steps.md`): G4HepEm variants, their gates, the timing screens
and the slab trace. `gate/` holds the gate results (`gate8_<variant>`, `gate24_<variant>`, `gate80_<variant>`; the
`subset_<n>.txt` files list the paired reference runs) and `grid_table.py`, which tabulates them.

| Job | QOS, nodes | What |
|---|---|---|
| 62917968 | interactive, 4 | long runs of `stock`, `combined`, `hepem`, `hepem_wdt`; screens; step profile and time table |
| 62918934 | interactive, 4 | `hepem_wdt` gate at 80 runs: Geant4 stage and part of the chain (container starts failed) |
| 62920394, 62920975 | debug, 1 | the missing chain stages of 62918934 (62920394 failed the same way) |
| 62920399 | interactive, 4 | `hepem` at 80 runs: the Geant4 stage, then cancelled when the 8-run grid had failed it; no gate |
| 62921743 | interactive, 4 | diagnosis grid at 8 runs, with the `combined` control |
| 62924954 | debug, 1 | timing screens of the grid variants |
| 62924976 | interactive, 1 | `hepem_nomsteps_wdt` at 8 runs |
| 62926880 | interactive, 1 | runs 1016 to 1046 of `hepem_nomsteps_wdt` and `hepem_g_wdt` (24-run gate) |
| 62926964 | debug, 1 | timing screens on the profile-guided build of WP2 |
| 62931561 | interactive, 4 | runs 1048 to 1158 of `hepem_g_wdt` (80-run gate); marked FAILED by a wrong count in the node script, all 56 summaries complete |
| 62932022 | debug, 1 | 64-event shadow trace of the ECal steps (`slab64/`) |

## after-geant4-2026-12-09

Page: `docs/benchmarks/after_geant4.md`. Job scripts: `bench/jobs/wp8_*.sh`.

| Job | Queue, nodes | Content |
|---|---|---|
| 62932391 | debug, 1 | profile of the four stages and test of the output location |
| 62936079 | debug, 3 | earlier layouts against the changed chain; changed packaging ran out of memory, then the time limit |
| 62938091 | debug, 1 | tables and packaging again, written over those of 62936079, with both comparisons |
| 62941025 | debug, 1 | tables and packaging of runs 0 to 15 with the fixed code, and the page cache test; outputs in node-local memory; `empty_collection.json` is from a login node |
| 62938932 | debug, 2 | the changed chain on one node with 64 distinct inputs; the second node with the particle writer of R01; time limit reached after all stages |

## clhep-2026-12-09

CLHEP rebuilt with the flags of the stack, discussed in `docs/benchmarks/clhep.md`.

| Job | QOS, nodes | Content |
|---|---|---|
| 62945241 | debug, 1 | engine calls per event (`logs_count.txt`), identity and paired CPU time of three arms against the stack |

`plugin_files.tar.gz` holds the per-worker files that `bench/paired_timing.py` reads.

## perigee-2026-12-10

Page: `docs/benchmarks/perigee.md`. Job script: `bench/jobs/particle_writer_role.sh`. `per_particle.txt` is the replay on a login node.

| Job | Queue, nodes | Content |
|---|---|---|
| 62949502 | interactive, 2 | tracking with the current (`base`) and the new (`direct`) particle writer, 64 runs of 1,024 events |
| 62950219 | interactive, 2 | the same, each also with the system allocator for Arrow (`_sys`) |

## chain-repeat-2026-12-10

Page: `docs/benchmarks/chain_repeat.md`. Job script: `bench/jobs/chain_repeat_role.sh`.

| Job | Queue, nodes | Content |
|---|---|---|
| 62952257 | interactive, 1 | the chain after Geant4 with the new particle writer and allocator (`new`), then without (`ref`) |
| 62953715 | interactive, 1 | the same in the other order |

## tables-pages-2026-12-10

Page: `docs/benchmarks/tables_waiting.md`. Job script: `bench/jobs/numpy_pages_role.sh`.

| Job | Queue, nodes | Content |
|---|---|---|
| 62962602 | debug, 1 | tables and packaging without the numpy setting (`old`), with it (`new`), and with it and the cache drop (`newdrop`) |
| 62964053 | debug, 1 | both changes to the tables (`enc`); stopped after this arm by a size check with the sizes of the old encoding |
| 62964420 | debug, 1 | both changes (`enc`), the numpy setting alone (`new`), both again (`enc2`) |

## chain-no-drop-2026-12-10

Page: `docs/benchmarks/chain_repeat.md`, last section. Job script: `bench/jobs/chain_repeat_role.sh`.

| Job | Queue, nodes | Content |
|---|---|---|
| 62967900 | interactive, 1 | the chain with both changes to the tables and without the cache drop (`nodrop`). The arm with the drop was not run. Slurm shows the job as failed because of the planned stop after the first arm (`planned_stop.sh`) |
| 62968674 | regular, 1 | the same chain with the cache drop (`drop`) |

## chain-window-2026-12-10

Page: `docs/benchmarks/after_geant4_window.md`. Job script: `bench/jobs/chain_window_role.sh`.

| Job | Queue, nodes | Content |
|---|---|---|
| 62972053 | regular, 1 | Geant4 files with the official options (`geant4.json`), then the changed stages (`new`) and the unchanged ones (`ref`) on them, and the changed stages on files without the window (`nowindow`). All read from the node's `/tmp` |

## generation-folding-2026-12-10

Page: `docs/benchmarks/generation_folding.md`. Job scripts: `bench/jobs/generation_fold_grids_job.sh`, and `bench/jobs/generation_followup_job.sh` with `fold.plan`.

| Job | Queue, nodes | Content |
|---|---|---|
| 62998153 | regular, 1 | second grid step for the settings side by side (`grids`). The 441 arm was stopped early, and the job was ended when the other arms were saved |
| 63009542 | regular, 2 | 16 runs of 7,000 events for 111, 211, 121 and 221 on each node (`runs`, `signs`, `gate_*_pilot.json`). Slurm shows it as failed: in five runs a channel job ended with a segmentation fault |

`evaluate.py` makes `summary.json` and `evaluate.txt`. `prediction.py` was committed before the first run, `paper_estimates.py` holds the estimates for options that were not run.

## generation-bounds-2026-12-11

Page: `docs/benchmarks/generation_bounds.md`. First look at the excess above the bounds of the event generation, from the logs and events of earlier jobs. No new job yet.

| File | Content |
|---|---|
| `first_look.txt` | output of all programs below |
| `collect_logs.py`, `counters_*.json` | accepted events, trial points and points above the bound per channel, from the channel logs of the production (job 62992446) and the pilot (job 63009542) |
| `excess_from_logs.py`, `let_through.py` | excess per process from these counters and the grid files |
| `signs_per_run.py`, `signs_per_run.jsonl`, `combine_signs.py` | signs per multiplicity of 587 runs, and the sum over the independent ones |
| `signed_grids.py`, `compare_grids.py` | signed cross-sections of the grid steps, comparison of two grid files |
| `gate_pilot_vs_prod.json` | merged events of the pilot without folding against production. The cross-section in it isn't corrected for the number of requested events: divide the ratio by 2.5 |
| `prediction.py` | prediction before the first job |

## fxfx-version-2026-12-11

Page: `docs/benchmarks/generation_fxfx.md`. MadGraph 3.5.17 (B) against 3.5.9 (A), same cards and grid accuracy, 132 runs of 17,500 parton events each.

| Job | Queue, nodes | Content |
|---|---|---|
| 63016605 | regular, 1 | 3.5.17 written, compiled and both grid steps; events of A at low priority beside it, then events of B. Slurm shows it as failed because the summary of A broke under Python 3.6; `old.json` was written by hand from the kept files |

| File | Content |
|---|---|
| `compare_old_new.txt`, `compare_old_new.json` | `gen_version_compare.py` on the observables of both samples |
| `old.json`, `new.json` | summaries of the event steps. Their timing isn't a cost figure, since A shared the node with the grid steps of B |
