# calo_cells without stored positions

calo_cells is the largest published table. In a lossless layout without stored cell positions and with flat contribution lists it is 0.461 MB per event, against 0.617 for the compact copy with the per-column choice. On two chunks without window or drop the compact copy of all tables goes from 1.308 to 1.152 MB per event, 11.9% less. This leaves out the position table. Counted against these 2,000 events alone it would add 0.090 MB per event. The measurements were made with an earlier version of the writer, described below.

The layout, the reader and the position table are in `bench/chain/calo_cells_v2.py` ([storage](storage.md) gives the compact copy it starts from).

## Layout

- Positions: x, y, z are not stored. A position table holds the float32 DD4hep position of each cell id it was built from (here the cells of the input files). For each cell the file keeps the difference between the float32 bit patterns of the published value and of the table entry. The difference is zero for nearly all cells. The reader adds it back. In the tests and in the probe, every file that `to_v2` accepted, read with the same position table, returned the published values with their bit patterns.
- Contributions: the number per cell, then the particle ids per event as the first id of each cell and the gaps to the next, and the energies per event in the same order.
- The published Arrow schema, with its metadata, is kept in the file metadata.
- The file metadata also holds the SHA-256 of the position table it was written with. The reader reads one file at a time, refuses files whose Arrow schema metadata (the Parquet footer also holds the `ARROW:schema` entry, which pyarrow reads) has a repeated key or a key other than the two the writer sets, and refuses a table with another hash. Position tables are made only by `load_positions` or `Positions.make`, and each access returns new array views of immutable bytes, which numpy cannot make writable. The hash protects against reading with another table file. It does not protect against code that changes the object's internals on purpose.
- The writer accepts only the published calo_cells schema: its ten columns in their order and with their types, with 32-bit list offsets. It checks this before it changes anything, then runs the full Arrow validation, which among other checks refuses list offsets that fall. In the transformed columns it refuses nulls, particle ids above 32 bits, ids that do not rise within a cell, more than 65,535 contributions in a cell, energies not parallel to the ids, and cells missing from the position table. It refuses null lists in all list columns. Null event ids, and null values inside the detector, energy and time lists, are stored unchanged. It also refuses nulls in fields the published schema declares not nullable, at every list level, per-cell columns not parallel to cell_id, metadata on any field of the published schema, including an empty mapping, a published schema that does not survive an IPC round trip unchanged (such as a non-native byte order), (field metadata inside the arrays is dropped, since every stored column is cast to a plain stored type), and a published schema with metadata above 1 MiB once encoded, which keeps that entry far below the 100 MB string limit of the Parquet reader.
- The reader also refuses these stored files, which the writer does not produce: Arrow schema metadata with a repeated key or a key the writer does not set, footer key-value metadata that disagrees with the metadata of the Arrow schema stored in the footer, or a repeated key in that stored schema (both checked by `read_calo_cells`; the column types of the stored Arrow schema are not compared, and pyarrow reads the types from the Parquet schema), an encoded published schema that is above 1 MiB, is not canonical base64, or whose decoded bytes differ from the stream the writer makes for the schema it holds, nulls in fields the published schema declares not nullable, per-cell columns (detector, energy, time, the position corrections and the counts) with other event boundaries than cell_id, contribution columns with other event boundaries than the counts, a zero gap inside a cell, and decoded particle ids above 32 bits.

`bench/chain/test_calo_cells_v2.py` holds 88 tests: round trips, including the largest cell id and particle ids 0 and 2^32-1, the reader options, and the refusals of writer, reader and position table, including stored files edited to break event boundaries or id order.

`read_calo_cells(path, positions)` is meant to return, for a file written by `to_v2`, the published table with the list field names and nullability flags of the published schema. In the tests it returned every such file exactly; this is not proven for all inputs. The probe files were written and read back with the writer at 7ebfb39. It needs only pyarrow and numpy.

## Probe (job 63065583)

One regular node read the two published chunks still on scratch (2,000 events) and wrote to CFS. It made the compact copy of all tables with the per-column choice at zstd level 9 as the reference, then the position table, then calo_cells in the new layout with its own per-column choice.
Both calo_cells files read back identical to the published files: the schema with metadata, and the SHA-256 of each column re-serialised as one Arrow IPC stream, which covers the decoded values with their bit patterns. Every chosen encoding is in the file metadata. The job removed its output after the checks.

The reference split by column comes from the per-column trial on the first chunk, where each column is written alone; these sum to 0.616 against the measured 0.617.

| Column group | Reference, MB per event | New layout, MB per event |
|---|---|---|
| x, y, z | 0.149 | 0.0005 as corrections |
| contribution ids | 0.046 | 0.045 (counts and gaps) |
| contribution energies | 0.171 | 0.165 |
| energy, time, cell id and the rest | 0.250 | 0.250 |
| calo_cells | 0.617 | 0.461 |
| All tables | 1.308 | 1.152 |

The DD4hep position is bit-identical to the published one for 99.45% of the cells. By detector the share is between 96.9% and 99.8%, lowest in the HCal endcaps. This job counted exact matches only. The position step now also records the size of the differences, in steps of float32 values with -0 equal to +0, capped at 1,000. Identical bit patterns count as zero steps, and differing ones where either value is NaN or infinite count as 1,000.

Writing the new layout takes 0.013 CPU seconds per event against 0.008 for the published write, and the transform 0.008. Reading it back takes 0.012, with the position table already in memory; loading the table is not included.

The position table for the 36.8 million distinct cells in these 2,000 events is 179 MB. The script builds it from the cells it is given. A table for all cells of the geometry, which production would need so that later files find their cells, has not been made, and its size is not known. Adding cells to a table changes its hash, so a file can only be read with the table it was written with.

## Against the prediction

The prediction was posted on the pull request before the job.

| | Predicted | Measured |
|---|---|---|
| bit-identical positions, all cells | at least 99.5% | 99.45% |
| HCal endcaps | 90 to 96% | 96.9 and 97.7% |
| corrections for x, y, z | 0.003, at most 0.008 | 0.0005 |
| contribution ids | 0.015 to 0.030 | 0.045 |
| contribution energies | 0.150 to 0.171 | 0.165 |
| calo_cells | 0.40 to 0.46 | 0.461 |
| all tables | 1.09 to 1.16 | 1.152 |
| position table | 20 to 60 MB | 179 MB |

In the trial on the first chunk the contribution ids are 2% smaller than in the reference. The job has no run with flat absolute ids, so how this splits between the flat layout and the gaps is not known. The position share and the table size were predicted from one event, which held too few cells.

Applying the measured change of calo_cells to the files with window and drop gives about 1.10 MB per event. This is an estimate from two chunks without the window.

The log of the job gives the code as 7ebfb39 with uncommitted changes. After the job, the snapshot of `bench` and `stack` it ran was compared with the commit: they differ only by Python cache folders (`63065583/snapshot_vs_7ebfb39.txt`). The marker counts untracked files, such as the job's own Slurm output in the checkout. `wp8_job.sh` now ignores untracked files for the marker and saves the diff of tracked files and the list of every untracked and ignored file with each job.

The sizes above come from the writer at 7ebfb39. The current writer stores the same columns and values and adds the hash of the position table to the file metadata; its reader does not read files without that hash.
