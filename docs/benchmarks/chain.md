# The chain after Geant4: measured cost, packing and I/O (WP3)

Measured on 2026-12-08 on Perlmutter CPU nodes in the debug QOS. The Slurm jobs are listed in
[`results/README.md`](https://github.com/murnanedaniel/Geant5/tree/main/results/README.md), and the result files are
under [`results/chain-2026-12-08/`](https://github.com/murnanedaniel/Geant5/tree/main/results/chain-2026-12-08).

The stages after Geant4 were imported rows in the ledger. We measured them on the golden unit at production run
length, the way the v23 production runs them. They cost **159.5 node-ms per event** (table of step 1). With the node
filled and the intermediate files off CFS, one change at a time, they cost **39.4 node-ms per event** (step 2, exact sum 39.36). In that layout all four stages run on scratch.
Each stage was measured on its own node; the packed stages never ran as one chain. The release check used a chain on
scratch in the unpacked layouts of tracking and tables, with Pandora unmerged. Its 170 published files are
byte-identical to the reference. The packed tracking and table layouts were checked stage by stage. Tracking packed the
same way on CFS is faster (16.0 against 16.9 node-ms, a sum of 38.42), but its outputs on CFS were not verified. The
CPU work of the four stages is 16.3 node-ms at low packing and 27.1 in the packed scratch layouts, where the
file-system client's work is charged to the processes.

| Stage | Reference (v23 layout, CFS) | After packing | Best layout |
|---|---|---|---|
| Digitisation and tracking | 57.5 | 16.9 | 64 runs x 4 threads per node, scratch |
| Pandora | 48.9 | 7.0 | no merge of the slices, 16 runs x 8 slices, scratch |
| Reco tables | 38.3 | 7.5 | 48 runs per node, scratch |
| Packaging | 14.8 | 8.0 | 17 chunks, scratch |
| Sum | 159.5 | 39.4 | |
| Imported | 69 + 47 + 49 = 165 | | |

Three things carry almost all of it.

1. Pandora spends 80% of its node time merging the 16 slice files of each run into one file. A switch that already
   exists (`merge_slices: false`) keeps the slices, and the tables read them and come out byte-identical.
2. A tracking run of 16 threads advances at 0.74 s per event, and one of 4 threads at the same rate. One serial ROOT
   writer holds it there: the
   one that writes every truth particle to `particles.root`. More runs per node fill the node.
3. The tables stage reads about 14 MB per event and waits on CFS. On scratch the same 16 runs are 2.6 times faster.

After packing, the biggest waste left is that serial particle writer. It is why a node needs 64 tracking runs at
once. Packing beyond 64 runs was not tested.

## The golden unit for the chain

The input is stock Geant4 (`sw:pr-9`, the baseline's build and steering) on all golden events, once per seed.
There are 16 seeds, so 16 runs of 1,024 events. Four nodes simulated one quarter of the inputs each, in the production layout of
16 x 8 threads (job 62883037). Worker *w* of the four quarters was then joined into run *w* with `podio-merge-files`
(`bench/chain/merge_golden.sh`, in job 62883038). Each run holds every golden event once, with event numbers 0 to
1,023, as a production run holds its own events once. Production runs have 1,280 events.

The SHA-256 of the 16 run files is in `62883038/golden_sha256.txt`. The Geant4 run doubles as a repeat of the stock
layout: 13,563 to 14,047 events per node-hour over the event loops, against 14,379 in the baseline's long run.

The chain is ColliderML-Production at commit 8e27d4c. That is the code of the v23 PU0 extension rehearsal (job
62767125), on `feat/v23-pu0-extension`, not yet merged into `release/v23`. The stage configs are those of
`configs_production/hard_scatter/ttbar/v23/` at that commit, and the images are the ones pinned in
`configs_production/v23_launch_spec.yaml`:

| Stage | Script | Image (id in the launch spec) |
|---|---|---|
| Digitisation and tracking | `scripts/simulation/digi_and_reco.py` | `localhost/colliderml/sw:pr-8-vtxlinks-20261121b` (e2df4e39...) |
| Pandora | `scripts/simulation/pandora_reco.py` (k4run, 16 slices per run) | `ghcr.io/opendatadetector/colliderml-reco:20261127` (a61ba905..., registry digest sha256:8ff91c13...) |
| Reco tables with the truth tables | `scripts/postprocessing/convert_reco_tables.py` | `localhost/colliderml/reco:20261106` (19738fc5...) |
| Packaging | `scripts/postprocessing/package_native_parquet.py`, chunks of 1,000 events | the sim image |

`bench/chain/make_config.py` copies each config with four changes. The provenance block is dropped (the production
launcher reads it; the scripts do not). Output paths point to the measurement. `events` is 1,024. The packager gets
`run_size: 1024` and `release_events: 16384`.

## How it was measured

`bench/chain/stage.py` runs one stage on one node. It starts one container per run, or per packaging chunk, with at
most *K* at once, as `scripts/cli/run_runs_interactive.sh` does in production. The container arguments are those of
production (`scripts/cli/cli_utils.py`): CFS and scratch mounted at their own paths, and the ColliderML cache mounted
and named in `COLLIDERML_CACHE`. The node is sampled every second.

- Outer node-ms per event: first container start to last container exit, taken from the per-unit records by
  `bench/chain/chain_report.py`, divided by the events, as the ledger headline. Every figure on this page uses it.
- In process: the wall time of the stage's Python process in each container, summed over units and divided by *K*.
  It leaves out container start-up and the idle tail of the last wave. It goes into the ledger's in-loop column.
- CPU: user plus system time of each unit's processes (`bench/chain/cpu_wrap.py`) over 128 cores. "Node busy" is the
  node's busy CPU time from `/proc/stat` over the same 128 cores (the raw `node_busy_core_fraction` in the result
  files is over 256 hardware threads). On CFS it is higher than the CPU column, since it includes the file-system
  client.
- Memory: the largest sum of resident memory over all processes of the user on the node, which is what the ledger
  column holds. We also record the largest rise of the node's used memory (`MemTotal - MemAvailable`, which counts
  memory-backed `/tmp`). The sum counts shared pages more than once; the second figure is what the node holds.

Production writes every stage's outputs to CFS, so the reference does too. Pandora's slice work directories are on
scratch, as in production (`work_root`).

Identity. `bench/chain/fingerprint.py` takes a SHA-256 of every ROOT branch and every parquet column of a stage's
outputs, with entries sorted by event number. The sorting is needed because the multithreaded stages write events in
completion order, and Pandora slices a run by entry ranges. Two outputs are identical when every branch and every
column of every file agrees. Parquet files are compared byte for byte as well. The per-run parquet tables of the
tracking stage are never byte-identical between two runs, because their rows are in completion order. The tables
and packaged files after them are. The histograms in `performance_*.root` have no trees and are not covered.

The comparisons that exist, and the ones that do not:

| Compared | Result |
|---|---|
| published parquet: chain on scratch (tracking 16 x 16, Pandora 16 x 8 without merge, tables 16 runs, packaging) against the CFS reference chain | 170 of 170 files byte-identical |
| tracking on scratch: 32 x 16 and 64 x 4 (with the cache) against 16 x 16 (without), runs 0 to 15 | 256 of 256 files identical in content, each |
| tracking on CFS, runs 0 to 3 of the reference with and without the cache, against the same runs on scratch | not compared; the check is pending (see the pull request) |
| tables from the unmerged Pandora slices (16 and 8 slices, CFS and scratch) and at 32 and 48 runs (48 on scratch) | 40 of 40 or 80 of 80 files byte-identical, each |
| packaging with the cache, one container, 33 chunks, scratch | byte-identical (160 to 170 files) |
| Pandora's own ROOT output between layouts | not compared; checked through the tables it feeds |
| tracking on CFS beyond runs 0 to 3, packed tracking pools on CFS, tables at 48 runs on CFS | not compared (outputs on CFS too slow to read back; the 48-run CFS tables were deleted before the check) |

Two corrections to the measurement set-up. The first jobs (62883038, 62886018, 62887094) did not mount the ColliderML cache.
Without it, the sim image's set-up script builds the ODD factory library and tries to download the Geant4 data in
every container. That cost about 2 minutes of start-up per container, and up to 114 GiB of memory-backed container
layers per node. In-process and CPU figures are not affected. Tracking and packaging were measured again with the
cache, and those are the reference figures below. The outputs agree with and without the cache. For packaging all
170 parquet files are byte-identical. For tracking every file is identical, comparing the packed layout with the cache to
the reference layout without it, both on scratch.

Three jobs recorded a dirty tree. In job 62887094 the uncommitted change was the `--one-container` option of
`bench/chain/stage.py` and the switch of its unit formatting from `%d` to `%s`; none of that job's roles used the
option, and the commands it builds are the same strings. In jobs 62891067 and 62892009 the snapshots of `bench/` and
`stack/` that the jobs ran (`chain_job.sh` copies them at start) equal their recorded commits; the uncommitted files
were this page, the ledger and `results/`.

Second, in job 62889165 all tracking processes on two nodes were killed with signal 9 in the same second, and two
table processes on a third node with them. Other processes on those nodes ran on. In job 62887094 seven runs of a pool
of 64 tracking runs with 2 threads were killed the same way. Neither job establishes that memory was the cause. For
the seven runs memory pressure is plausible (the set-up without the cache filled memory-backed container layers); the
simultaneous kills across nodes stay unexplained. Those measurements were repeated in job 62889990, and the 64 x 2 pool
gives no throughput figure. For scale, the peak used memory of the packed stages, base use included, on 512 GB nodes:

| Stage | Peak used node memory (GiB) |
|---|---|
| Tracking, 64 x 4 | 325 |
| Pandora, 16 x 8 | 282 |
| Tables, 48 runs | 338 |
| Packaging, 17 chunks | 174 |

 A ceiling for tracking above 64 runs per node
was not tested.

## Step 1: the reference, as production runs it

16 runs of 1,024 golden events on CFS, with the v23 packing. Tracking runs 16 runs per node with 16 threads each.
Pandora runs 8 runs per node with 16 slices each. The tables run 16 per node, and the packaging chunks all at once.

| Stage | Layout | Job | Outer node-ms | Events per node-hour | In process node-ms | CPU node-ms | Node busy | Peak memory, node (GiB, sum of RSS / used) | Imported |
|---|---|---|---|---|---|---|---|---|---|
| Digitisation and tracking | 16 runs x 16 threads (outputs on CFS not yet compared) | 62889990 | 57.5 | 62,594 | 46.3 | 7.91 | 16% | 145 / 159 | 69 |
| Pandora | 8 runs x 16 slices, merged; two nodes | 62886018 | 48.9 | 73,644 | 39.1 | 7.36 | 16% | 258 / 231 | 47 |
| Reco tables with truth tables | 16 runs | 62886018 | 38.3 | 94,032 | 31.5 | 2.10 | 12% | 102 / 110 | 36.1 |
| Packaging | 17 chunks (16,384 events; chunks of up to 1,000 events, so in-loop only in the ledger) | 62889165 | 14.8 | 242,506 | 12.9 | 1.31 | 17% | 108 / 137 | 12.5 |
| Sum | | | 159.5 | | 129.8 | 18.7 | | | 165 |

Repeats. The tracking layout ran three times: 57.5 node-ms with the cache, and 55.8 and 59.5 without it. In process
it was 46.3, 44.1 and 44.3. The two halves of the Pandora reference took 54.5 and 43.3 node-ms, and a repeat of one
half 64.1. The in-process time of Pandora stayed between 39 and 42, so the spread is in the merge on CFS. Outer figures
on CFS vary by 10 to 20% between repeats, in-process figures by about 5%.

The sum is close to the imported 165, but the parts differ. The imported tracking and Pandora rows came from runs of
1,280 events on another day, and the imported 49 for tables and packaging was a figure per wave.

### Where the time goes

Tracking. Each run spends 89% of its threads' time inside `RootParticleWriter`. It writes every truth particle (7.3
million per run) to `particles.root`, and lets one thread in at a time. That is 6.1 of 6.8 thread-seconds per event.
A run of 1,024 events takes 758 s with 16 threads. With 4 threads it takes 762 s. With 2 threads it takes 946 s on average. A run uses 1.0 core-second per event, so a node with 16 runs keeps 16% of its cores busy.

