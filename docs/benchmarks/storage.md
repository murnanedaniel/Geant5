# Storage per published event

The goal allows 1 PB for 1e9 events, 1 MB per event. This page says what is published, what is intermediate, and how large the published set is.

## What the earlier figures were

The page `hill_climb.md` said 1.76 MB per event as written and about 1.0 MB as a lossless compact copy. Both figures came with the first commit of the repository (ebfb53e) and have no measurement behind them.

The published set is the 10 Parquet tables of the packaging stage, 66 chunks of 1,000 events each. Everything else the chain writes is intermediate and removed after packaging: the ROOT files of digitisation and tracking, the Pandora output and the run tables.
Chain job 62938932 ran without the readout window and the electron drop. Its published set is 128.4 GB for 65,536 events, 1.959 MB per event. This is the "129 GB to write" of the packaging stage in job 62967900. The intermediate files are another 328 GB, 5.0 MB per event, and the Geant4 output another 5 MB per event.

| Table | MB per event |
|---|---|
| reco/calo_cells | 0.894 |
| truth/particles | 0.488 |
| reco/tracker_hits | 0.203 |
| truth/tracker_simhits | 0.179 |
| reco/calo_clusters | 0.158 |
| the other five tables | 0.037 |
| Published set | 1.959 |

## A compact copy on two chunks (probe)

Job 63036369 wrote a compact copy of the two published chunks still on scratch (2,000 events, 20 files, without window or drop).
The copy uses zstd instead of Snappy, byte-stream split without a dictionary for the floating-point columns, and dictionaries for the rest. Every column of every copy was read back and compared with the original, by value and, where a column holds NaN, by the bytes of its Arrow form. No column differs.

| zstd level | MB per event | Write CPU, s per event | Published write, s per event |
|---|---|---|---|
| 3 | 1.555 | 0.023 | 0.017 |
| 9 | 1.499 | 0.051 | 0.018 |
| 15 | 1.490 | 0.160 | 0.018 |

On these files the compact copy is 1.50 MB per event, half a megabyte above the earlier estimate. At level 9 it costs 0.033 CPU seconds per event more than the published write.

## Prediction for the storage job

The storage job makes 16 Geant4 files of 1,024 events with the official options, window and electron drop included. It then runs the stages and packaging, and a compact copy of all 66 chunks at level 9 with the same column check. Written before the job:

- Published set: 1.85 MB per event, between 1.75 and 1.95. The window job wrote 4% less in total than the arm without the window, and the drop removes deep electrons from the calorimeter contributions and the truth record.
- Compact copy: 1.40 MB per event, between 1.30 and 1.50. This applies the ratio of the probe to the published set.
- No column differs.
- Both are above the budget of 1 MB per event. At 1.4 MB the 1e9 events need 1.4 PB.
