# Exact speedups: the three patches together

WP2. Measured on 2026-12-09 in the pinned image on Perlmutter CPU nodes. The three exact patches of
`stack/patches` in one build:

- `dd4hep/truth-handler-path-compression.patch` ([page](exact_truth_handler.md)),
- `dd4hep/sd-collection-id-cache.patch` ([page](exact_sd_collection_id.md)),
- `geant4/hadronic-xs-material-cache.patch` ([page](exact_xs_cache.md)).

The candidate is Geant4 11.3.2 rebuilt with the cross-section patch and DD4hep `a3fdbc43` rebuilt against it
with the two DD4hep patches. The control is both rebuilt from the same sources without the patches. Result files
are in `results/exact-2026-12-08/62916679/`, `62916680/` and `62917637/`.

## The numbers

| Quantity | Value | Where from |
|---|---|---|
| Bit identity against the image build, 256 golden events, one thread, all 37 collections | identical, 0 of 256 events differ | job 62916680 |
| Bit identity at 16 x 8 threads, candidate against control, both with the per-event seeding patch of issue 10 | identical, 0 of 256 events differ | job 62916679 |
| CPU time of the event loop, candidate over control, paired by worker | 0.933 (log ratio -0.070, standard error 0.0014) | job 62916680, 32 workers x 8 events |
| Long run, 16 x 8, 1,024 events per worker, first start to last exit | 14,930 events per node-hour, 241 node-ms per event | job 62916680 |
| Stock image build, the same long run on another node of the same job | 13,945 events per node-hour, 258 node-ms per event | job 62916680 |
| Allocation calls, golden events 2 and 3, one thread | 22.31 million unpatched, 8.46 million patched (-62%) | job 62916680 |
| Bit identity with every 20th secondary suspended once, against the image build and the control | identical, 0 of 256 events differ | job 62917637 |
| Peak memory per process, 4 x 8 threads, 128 events per process, against a control on the same node | +8.6% of the control mean (error 2.3 points, from the spread of 4 processes in one run) | job 62917637 |

## Physics gate

The gate is the one of the single patches (`bench/jobs/exact_role.sh`): three pools side by side, the image build,
the control and the candidate, each 32 one-thread processes x 8 golden events, with a fingerprint per event and
collection. The option `G5_DD4HEP_EXTRA` of the job gives the two DD4hep patches to the candidate side of the
Geant4 role only.

| Check | Job | Result |
|---|---|---|
| One thread, image vs candidate | 62916680 | identical, 256 events, 37 collections |
| One thread, image vs control | 62916680 | identical |
| One thread, control vs candidate | 62916680 | identical |
| 16 x 8 threads on the seeding patch, control vs candidate | 62916679 | identical, 256 events, 37 collections |

The checksums of the three patch files in `gate_inputs.txt` are those of the single-patch gates.

### Suspended tracks

The reference steering never suspends a track as far as we know (the end statuses were not counted), and the truth-handler patch changes the code that follows a
suspended track. Job 62917637 repeated the one-thread gate on the combined build with the suspend test of the
[truth-handler page](exact_truth_handler.md): `bench.py --suspend-test 20` suspends every 20th secondary once in
all three pools.

| Check, every 20th secondary suspended | Job | Result |
|---|---|---|
| One thread, image vs candidate | 62917637 | identical, 256 events, 37 collections |
| One thread, image vs control | 62917637 | identical |
| One thread, control vs candidate | 62917637 | identical |

Each pool suspended 7,077,944 tracks in its 32 workers, and the count of every worker is the same in the three
pools (`suspend_counts.txt` lists the 96 counts). The job built both sides and ran the gate itself, so the checks of
`exact_role.sh` applied: all 32 workers of each pool ended without error, each comparison covers 256 events, and
`gate_inputs.txt` holds the source identities and the three patch checksums. The test was not run with threads.

## Do the savings add up?

The paired timing compares the CPU time of the same events in the control and the candidate pool. If the three
patches act on separate code, the log ratios of the single patches add.

| Patch | Log ratio by worker, candidate over control (s.e.) | Job |
|---|---|---|
| truth handler | -0.0365 (0.0013) | 62906408 |
| collection id | -0.0114 (0.0019) | 62906408 |
| cross-section cache | -0.0203 (0.0012) | 62910750 |
| sum of the three | -0.0682 (0.0026) | |
| the three together, measured | -0.0696 (0.0014) | 62916680 |

The measured saving is 6.7% of the loop CPU time and the sum of the single ones is 6.6%. They agree within the
errors: the difference of the log ratios is 0.0014 with a standard error of 0.0029. An interaction between the
patches smaller than that is not excluded. By event (224 pairs) the measured log ratio is
-0.0664 (0.0010). The control of this job is 0.6% slower than the image build in the same comparison, so against
the image build the candidate saves 6.1%; differences of that size between pools are the floor of the method.