Pandora. The 16 k4run slices of a run finish after about 60 s. The rest of the 320 s per run is `podio-merge-files`,
one process per run, rewriting the slices into one 7.7 GB `reco_edm4hep.root` on CFS. Then the merged file is counted
and dumped. The v23 rehearsal shows the same thing: slices done after 70 s, the run complete after 350 s.

Tables. One Python process per run uses 0.27 core-seconds per event. A run takes 516 s on average. For run 0 the
script's own timer gives 384 s, and of 3.3 minutes go to the calorimeter cells and 1.2 to the PFOs. The truth tables take 2 minutes. Sixteen runs use 16
cores, and they wait on CFS.

Packaging. One process per chunk takes about 210 s per chunk of 1,000 events, mostly CPU. Seventeen chunks use 17
cores.

### Physics outputs of step 1

Fingerprints of the reference outputs, for later changes to be compared with bit for bit:

- tracking: `62883038/fp_digi_scratch.json.gz`, every ROOT branch and parquet column of the 16 runs in the reference
  layout (written to scratch; the CFS pools were too slow to read back, see the last section);
- tables: `62886018/fp_tables_ref.json.gz`, the five tables of the 16 runs;
- packaging: `62886018/fp_package_ref.json.gz`, the 170 published parquet files.

`python3 bench/chain/fingerprint.py compare <reference> <candidate>` prints the verdict and the first branches or
columns that differ.

