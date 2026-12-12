# calo_cells without stored positions

calo_cells is the largest published table. In a lossless layout without stored cell positions and with flat contribution lists it is 0.461 MB per event, against 0.617 for the compact copy with the per-column choice. On two chunks without window or drop the compact copy of all tables goes from 1.308 to 1.152 MB per event, 11.9% less.

The layout, the reader and the position table are in `bench/chain/calo_cells_v2.py` ([storage](storage.md) gives the compact copy it starts from).

## Layout

- Positions: x, y, z are not stored. A position table per geometry holds the float32 DD4hep position of each cell id. For each cell the file keeps the difference between the float32 bit patterns of the published value and of the table entry. The difference is zero for nearly all cells, and the reader adds it back, so every published value is returned exactly.
- Contributions: the number per cell, then the particle ids per event as the first id of each cell and the gaps to the next, and the energies per event in the same order.
- The published Arrow schema, with its metadata, is kept in the file metadata.
- The writer refuses tables it cannot store exactly: nulls, ids above 32 bits, ids that do not rise within a cell, and cells missing from the position table.

`read_calo_cells(path, positions)` returns the published table and needs only pyarrow and numpy.

## Probe (job 63065583)

One regular node read the two published chunks still on scratch (2,000 events) and wrote to CFS. It made the compact copy of all tables with the per-column choice at zstd level 9 as the reference, then the position table, then calo_cells in the new layout with its own per-column choice.
Both calo_cells files read back identical to the published files: the schema with metadata, and the Arrow IPC bytes of every column. Every chosen encoding is in the file metadata. The job removed its output after the checks.

The reference split by column comes from the per-column trial on the first chunk, where each column is written alone; its total is the measured 0.617.

| Column group | Reference, MB per event | New layout, MB per event |
|---|---|---|
| x, y, z | 0.149 | 0.0005 as corrections |
| contribution ids | 0.046 | 0.045 (counts and gaps) |
| contribution energies | 0.171 | 0.165 |
| energy, time, cell id and the rest | 0.251 | 0.250 |
| calo_cells | 0.617 | 0.461 |
| All tables | 1.308 | 1.152 |

The DD4hep position is bit-identical to the published one for 99.45% of the cells. By detector the share is between 96.9% and 99.8%, lowest in the HCal endcaps. The differences are one or a few float32 units in the last place.

Writing the new layout takes 0.013 CPU seconds per event against 0.008 for the published write, and the transform 0.008. Reading it back takes 0.012.

The position table for the 36.8 million distinct cells in these 2,000 events is 179 MB. A cell id occurs on average 1.7 times in 2,000 events, so a table for the whole geometry will be larger. It is made once per geometry; its size for all cells is not yet known.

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

The ids gained nothing: they are at most 13 bits, and the per-column choice already stored the original column in about 8 bits per id. The gaps do not help, because 84% of the cells have one contributor and their first id is stored in full. The position share and the table size were predicted from one event, which held too few cells.

Applying the measured change of calo_cells to the files with window and drop gives about 1.10 MB per event. This is an estimate from two chunks without the window.
