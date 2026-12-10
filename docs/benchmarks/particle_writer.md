# The particle writer of the tracking stage

WP2, idea R01 of the [register](../ideas.md). Measured on 2026-12-09 on Perlmutter CPU nodes, on the 16 golden runs of
1,024 events that the [chain page](chain.md) uses, with inputs and outputs on scratch.

A tracking run spends 89% of its thread time in `RootParticleWriter`, which one thread at a time can enter. Nearly all
of that is not writing. For every charged particle the writer propagates the truth helix to the beam line, while it
holds its lock. With that propagation moved in front of the lock, tracking takes 42% less node time at 16 runs per node.
The compared output has the same content. On a packed node the gain is not established yet. A later change makes the
propagation itself cheaper, and is faster on a packed node too when Arrow uses the system allocator ([perigee](perigee.md)).

## Cost of the writer

Job 62932746 ran tracking at the production layout, 16 runs of 16 threads, with three configurations, one per node.

| Particle output | node-ms per event | CPU-s per event | Tables and packaging after it |
|---|---|---|---|
| as in production | 39.3 | 1.00 | run |
| same writer without the helix propagation | 22.4 | 0.62 | fail |
| no `particles.root` | 22.5 | 0.61 | fail |

Without the propagation the stage is as fast as without the file, so the rest of the writer shows no cost in this
comparison. It has one run per configuration, and the second one also leaves out the eleven perigee columns. We put a columnar writer
aside on it; that would need a test with the same columns in both. The propagation with its columns is 38% of the CPU
of the stage. The reco tables and the packaging read `perigee_d0` and `perigee_z0` from
`particles.root`, so the file and the propagation are needed as the chain is today.

## The change

`stack/patches/acts/particle-writer-perigee-outside-lock.patch` is against the ACTS fork at the commit of the
tracking image. `writeT` first computes the perigee parameters of all particles of the event into a local vector, then
takes the lock and fills the tree. The computation reads the configuration, the event context and the particle, and no
other state of the writer. Formulas and the order of particles in an event are unchanged. Events may enter the tree in another
order, as between any two threaded runs. The field provider and the logger are now used by several threads at once. The DD4hep
solenoid field and the default ACTS logger that we run allow this.

For the measurement the patched class is a library in `LD_PRELOAD`, built by `bench/jobs/r01_writer_build.sh`. The
image's ACTS is not rebuilt.

## Result at the production layout

Job 62936865, one node each. Pandora ran once, on the node of the current writer, and feeds both chains of tables.

| Stage, node-ms per event | Current writer | Perigees outside the lock |
|---|---|---|
| Tracking, 16 runs x 16 threads | 40.0 | 23.1 |
| Tables, 16 runs | 13.3 | 13.5 |
| Packaging, 17 chunks | 7.7 | 8.0 |

The CPU of tracking is 1.00 and 1.06 s per event, and the summed peak memory is 148 GiB in both. The fingerprints cover
the tracking outputs except the large EDM4hep file, the tables and the published files. All 490 files agree in content once events
are sorted by number, with the current writer in the same job and with the one in job 62932746. Of the 330 parquet files 250 are also
byte-identical; the other 80 are tracking tables with rows in completion order. ROOT files are compared by their trees, so
histograms are not covered.

Pandora reads `sim_with_tracks.root`, the EDM4hep file of the tracking stage. Job 62938992 compared it between the two
writers for four of the 16 runs. All branches of the four files have the same content.

## Packed node

The chain fills the node by running 64 tracking runs of 4 threads at once. Jobs 62937610 and 62938218 ran the
changed writer at seven layouts and the current writer at the present one, one layout per node. Runs 16 and above
are replicas with other digitisation seeds, as on the chain page.

| Writer, runs x threads | node-ms per event | CPU-s per event | Cores busy | Peak memory, sum of RSS (GiB) |
|---|---|---|---|---|
| current, 64 x 4 | 17.0 | 2.13 | 84% | 285 |
| changed, 32 x 4 | 15.5 | 1.05 | 56% | 148 |
| changed, 32 x 8 | 14.5 | 1.32 | 75% | 205 |
| changed, 32 x 16 | 14.5 | 1.34 | 76% | 295 |
| changed, 40 x 8 | 14.2 | 1.57 | 90% | 254 |
| changed, 48 x 4 | 13.8 | 1.39 | 82% | 220 |
| changed, 48 x 8 | 16.6 | 2.56 | 103% | 303 |
| changed, 64 x 4 | 17.5 | 2.84 | 106% | 286 |

Both writers ran at 64 runs of 4 threads, the present layout. There the change gives nothing, since the node is already
full. With the changed writer fewer runs are faster, because the CPU per event rises steeply once the cores are full.
The fastest run of the scan is at 48 x 4. It needs 65 GiB less memory than the current writer at the present
layout, and the ledger has it as an observed row.

This does not establish a packed gain. The 13.8 is the best of seven single runs, and the current writer did not run at 48 x 4. A repeat of both writers
at both layouts on several nodes would settle it. Each such pool writes about 0.4 to 0.5 TB to scratch, which is
over its quota now, so the repeat waits. Until then the chain total keeps the 16.9 node-ms of the chain page.

The tracking files of the 16 golden runs, 240 in all, are identical in content to those of the current writer at the
production layout. This holds for every row of the table. The parquet files of the tracking stage differ in their bytes, since threaded runs write rows in completion
order. The [chain page](chain.md) describes this.

## What was not checked

- `sim_with_tracks.root` of the other 12 runs, and of the packed layouts.
- Pandora did not run on the output of the changed writer. Its input is the same for the four runs above. Also, the tables and packaging ran only on that of the
  production layout.
- Pileup 200, where an event has many more particles.
- Each layout ran once.