## Step 2: packing and I/O, one change at a time

Each row changes one thing against the row it names. "Identical" means every branch and column agrees with the
reference fingerprints. For the tables and packaging it also means byte-identical parquet files.

| Stage | Change | Against | Job | Outer node-ms | In process | CPU | Peak memory (GiB, sum / used) | Outputs against the reference |
|---|---|---|---|---|---|---|---|---|
| Tracking | 32 runs per node | 16 x 16 without the cache (55.8) | 62883038 | 31.2 | 22.5 | 8.23 | 388 / 354 | not fingerprinted (CFS) |
| Tracking | 4 threads per run | 32 x 16 | 62887094 | 32.7 | 23.3 | 8.29 | 391 / 223 | not fingerprinted (CFS) |
| Tracking | 48 runs per node | 32 x 4 | 62887094 | 22.2 | 16.0 | 8.71 | 584 / 322 | not fingerprinted (CFS) |
| Tracking | 64 runs x 4 threads, cache mounted | the reference | 62889990 | 16.0 | 14.0 | 9.83 | 285 / 301 | not fingerprinted (CFS); the same layout on scratch is identical |
| Tracking | scratch instead of CFS | 16 x 16 without the cache | 62883038 | 46.5 | 38.2 | 7.83 | 193 / 188 | the reference fingerprint |
| Tracking | scratch, 32 runs per node | 32 x 16 | 62887094 | 27.1 | 19.7 | 8.05 | 391 / 364 | identical (256 of 256 files) |
| Tracking | scratch, 64 x 4, cache mounted | 64 x 4 | 62891067 | 16.9 | 16.3 | 17.3 | 286 / 291 | identical (256 of 256 files) |
| Pandora | no merge (`merge_slices: false`) | the reference | 62886018 | 9.9 | 9.0 | 6.47 | 258 / 229 | tables identical (40 of 40 files, runs 0 to 7) |
| Pandora | 16 runs x 8 slices | no merge | 62889165 | 8.2 | 7.3 | 5.25 | 265 / 255 | tables identical (80 of 80) |
| Pandora | slices written on CFS instead of scratch | no merge | 62889165 | 17.0 | 14.1 | 5.49 | 253 / 208 | not checked |
| Pandora | scratch throughout, 16 x 8 | 16 x 8 | 62891067 | 7.0 | 6.5 | 5.30 | 265 / 257 | tables identical (80 of 80) |
| Tables | read the slice files (8 runs per node) | the reference | 62886018 | 72.3 | 64.6 | 2.08 | 52 / 55 | identical (40 of 40) |
| Tables | read the 8-slice outputs | the reference | 62891067 | 39.0 | 35.6 | 2.26 | 99 / 116 | identical (80 of 80) |
| Tables | 32 runs per node | the reference | 62889990 | 33.2 | 28.9 | 2.19 | 203 / 229 | identical (80 of 80) |
| Tables | 48 runs per node | the reference | 62889990 | 35.7 | 31.2 | 2.16 | 287 / 317 | not fingerprinted |
| Tables | scratch (16 runs, 8-slice inputs) | 8-slice outputs on CFS | 62891067 | 14.8 | 12.1 | 1.78 | 106 / 107 | identical (80 of 80) |
| Tables | scratch, 48 runs per node | scratch, 16 runs | 62892009 | 7.5 | 6.7 | 3.16 | 285 / 316 | identical (80 of 80) |
| Packaging | cache mounted (the reference above) | 17 chunks without the cache (22.0) | 62889165 | 14.8 | 12.9 | 1.31 | 108 / 137 | identical (170 of 170 files) |
| Packaging | one container for all chunks | cache mounted | 62889165 | 15.4 | 13.1 | 1.31 | 101 / 109 | identical (170 of 170) |
| Packaging | 33 chunks at once (32 runs) | cache mounted | 62891067 | 12.7 | 11.9 | 1.36 | 193 / 239 | identical (chunks 0 to 15: 160 of 160 files) |
| Packaging | scratch (the tables of the scratch chain) | cache mounted | 62892009 | 8.0 | 6.6 | 1.31 | 112 / 150 | identical (170 of 170 files) |