The allocation counts add in the same way.

| Patch | Allocation calls removed, golden events 2 and 3 (million) | Job |
|---|---|---|
| truth handler | 2.17 | 62907997 |
| collection id | 11.68 | 62907997 |
| the three together | 13.85 | 62916680 |

## Long run

Job 62916680 ran the long run of the ledger convention on the candidate, and at the same time on another node on
the stock image build. The layout is 16 processes x 8 threads. Every process simulates all golden events, with
its own seed.

| Build (job 62916680) | Events per node-hour, outer | node-ms per event | In the event loops | CPU-s per event (loop) | Peak RSS, node (GiB) |
|---|---|---|---|---|---|
| stock, image build | 13,945 | 258.2 | 14,345 | 31.11 | 91.7 |
| the three patches | 14,930 | 241.1 | 15,333 | 29.12 | 99.6 |

The combined build needs 6.6% fewer node-ms per event than the stock run of the same job, and 6.4% less CPU per
event in the loop. That is one pair of long runs on two nodes; single pairs have scattered by 1 to 3% in the
single-patch jobs. The paired figure above is the measure of the effect, and the long run is the ledger figure.

The node peak memory is 8.7% higher than stock. The truth-handler patch alone showed 7 to 8% in two long runs
([page](exact_truth_handler.md)). The stock run was on another node, so the next section repeats the comparison
on one node.

## Where the memory goes

Job 62917637 ran four builds side by side on one node (`bench/jobs/memcheck_role.sh`). Each build ran as 4
processes x 8 threads. Every process read the same 128 golden events. Worker k has the seed 3001 + k in every build. The processes of
the four builds share the node by interleaved cores. The builds are:

- control: DD4hep rebuilt without patches, on the Geant4 of the image;
- truth handler: control plus `truth-handler-path-compression.patch`;
- truth handler without the adopt change: the same patch without its hunk in `Geant4Particle.cpp`
  (`bench/jobs/memtest/truth-handler-no-adopt-move.patch`);
- the three patches: the combined build of this page.

| Build | Peak RSS of the 4 processes (MiB) | Mean (MiB) | Against control | Peak of the summed RSS (GiB) |
|---|---|---|---|---|
| control | 4,681, 4,813, 4,858, 5,049 | 4,850 | | 18.93 |
| truth handler | 5,108, 5,219, 5,345, 5,417 | 5,272 | +8.7% (2.1%) | 20.26 |
| truth handler without the adopt change | 4,760, 4,905, 4,972, 5,064 | 4,925 | +1.5% (2.1%) | 19.10 |
| the three patches | 5,104, 5,160, 5,333, 5,466 | 5,266 | +8.6% (2.3%) | 20.24 |

The figure against control is the difference of the two means over the control mean. The error in brackets is
the standard error of that difference from the spread of the four processes of each build, unpaired, in
percentage points. It describes the spread within this run. The job gives no estimate of the variation between
runs. As a rough cross-check, the node used 80.7 GiB above its level before the run and the four pool peaks sum
to 78.5 GiB; the pool peaks need not coincide in time.

The rise comes with the truth-handler patch. The combined build is 6.5 MiB below that patch alone in the mean,
far inside the error, so the collection-id and cross-section patches together add nothing visible here. They
were not measured one by one, and the combined build also has the rebuilt Geant4. Within the truth-handler patch
most of the rise follows one hunk, the change of `Geant4ParticleMap::adopt` from copying the particle map and
the track equivalents to moving them. The two containers are not separated. Without that hunk the build is within the error of the control: +75 MiB with an error of 100 MiB. It is
347 MiB below the full patch, with an error of 94 MiB. In this layout the other changes of the patch, path compression among them, carry at most a
small part of the rise. An interaction between the hunk and the other changes is not excluded.

We did not measure why a move costs memory. A reading consistent with the result: the handler fills the map node
by node during tracking, between short-lived allocations of the same thread. The copy allocates the event's map anew at the end of tracking and frees the scattered nodes, so the allocator
may reuse those regions for the next event. The move keeps the scattered nodes alive until the event is written, which holds the regions
around them. A heap profile would test this.

Dropping the hunk removed most of the rise in this run. Whether it does so at the production layout is not
measured, and neither is its cost in time: the build without the hunk has no
gate and no paired timing, and the timing of this job is not paired. This is one run per build, with four
processes each. The runs are short, 128 events per process. The long run at 1,024 events per worker shows the
same relative rise against a stock run on another node.

## What was not checked

- Bit identity beyond the first 256 golden events.
- Why the adopt change costs memory (no heap profile), and bit identity and timing of the truth-handler patch
  without it.
- The memory comparison with a control at the production layout of 16 x 8 and 1,024 events per worker.
- Physics lists other than `FTFP_BERT`.
- Suspended tracks with threads, and suspension by a physics process: the suspend test uses a test action at one
  thread.
