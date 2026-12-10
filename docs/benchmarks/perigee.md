# The perigee in the particle writer

The ROOT particle writer of tracking computes the perigee of every charged truth particle. We cut this from 67 to 22 µs per
particle, and all outputs that we compared keep their content. On a full node the new writer alone gives no clear gain. Together with
another memory allocator for Arrow, tracking takes 4.35 node-ms per event instead of 8.21.

This is target 2 of the [list after Geant4](after_geant4_targets.md). The earlier change to this writer is on the
[particle writer page](particle_writer.md).

## Where the time went

The packaged particle table needs `perigee_d0` and `perigee_z0` for every particle, and each perigee was computed once. So
no calculation could be dropped. We recorded all 120,298 charged particles of 24 events and replayed them.

| Start of the particle | Share of particles | Share of time |
|---|---|---|
| Inside the 3 T field | 17.3% | 2.5% |
| In the 0.5 T shell | 1.5% | 0.8% |
| Outside the field | 81.3% | 96.7% |

Nearly all of the time goes to particles that start outside the field. Many of them are propagated back through the field, miss
the beam line and leave on the other side. There the track is a straight line and the result is already fixed. The
stepper still went on for about 255 steps, until the coordinates overflowed. The stored d0 and z0 are then NaN.

## The change

Three things, all in the ACTS fork (`stack/patches/acts/particle-writer-direct-perigee.patch`):

1. The propagation stops once a particle has left the field for good. It then stores what the overflow gave, which is NaN for
   the position and the exit direction for the angles.
2. The stepping loop is written out for a line along z, with the same steps in the same order. The line is
   intersected once per step and not twice.
3. The field comes from the constant regions of the solenoid. Within 1 mm of a boundary the original provider is used.

| Replay of the 120,298 particles, one thread | µs per particle |
|---|---|
| Before | 67.3 |
| Field from the regions | 57.2 |
| Written-out loop | 40.5 |
| All three | 21.9 |

We didn't build the closed-form helix, since this route keeps the stored values. How much it could still save isn't measured.
Most of the remaining steps are inside the field, also for particles that start outside.

## Full node

The layout is that of the chain, 64 runs of 4 threads, with 1,024 events per run. Jobs 62949502 and 62950219 each used
two nodes. Inputs were on scratch and outputs in the memory of the node. The two nodes ran the variants in opposite order.

| Writer | Arrow allocator | node-ms per event, each run | Mean | CPU, node-ms | System time per run (s) |
|---|---|---|---|---|---|
| current | mimalloc (as today) | 7.83, 8.13, 8.83, 8.05 | 8.21 | 6.25 | 35 to 194 |
| current | system | 7.60, 7.67 | 7.64 | 5.51 | 17 |
| new | mimalloc (as today) | 8.66, 7.09, 8.05, 7.56 | 7.84 | 9.95 | 396 to 725 |
| new | system | 4.42, 4.27 | 4.35 | 4.53 | 25 |

The new writer gives its gain only with the other allocator. With the current writer the threads of a run wait for each other at its lock. We posit that with the
new one they get to the Arrow converters and the Parquet writer together, and that mimalloc, the default of Arrow in
this image, handles this badly. With the new writer the three large
converters took 635 s in one run with mimalloc, and 36 s with the system allocator (thread time of run 0 on the first node of the second job).
With `ARROW_DEFAULT_MEMORY_POOL=system` most of the system time is gone. The tables and packaging stages of the chain already use this setting.

This may also be why the earlier change (perigees outside the lock) made the packed chain slower. We didn't
test that one with the system allocator.

The 4.35 isn't a chain result yet. In the chain, tracking took 9.47 with its outputs on scratch. The total stays as it is until
the chain is repeated with both changes, which waits for space on scratch.

## Check of the outputs

- On 64 events with 452,836 particles, all 40 branches of `particles.root` have the same bits, NaN patterns included.
- On the full node, the 1,024 output files of all 64 runs have the same content for the four variants, once events are
  sorted by number. Histograms aren't compared.
- In the replay, 1,849 of 1.3 million values differ in double precision. All are the same after rounding to the stored
  float. We stop only particles that have left the field, and their d0 and z0 are NaN before and after. For the angles and the momentum, which the published
  tables don't use, a difference in the last bit of the float is possible in principle.

## Limits

- The regions are compared with the field provider at about 1,400 points per event, under the lock. If one differs, the provider is
  used everywhere. This is meant for a field like that of the OpenDataDetector. A field map with a small local deviation could pass the
  test, so a configuration switch is needed before other detectors use this.
- Particles close to the limit of 1,000 steps aren't stopped early, since the old code could fail there. In the replay the overflow took 253 to 258 steps,
  and the reserve is 400. This is measured for these particles and not a proven bound.
- The new class was preloaded into the tracking image. ACTS wasn't rebuilt with it.
- Pandora, tables and packaging didn't run on these outputs. Their inputs have the same content.
- Only ttbar without pileup.

To build and run: `bench/jobs/r01_writer_build.sh <dir> particle-writer-direct-perigee`, then `bench/jobs/particle_writer_role.sh` as a role
of `bench/jobs/wp8_job.sh`. The timings are in `results/perigee-2026-12-10`.