Runs 16 and above in the packed pools are replicas: the same Geant4 files, with other digitisation seeds for tracking.

The last row is the release check. Its inputs come from the scratch chain: 16 tracking runs per node, then Pandora without the merge, then 16 table
runs per node. Its 170 published files are byte for byte those of the reference chain on
CFS. The packed tracking (64 runs) and table (48 runs) layouts were not part of that chain; each was compared with the
reference on its own.

### Stage by stage

Tracking. A run is held at about 0.74 s per event by its serial writer, so the node fills only with more runs. The [particle writer page](particle_writer.md) removes most
of the serial part. Packed
runs are slower. In the packed node a run takes 918 s, or 0.90 s per event, as the runs share the node. Memory per run
falls with fewer threads. A run holds 9.2 GiB with 16 threads. With 4 threads it holds 4.7 GiB. With 2 threads it holds 3.8 GiB. The packed node, 64 runs of 4
threads, holds 301 GiB. It keeps 68% of its cores busy. The outer time falls from 57.5 to 16.0 node-ms. The CPU per event rises with
packing, from 7.9 to 9.8 node-ms, since the runs share cores and memory bandwidth.

Scratch helps tracking only at low packing. At 16 runs per node it is faster than CFS (46.5 against 55.8 node-ms,
both without the cache). At 64 runs it is not (16.9 against 16.0). On scratch the file-system client's work lands in
the processes: 0.85 s of system time per event, against 0.09 on CFS.

