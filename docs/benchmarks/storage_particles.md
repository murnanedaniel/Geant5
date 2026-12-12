# truth/particles without the columns that follow from others

truth/particles is the second largest published table. Three of its columns can be computed from other columns of the same table. This page gives a lossless layout without them, the prediction of its size, and the probe that measures it.

The layout and the reader are in `bench/chain/particles_v2.py`. They reuse the schema and metadata checks of `bench/chain/calo_cells_v2.py` ([calo_cells](storage_calo_cells.md)).

## Layout

- energy is not stored. The reader computes float32(sqrt(px² + py² + pz² + mass²)) in double precision from the float32 columns.
- parent_id is not stored. The reader takes the first entry of parent_ids, or -1 for a particle without parents.
- daughter_ids is not stored. For each particle the reader collects the particle_id of every particle in the same event that names it in parent_ids, in particle order. Parent ids that match no particle of the event are skipped.
- For each of the three, the file keeps per event the indices of the particles where the computed value differs from the published one, and the published values there. For energy the comparison is on the bit pattern. The reader applies these after computing, so a file that `to_v2` accepted returns the published values.
- All other columns are stored unchanged. The writer and reader checks of the calo_cells layout apply here too: the exact published schema, full Arrow validation, nullability, the encoded schema in the file metadata, and the footer checks in `read_particles`. The reader also refuses corrections beyond the particles of their event, indices that do not rise, and corrections equal to the computed value.

On 30 published events (211,179 particles) the three columns needed no correction, and the reader returned the published table exactly. `bench/chain/test_particles_v2.py` holds 21 tests: round trips with and without corrections, and the refusals of writer and reader.

## Perigee d0 and z0

These two columns are not in the plan. The ROOT particle writer of tracking computes them by propagating each charged particle in the magnetic field with a Runge-Kutta stepper, from the double-precision simulated state, to the perigee at the origin ([perigee](perigee.md)). Neutral particles are extrapolated in a straight line, also from the double-precision state. The published float32 columns do not hold that state. We checked 57,094 particles with a perigee in 20 events. A straight line from the published vertex and momentum gave the published d0 bit for bit for 49% of them, and z0 for 56%.

## Prediction

The reference is the compact copy of all tables with the per-column choice at zstd level 9, on the same two chunks (2,000 events) as the [calo_cells](storage_calo_cells.md) probe. There truth/particles is 0.335 MB per event. In the per-column trial on the first chunk, the three columns take 0.0245 (energy), 0.0065 (parent_id) and 0.0098 (daughter_ids) MB per event.

| | Predicted, MB per event |
|---|---|
| truth/particles | 0.294, between 0.290 and 0.298 |
| the six correction columns | below 0.0005 |
| all tables, with calo_cells and truth/particles in the new layouts | 1.111, between 1.105 and 1.117 |

The corrections are predicted to cover fewer than 0.1% of the particles. The total is predicted from the measured 1.152 with calo_cells in its new layout, minus the three columns.

## Probe

One regular node, output on CFS, removed after the checks (`bench/jobs/calo_probe_role.sh`, run through `wp8_job.sh`):

1. the compact copy of all tables with the per-column choice, as the reference;
2. the position table and calo_cells in its new layout, as in job 63065583;
3. truth/particles in the new layout with its own per-column choice, read back with `read_particles` and compared with the published table column by column;
4. the total of all tables with both new layouts (`bench/chain/storage_total.py`).
