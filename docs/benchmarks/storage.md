# Storage per published event

The goal allows 1 PB for 1e9 events, 1 MB per event. This page says what is published, what is intermediate, and how large the published set is.

With the readout window and the electron drop the published set is 1.888 MB per event. A lossless copy with an encoding chosen per column is 1.251 MB per event, measured on the 660 files of job 63061524. Neither meets the budget.

The lossless layouts of calo_cells, truth/particles and calo_clusters bring the compact copy to 1.077 MB per event (job 63069361, see `storage_vertex_clusters.md`). That figure is on two chunks without the window and the drop. The ratio with window and drop is unmeasured on these layouts: no published files with window and drop are left, and new ones need the Geant4 chain. The precision options in `storage_vertex_clusters.md` are a decision for Daniel, and none is applied.

All sizes are for the repeated PU0 sample of these benchmarks: 1,024 generator events, simulated by 16 Geant4 workers with their own seeds, each file read four times by the stages. A production sample of independent events can differ.

## What the earlier figures were

The page `hill_climb.md` said 1.76 MB per event as written and about 1.0 MB as a lossless compact copy. Both figures came with the first commit of the repository (ebfb53e), and no measurement behind them was found in the repository.

The published set is the 10 Parquet tables of the packaging stage, in 66 chunks. All chunks hold 1,000 events except the last, which holds 536. Everything else the chain writes is intermediate and removed after packaging: the ROOT files of digitisation and tracking, the Pandora output and the run tables.
Chain job 62938932 ran without the readout window and the electron drop. Its published set is 128.4 GB for 65,536 events, 1.959 MB per event. This is the "129 GB to write" of the packaging stage in job 62967900. The intermediate files are another 328 GB, 5.0 MB per event. The Geant4 output without the window was 6.3 MB per event, from the input size in job 62972053.

| Table | MB per event |
|---|---|
| reco/calo_cells | 0.894 |
| truth/particles | 0.488 |
| reco/tracker_hits | 0.203 |
| truth/tracker_simhits | 0.179 |
| reco/calo_clusters | 0.158 |
| the other five tables | 0.037 |
| Published set | 1.959 |

## A compact copy on two chunks (first probe)

The settings of this probe did not reach the list columns: see the second probe below. Job 63036369 wrote a compact copy of the two published chunks still on scratch (2,000 events, 20 files, without window or drop).
The copy was meant to use zstd instead of Snappy, byte-stream split without a dictionary for the floating-point columns, and dictionaries for the rest. Arrow applies these settings by the path of the leaf column (for example `energy.list.element`), and the script gave the top-level names. Every list column was therefore written PLAIN with zstd; only the scalar columns got the intended settings. Every column of every copy was read back and compared with the original, by value and, where a column holds NaN, by the bytes of its Arrow form. No column differs.

| zstd level | MB per event | Write CPU, s per event | Published write, s per event |
|---|---|---|---|
| 3 | 1.555 | 0.023 | 0.017 |
| 9 | 1.499 | 0.051 | 0.018 |
| 15 | 1.490 | 0.159 | 0.018 |

On these files the copy is 1.50 MB per event, half a megabyte above the earlier estimate. The published write went to memory and the copy to disk, so the CPU columns include the file write in one case only.

## Prediction for the storage job

The storage job makes 16 Geant4 files of 1,024 events with the official options, window and electron drop included. It then runs the stages and packaging, and a compact copy of all 66 chunks at level 9 with the same column check. Written before the job:

- Published set: 1.85 MB per event, between 1.75 and 1.95. The window job wrote 4% less in total than the arm without the window, and the drop removes deep electrons from the calorimeter contributions and the truth record.
- Compact copy: 1.40 MB per event, between 1.30 and 1.50. This applies the ratio of the probe to the published set (1.42), rounded to one decimal.
- No column differs.
- Both are above the budget of 1 MB per event. At 1.4 MB the 1e9 events need 1.4 PB.

## Result with the window and the electron drop (job 63036793)

Geant4 ran with the official options on 16 files of 1,024 events, 4.96 MB per Geant4 event. The stages read each file four times, as in the earlier chain jobs, so the published set holds 65,536 events. Every table has 66 files and event numbers 0 to 65535, each once.

| Table | No window, no drop | Window and drop | zstd packaging | Compact copy, first settings |
|---|---|---|---|---|
| reco/calo_cells | 0.894 | 0.887 | 0.770 | 0.701 |
| truth/particles | 0.488 | 0.465 | 0.386 | 0.345 |
| reco/tracker_hits | 0.203 | 0.181 | 0.158 | 0.138 |
| truth/tracker_simhits | 0.179 | 0.160 | 0.148 | 0.135 |
| reco/calo_clusters | 0.158 | 0.158 | 0.107 | 0.094 |
| the other five tables | 0.037 | 0.037 | 0.034 | 0.024 |
| Published set, MB per event | 1.959 | 1.888 | 1.604 | 1.436 |