Pandora. Without the merge, Pandora falls from 48.9 to 9.9 node-ms with 8 runs per node. With 16 runs of 8 slices it
is 8.2. That is 128 k4run processes of 2.4 GiB each, as many as the reference. Eight slices per run use less CPU
than 16 (5.3 against 6.5 node-ms). Each k4run starts up once per 128 events instead of once per 64. Writing the slices into
the run directory on CFS is slower (17.0). On scratch throughout it is 7.0.

Without the merge there is no `reco_edm4hep.root` in a run. Anyone reading the Pandora output with ROOT directly must
read the slice files `reco_parts/reco_part_*.root` (one per slice) in order. The tables converter reads
them, but it refuses an event cap (`events`) when the slices are used. Production configs that rely on the merged file
or on an event cap in the tables stage need changing before the switch.

Tables. On CFS more runs per node hardly help. The stage costs 38.3 node-ms with 16 runs. With 32 runs it costs 33.2.
With 48 runs it costs 35.7. Meanwhile the time per run grows from 516 s to 948 s. With 48 runs it is 1,535 s. The stage is waiting on
CFS. The same 16 runs on scratch take 14.8 node-ms. With 48 runs on scratch it is 7.5, with 316 GiB on the node.

Packaging. With the cache mounted, start-up is 17 s per container. One container for all chunks gains nothing (14.8
and 15.4). 33 chunks at once on CFS take 12.7. On scratch, 17 chunks take 8.0. A larger pool on scratch was not
measured.

