# Vertex table for truth/particles, cell indices for calo_clusters, and the precision options

Two more lossless layouts, measured together with a study of keeping fewer mantissa bits, which is for Daniel's decision and changes nothing. The reference is the compact copy with the per-column choice on the two chunks (2,000 events) of jobs 63065583 and 63068247. With calo_cells and truth/particles in their earlier new layouts it is 1.111 MB per event.

## Layouts

truth/particles (`bench/chain/particles_v2.py`, on top of the three computed columns):

- The production vertex (vx, vy, vz, time) is stored once per event in a vertex table: the distinct bit patterns of the four values, in order of first appearance. Each particle keeps its index into the table.
- Each endpoint is an index to the first table entry with the same x, y, z bit patterns, or -1. For -1 the endpoint is kept in separate columns, in particle order.
- The reader rebuilds the columns and then encodes them again with the writer's function. It refuses the file unless the stored vertex columns are exactly what the writer would produce, which covers repeated table entries, unused entries and indices out of range.

calo_clusters (`bench/chain/calo_clusters_v2.py`):

- Each cell id of a cluster is stored as the index of the first cell of the same event in calo_cells with that id, or -1 with the id kept in a separate column.
- The reader needs the event_id and cell_id columns of the calo_cells file of the same events: the published file, or the file stored by `calo_cells_v2.py`, which keeps both columns unchanged. The file metadata holds the SHA-256 of those two columns, and the reader refuses calo_cells with another hash or other events. It also checks that the indices are the writer's form for the decoded ids.

Both use the schema, metadata, validation and nullability checks of `calo_cells_v2.py`. Tests: `test_particles_v2.py` (27) and `test_calo_clusters_v2.py` (13), all passing in the image.

## Precision study

`bench/chain/precision.py` rounds float32 columns to nearest, ties to even, keeping m of the 23 mantissa bits. The study uses the three values of m in the table below. NaN and infinities stay as they are. For each version it writes the column alone with zstd level 9 under three encodings and keeps the smallest. It reports the MB per event saved and the largest relative error. For calo_cells energy it also reports the change of the cell energy sum of each cluster, and for the contributions the change of their sum per cell. It runs on the first chunk (1,000 events) and writes only its result.

## Prediction

| | Reference, MB per event | Predicted |
|---|---|---|
| truth/particles | 0.294 | 0.255 to 0.265 |
| calo_clusters | 0.059 | 0.037 to 0.045 |
| all tables | 1.111 | 1.045 to 1.065 |

For the precision study, the largest relative error is predicted to equal the rounding bound 2^-(m+1), and the cluster sums to change by less than that bound.

| Mantissa bits kept | Rounding bound |
|---|---|
| 16 | 7.6e-6 |
| 13 | 6.1e-5 |
| 10 | 4.9e-4 |

The vertex and cluster figures come from a run of the probe script on 16 events on the login node, with the script not committed. There the vertex table held 69% as many entries as there are particles. 21% of the endpoints matched an entry. The cell indices took 1.3 bytes per reference.

## Window and electron drop

The ratio with window and drop is unmeasured on the new layouts, and the probe cannot measure it. No published files with window and drop are left: job 63061524 removed its outputs after its checks, and making new ones needs the Geant4 chain.

## Probe

One regular node (`bench/jobs/calo_probe_role.sh` through `wp8_job.sh`), with the dry pass as the job's first step and output on CFS removed after the checks. The reference compact copy is taken from job 63068247 (same chunks, same code for that step). The job then builds the position table and calo_cells in its new layout, then truth/particles and calo_clusters in theirs, each read back and compared with the published table. calo_clusters is read back with the stored calo_cells files. The job ends with the precision study and the total.

## Result, job 63069361

Code a18048b, results in `results/storage-2026-12-12/63069361/`. The dry pass ran first on the compute node and passed. Every file of the three tables was read back identical to the published table. The role printed its last line at the time limit: the job state is TIMEOUT, with all results written.

| | Reference, MB per event | Predicted | Measured |
|---|---|---|---|
| truth/particles | 0.294 | 0.255 to 0.265 | 0.275 |
| calo_clusters | 0.059 | 0.037 to 0.045 | 0.043 |
| all tables | 1.111 | 1.045 to 1.065 | 1.077 |

The truth/particles figure is above the predicted range. On 2,000 events the vertex table holds 73% as many entries as there are particles, and 17% of the endpoints match an entry. The prediction assumed more endpoints equal to a vertex, from the share of particles with daughters whose endpoint is a daughter's vertex. Every cluster cell id was found in calo_cells, so cell_ids_fix is empty.

### Precision options

MB per event saved by rounding, on the first chunk (1,000 events), against the published 23-bit column:

| Columns | 16 bits | 13 bits | 10 bits |
|---|---|---|---|
| calo_cells contrib_energies | 0.043 | 0.064 | 0.081 |
| calo_cells energy | 0.026 | 0.039 | 0.049 |
| calo_cells time | 0.011 | 0.023 | 0.034 |
| particles px, py, pz | 0.020 | 0.029 | 0.037 |
| particles vx, vy, vz | 0.017 | 0.026 | 0.032 |
| particles endpoint x, y, z | 0.018 | 0.027 | 0.035 |
| all of the above | 0.134 | 0.207 | 0.267 |

Errors:

| | 16 bits | 13 bits | 10 bits |
|---|---|---|---|
| largest relative error, normal values | 7.6e-6 | 6.1e-5 | 4.9e-4 |
| cluster cell energy sum, largest relative change | 6.9e-6 | 4.9e-5 | 3.8e-4 |
| cluster cell energy sum, median relative change | 4.5e-7 | 3.6e-6 | 2.9e-5 |
| contributions summed per cell, largest relative change | 7.6e-6 | 6.1e-5 | 4.9e-4 |
| calo_cells time, largest absolute error (ns) | 6.1e-5 | 4.9e-4 | 3.9e-3 |
| particles vz, largest absolute error (mm) | 3.75 | 27 | 174 |

The largest relative error of every column equals the rounding bound, except for px and py. There it is 1.0, from a few subnormal values below 1e-37 GeV, on quarks and gluons. Their absolute error is below 1e-44 GeV. The particle savings are measured on the published columns. With the vertex table the vertex and endpoint columns hold fewer values, so the saving there would be smaller. The large vz errors are on values far from the detector, since the error grows with the value.