The intermediate files are 4.81 MB per event and the job removed them.

Packaging a second time with zstd in place of Snappy, at the library's default level, changed only the configuration. The fingerprints of all 660 files agree with the published ones, so the decoded content is the same. No Parquet file is byte-identical, as expected with another compression. Packaging took 2.08 node-ms per event against 1.92 in the same job. Both are divided by the events written; the stage result counts 66,000 in place of 65,536.
The decoded content of the compact copy at level 9 is the same as the published files: the fingerprints, which hash the Arrow bytes of every column after sorting by event, agree for all 660 files. No file is byte-identical. As in the first probe, its list columns were written PLAIN with zstd. Its write took 0.036 CPU seconds per event more than the published write, with the same difference between memory and disk as above, so this is no measurement of the cost in packaging.

Both sizes fall inside the predicted ranges.
At 1.44 MB per event the 1e9 events need 1.44 PB.

## Second probe: settings per leaf column (job 63059442)

`compact_copy.py` now gives every setting by leaf path and checks after each write that the encodings in the file metadata include the requested one. Both writes go to memory, and the copy is written to disk afterwards, outside the timing.
Every column of the copy is compared with the original by the bytes of its Arrow form, so NaN and the sign of zero are covered. The probe read the same two chunks as the first, without window or drop, and wrote to CFS. Its log gives the code as 630a1ee with uncommitted changes. The marker does not say which files changed; `compact_copy.py` and the probe role are the same at 630a1ee and at 1046c70.

Fixed settings are those of the first probe, now applied. With the per-column choice, the first file of each table is used. For every leaf, its top-level column is written alone, with this leaf at each candidate encoding and the other leaves of that column at the fixed settings. The smallest is kept for all files of that table. Boolean leaves stay PLAIN. The other candidates are dictionary, PLAIN, byte-stream split, and for integers delta encoding.

| Setting | MB per event | calo_cells | Write CPU, s per event | Published write, s per event |
|---|---|---|---|---|
| fixed, zstd 3 | 1.543 | 0.751 | 0.023 | 0.017 |
| fixed, zstd 9 | 1.502 | 0.734 | 0.046 | 0.017 |
| per column, zstd 9 | 1.308 | 0.617 | 0.041 | 0.017 |
| per column, zstd 15 | 1.301 | 0.614 | 0.112 | 0.016 |

In all 20 files of every setting, every column has the same Arrow bytes as the original, and every requested encoding is in the metadata.
The choice was made on the first chunk. The second chunk played no part in the choice. At level 9 it shrinks by a similar ratio, 0.668 against 0.672.
In calo_cells the choice is byte-stream split for the cell id, the energy, the time and both contribution lists, dictionaries for x and y, and PLAIN for z. Byte-stream split of the 64-bit cell id alone saves 34 MB per 1,000 events against a dictionary.

The fixed settings at level 9 give 1.502 MB per event, 0.2% more than the first probe. Their gains and losses against PLAIN nearly cancel on these files: in calo_cells byte-stream split is smaller for energy and time and larger for the positions. The per-column choice at level 9 needs 0.024 CPU seconds per event more than the published write, and the choice itself 140 CPU seconds per table set, once.

At level 9 the held-out second chunk has a ratio of 0.668 between the compact and published sizes. Applied to the published set with window and drop it gives an estimated 1.26 MB per event, 1.26 PB for 1e9 events. Both chunks together give 1.27. The next section measures it on the window files.

## Per-column choice on the files with window and drop (job 63061524)

The storage job ran again with the per-column choice at zstd level 9 and without the second packaging. The Geant4 files were in the node's /tmp. The intermediate files of the stages and the output were on CFS, and the job removed them after its checks.

| Table | Published | Compact copy, per column |
|---|---|---|
| reco/calo_cells | 0.887 | 0.609 |
| truth/particles | 0.465 | 0.317 |
| reco/tracker_hits | 0.181 | 0.124 |
| truth/tracker_simhits | 0.160 | 0.120 |
| reco/calo_clusters | 0.158 | 0.059 |
| the other five tables | 0.037 | 0.021 |
| Total, MB per event | 1.888 | 1.251 |

The fingerprints of all 660 files of the copy agree with the published files, and every chosen encoding is in the metadata. The copy needs 0.027 CPU seconds per event more than the published write, both to memory.
At 1.251 MB per event the 1e9 events need 1.25 PB.

The prediction was posted on the pull request before the job. The measured total is inside its range of 1.20 to 1.32 MB per event. The calo_cells value matches its 0.61.
It also said the published files would have the same checksums as job 63036793. They do not: all 660 files differ, generator particles included. Since the fingerprints sort by event id, a change of row order alone would not change them; a different assignment of events to ids would. A possible cause is that Geant4 hands out the 1,024 events to its threads one at a time, so each run can write them in another order. This is not checked.
The published size agrees with job 63036793 to 0.011%. The stage times of this job are not comparable with the ledger, because the files were on CFS.