Node-local `/tmp` was not used. The tracking outputs are 8.6 MB per event. At 64 runs per node that is 580 GB of `/tmp`, next to
the 301 GiB the processes hold. For Pandora the slices on scratch cost less than one node-ms (7.0 in
all, 6.5 in process), so `/tmp` has little left to win there.

## Step 3: what a single-process chain would save

Not built. Per golden event, these files cross from one stage to the next:

| File | Written by; read by | MB per event | Cost in the reference | Cost after packing |
|---|---|---|---|---|
| `edm4hep.root` (Geant4 output) | Geant4; tracking, tables (truth), packaging (particle ids) | 6.3 | read three times | read three times |
| `sim_with_tracks.root` | tracking; Pandora, by 16 slices per run | 6.4 | 0.32 thread-s per event in its writer | the same |
| `reco_edm4hep.root` or `reco_parts/` | Pandora; tables | 7.6 | written twice: the merge is 39 of Pandora's 49 node-ms | written once; the tables read it at 1.8 to 3.2 node-ms of CPU |
| `particles.root`, `measurements.root` | tracking; tables, packaging | 1.4 | the serial particle writer, 0.74 s per event per run | hidden by 64 runs per node, at 4.7 GiB each |
| ACTS parquet tables | tracking; packaging | 0.5 | small | small |
| per-run tables | tables; packaging | 1.6 | small | small |
| packaged parquet | packaging; the release | 2.0 | the output | the output |

The stage-to-stage file with the largest cost is `reco_edm4hep.root`: its merge is 39 node-ms per event in the
reference, and one config key removes it. By size the largest is the Pandora output, 7.6 MB per event, written once
without the merge. Next is `sim_with_tracks.root`, 6.4 MB per event, almost all of it a copy of the Geant4 event that
Pandora reads back. After packing, the file that costs most is
`particles.root`. Its size is small (0.8 MB per event); its writer is serial.

A single process per run would remove four container starts and 8 to 16 k4run start-ups per run. It would also remove
the writing and reading of `sim_with_tracks.root` and of the Pandora output, 14 MB per event each way, and the
decoding of ROOT files in Python in the tables stage. We estimate what that is worth from the CPU columns. The tables
stage is 1.8 node-ms of CPU on scratch, mostly reading and decoding the Pandora output. The writer of
`sim_with_tracks.root` takes 0.32 thread-seconds per event, which is at most 2.5 node-ms. Together that is about 3 to 4
of the 16.3 node-ms of CPU at low packing. In node time after packing it would also remove the start-ups and idle tails, the gap
between the outer and in-process columns: about 5 node-ms.

It would not remove the serial particle writer. On its own, a single process does not bring the stages after Geant4
near 10 node-ms. Writing the truth particles once, in Arrow (the tracking stage already writes them there as well) or
in parallel, is the step that would.

## The CPU-only floor

If every core were busy with the current code, the four stages would cost their CPU time. At low packing that is
16.3 node-ms per event:

