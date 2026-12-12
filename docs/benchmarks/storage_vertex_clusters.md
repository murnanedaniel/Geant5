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

Both use the schema, metadata, validation and nullability checks of `calo_cells_v2.py`. Tests: `test_particles_v2.py` (26) and `test_calo_clusters_v2.py` (11), all passing in the image.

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

The probe cannot measure the ratio with window and drop on the new layouts. No published files with window and drop are left: job 63061524 removed its outputs after its checks, and making new ones needs the Geant4 chain.

## Probe

One regular node (`bench/jobs/calo_probe_role.sh` through `wp8_job.sh`), with the dry pass as the job's first step and output on CFS removed after the checks. The reference compact copy is taken from job 63068247 (same chunks, same code for that step). The job then builds the position table and calo_cells in its new layout, then truth/particles and calo_clusters in theirs, each read back and compared with the published table. calo_clusters is read back with the stored calo_cells files. The job ends with the precision study and the total.
