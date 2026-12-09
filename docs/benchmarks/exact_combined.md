# Exact speedups: the three patches together

WP2. Measured on 2026-12-09 in the pinned image on Perlmutter CPU nodes. The three exact patches of
`stack/patches` in one build:

- `dd4hep/truth-handler-path-compression.patch` ([page](exact_truth_handler.md)),
- `dd4hep/sd-collection-id-cache.patch` ([page](exact_sd_collection_id.md)),
- `geant4/hadronic-xs-material-cache.patch` ([page](exact_xs_cache.md)).

The candidate is Geant4 11.3.2 rebuilt with the cross-section patch and DD4hep `a3fdbc43` rebuilt against it
with the two DD4hep patches. The control is both rebuilt from the same sources without the patches. Result files
are in `results/exact-2026-12-08/62916679/` and `62916680/`.

## The numbers

| Quantity | Value | Where from |
|---|---|---|
| Bit identity against the image build, 256 golden events, one thread, all 37 collections | identical, 0 of 256 events differ | job 62916680 |
| Bit identity at 16 x 8 threads, candidate against control, both with the per-event seeding patch of issue 10 | identical, 0 of 256 events differ | job 62916679 |
| CPU time of the event loop, candidate over control, paired by worker | 0.933 (log ratio -0.070, standard error 0.0014) | job 62916680, 32 workers x 8 events |
| Long run, 16 x 8, 1,024 events per worker, first start to last exit | 14,930 events per node-hour, 241 node-ms per event | job 62916680 |
| Stock image build, the same long run on another node of the same job | 13,945 events per node-hour, 258 node-ms per event | job 62916680 |
| Allocation calls, golden events 2 and 3, one thread | 22.31 million unpatched, 8.46 million patched (-62%) | job 62916680 |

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
([page](exact_truth_handler.md)), so the increase is consistent with that patch. It is not isolated here either: no
control build ran on the same node.

## What was not checked

- Bit identity beyond the first 256 golden events.
- The memory increase on one node with a control build.
- Physics lists other than `FTFP_BERT`.
- Runs that suspend tracks. The suspend test of the truth-handler patch was not repeated for the combined build.