| Stage | CPU node-ms, low packing | Layout | CPU node-ms, packed layout |
|---|---|---|---|
| Tracking | 7.9 | 16 runs per node | 17.3 (scratch; 9.8 on CFS) |
| Pandora | 5.3 | 16 runs x 8 slices | 5.3 |
| Tables | 1.8 | 16 runs, scratch | 3.2 |
| Packaging | 1.3 | 17 chunks | 1.3 |
| Sum | 16.3 | | 27.1 (19.6 with tracking on CFS) |

In the packed layouts the same work costs more, because the runs share cores, hardware threads and memory bandwidth,
and on scratch the file-system client's work is in the processes' system time (0.85 s per event for packed tracking).
In the packed scratch layouts tracking keeps 88% of the cores busy and Pandora 79%. The tables keep 43% busy, and
packaging 20%. The free-calorimeter page used 2.98
node-ms for tracking (killed calorimeters) and the imported 7.35 and 3.85 for Pandora and the tables. On stock events
tracking is 7.9, and the other three together 8.4.

## Ledger

The two imported rows (tracking 52,500 events per node-hour, Pandora 76,700) get `withdrawn` rows with the reason.
Measured rows replace them, under three rules. A row needs a passed identity check. The two tracking rows on CFS (the cached
reference and 64 x 4) stay out of the ledger until their outputs are compared; they are in this page, unverified. Workers with fewer than 1,024 events get the in-loop column only, so the packaging rows have no
headline figure. Every row uses the timing of `bench/chain/chain_report.py`: outer time from the first container start
to the last container exit in the per-unit records, and in-process time as the in-loop column.

## Commands

```bash
source <site env>    # G5_WORK, G5_SCRATCH, G5_CML_REPO (ColliderML-Production at 8e27d4c), G5_CML_SETUP, G5_CML_MOUNTS
export G5_CHAIN_REPO=$PWD
# the golden unit: four nodes, one quarter of the inputs each; the merge runs in the first chain job
sbatch -A m4958 -C cpu -q debug -N 4 -t 00:30:00 --exclusive bench/jobs/chain_golden_job.sh
# one role per node; roles joined with + run one after the other (bench/jobs/chain_role.sh lists them)
G5_ROLES="digi_c16t16 digi_c64t4 tables_c32 tables_c48" \
    sbatch -A m4958 -C cpu -q debug -N 4 -t 00:30:00 --exclusive bench/jobs/chain_job.sh
# identity of two outputs
python3 bench/chain/fingerprint.py compare <reference fp> <candidate fp>
# the tables of this page
python3 bench/chain/chain_report.py results/chain-2026-12-08/*/<role>.json
```

## What was not checked

- The packed chain was not run end to end on one node. The 39.4 node-ms is the sum of four stages, each measured on
  its own node in its best layout.
- Pandora's own output file was not compared between layouts. Pandora's identity rests on the tables it feeds, which
  are byte-identical in every checked layout.
- The tracking pools on CFS were not fingerprinted. Reading 130 GB back from CFS took longer than a debug window
  (job 62892009 read two pools for 28 minutes and did not finish). Their identity rests on the same layouts on scratch,
  and on the scratch chain's release, which is byte-identical to the reference.
- Tables at 48 runs per node on CFS were not fingerprinted.
- Runs of 1,280 events, as in production, were not measured; ours have 1,024. Pileup 200 was not measured.
- Node-local `/tmp` was not measured for any stage (see step 2).
- Not measured: more than 64 tracking runs per node, and more than 16 Pandora runs per node. With 2.4 GiB per k4run
  process, 256 processes would need about 600 GiB.
- The cause of the signal-9 kills in jobs 62887094 and 62889165.
- The code is the v23 PU0 extension branch (8e27d4c), which `release/v23` does not yet contain.
- The `performance_*.root` histograms of the tracking stage are not in the fingerprints.
- On CFS the CPU of the file-system client is missing from the CPU column. It is in the node's busy time: 2.4 to 3.8
  node-ms more for the tables stage. On scratch it is in the CPU column.
