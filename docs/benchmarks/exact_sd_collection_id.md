# Exact speedup: the collection lookup at every hit

WP2, candidate 2, from issue 22. Measured on 2026-12-08 in the pinned image on Perlmutter CPU nodes. The patch is
[`stack/patches/dd4hep/sd-collection-id-cache.patch`](https://github.com/murnanedaniel/Geant5/blob/main/stack/patches/dd4hep/sd-collection-id-cache.patch),
applied to DD4hep `a3fdbc43` (the `colliderml` fork) by `stack/patch_source.sh`. Result files are in
`results/exact-2026-12-08/`.

## The numbers

| Quantity | Value | Where from |
|---|---|---|
| Bit identity against the image build, 256 golden events, one thread, all 37 collections | identical, 0 of 256 events differ | job 62906408 |
| Bit identity at 16 x 8 threads, candidate against control, both with the per-event seeding patch of issue 10 | identical, 0 of 256 events differ | job 62906408 |
| CPU time of the event loop, patched over unpatched DD4hep (both from source), paired by worker | 0.989 (log ratio -0.011, standard error 0.0019) | job 62906408, 32 workers x 8 events |
| The same, paired by event | log ratio -0.011, standard error 0.0008 | 224 events |
| Allocation calls, golden events 2 and 3, one thread | 22.31 million unpatched, 10.63 million patched (-52%) | job 62907997 |
| Long run, 16 x 8, 1,024 events per worker, first start to last exit | 14,032 events per node-hour, 257 node-ms per event | job 62907997 |
| Stock image build, the same long run on another node of the same job | 13,965 events per node-hour, 258 node-ms per event | job 62907997 |

These figures are for the patch as it is after review. The sections from "Physics gate" to "Long run" describe the
first version of the patch and its jobs; "After review" repeats every measurement on the present patch.

## Where the cost was

For every hit, the DD4hep sensitive action asks for its hits collection with
`Geant4SensDetActionSequence::collection(which)`. In DD4hep `a3fdbc43` that function calls
`m_detector->GetCollectionID(which)`, which is Geant4's `G4VSensitiveDetector::GetCollectionID(int)`:

```cpp
return G4SDManager::GetSDMpointer()->GetCollectionID(SensitiveDetectorName + "/" + collectionName[i]);
```

`G4HCtable::GetCollectionID(const G4String&)` then builds the string "detector/collection" once more for every
registered collection to compare it (Geant4 11.3.2, `source/digits_hits/detector/src/G4HCtable.cc`). The names are
longer than the 15 characters of the short-string buffer, so each of these strings is a heap allocation. In the
telemetry this lookup is 53% of all allocation calls of the event loop, about 7 million per event. Its CPU cost is
0.9% of the loop (issue 22).

The id of a collection does not change after the sensitive detectors are registered.
`Geant4SensDetActionSequence::begin()` already asks for it once per collection at the start of every event, to hand
the new collection to Geant4.

## The change

`begin()` empties a new member, `std::vector<int> m_collectionIDs`, at the start of every event and appends each id
right after its collection is registered with Geant4; `collection()` uses the stored id. For an index without a
stored id, `collection()` asks Geant4 as before. So while the collection factories run, a call for a collection that
is not registered yet fails as it does in stock. (The first version sized the vector before the factories ran, so
such a call could have received the collection at id 0; review by Astra.) The value used is the
same integer either way. The sequence objects are per worker thread in DDG4, like the `m_hce` pointer that `begin()`
already sets, so the member needs no locking.

The member changes the layout of `Geant4SensDetActionSequence`, so DD4hep and the detector plugin are rebuilt
(`stack/build_dd4hep.sh` does both). The benchmark plugin does not use this class.

## Physics gate

The gate and the timing are the ones of the truth-handler page ([exact_truth_handler.md](exact_truth_handler.md)):
three pools side by side (image build, unpatched control, candidate), each 32 one-thread processes x 8 golden events,
fingerprints of all collections compared event by event.

| Job | image vs candidate | image vs control | control vs candidate |
|---|---|---|---|
| 62884802 | identical (256 events, 37 collections) | identical | identical |
| 62885738 | identical (256 events, 37 collections) | identical | identical |

### With threads

PR 25 added a DD4hep patch (`stack/patches/dd4hep/0001-event-seed-per-thread.patch`) with which runs of the golden
steering are bit-identical across thread layouts. On top of it we compared control and candidate at the production
layout in job 62892183: 16 processes x 8 threads each, side by side on one node, with the per-worker input slices of
`bench.py`. Both sides carry the seeding patch (`base_patches.txt`, `patch_apply*.log`). The 256 events are
identical in all 37 collections. This check is against the control and not the image build, because the seeding patch
changes the random streams.

## Paired timing

| Pair (job 62885738) | Loop CPU ratio | Log ratio by worker (s.e.) | Log ratio by event (s.e.) |
|---|---|---|---|
| control over image | 0.998 | -0.0024 (0.0016) | -0.0024 (0.0006) |
| candidate over control | 0.998 | -0.0018 (0.0018) | -0.0019 (0.0007) |
| candidate over image | 0.996 | -0.0042 (0.0017) | -0.0043 (0.0007) |

The CPU saving is not resolved. The by-event standard error is small, but between pools on one node we see
differences of up to about 1% that have nothing to do with the build (the truth-handler page lists them), so a
difference of 0.2% says nothing. That is in line with the 0.9% the lookup cost in the telemetry. The first gate job
(62884802) gave 7% because its candidate pool ran alone on the second socket; that layout was replaced.

## Long run

In job 62888074 (interactive QOS) we ran the long run of the ledger convention on the patched build, and at the same
time on another node on the stock image build. The layout is 16 processes x 8 threads. Every process simulates all
golden events, with its own seed.

| Build (job 62888074) | Events per node-hour, outer | node-ms per event | In the event loops | CPU-s per event (loop) | Peak RSS, node (GiB) |
|---|---|---|---|---|---|
| stock, image build | 14,089 | 255.5 | 14,391 | 30.92 | 91.7 |
| collection-id patch | 13,735 | 262.1 | 14,303 | 31.10 | 91.8 |
| ledger value of the stock long run (job 62876519) | 13,963 | 257.8 | 14,379 | 31.02 | 90.7 |

The patched run is 2.5% slower than the stock run outer and 0.6% slower in the loop. The paired timing, with both
builds on the same node and the same events, gives a 0.2% gain that is not resolved. We read the long-run difference
as the difference between two nodes and between two tails (the outer figure waits for the last of 16 workers), not as
an effect of the patch: in the same job the truth-handler candidate ran 2.9% faster, in line with its paired 3.0%,
so single long runs resolve effects of a few percent and not this one. The row goes in the ledger because it is a
measured long run with the gate passed; it is not evidence that the patch slows anything.

What the patch does measurably is remove half of the allocation calls: 11.7 million fewer for golden events 2 and 3
(one thread, the allocation counter of the telemetry work, run as the difference of a 4-event and a 2-event run so
that start-up cancels). The telemetry attributed 53% of the calls to this lookup; we measure 52%.

## After review

The patch changed in review: the ids are now appended as each collection is registered (see "The change"). Every
measurement was repeated on the present patch file (checksum in `patch.sha256` of each job).

| Check | Job | Result |
|---|---|---|
| One thread, image vs candidate, image vs control, control vs candidate | 62906408 | identical, 256 events, 37 collections |
| 16 x 8 threads on the seeding patch, control vs candidate | 62906408 | identical, 256 events, 37 collections |

| Pair (job 62906408) | Loop CPU ratio | Log ratio by worker (s.e.) | Log ratio by event (s.e.) |
|---|---|---|---|
| control over image | 0.995 | -0.0048 (0.0017) | -0.0051 (0.0007) |
| candidate over control | 0.989 | -0.0114 (0.0019) | -0.0107 (0.0008) |
| candidate over image | 0.984 | -0.0162 (0.0017) | -0.0158 (0.0007) |

| Build (job 62907997) | Events per node-hour, outer | node-ms per event | In the event loops | CPU-s per event (loop) | Peak RSS, node (GiB) |
|---|---|---|---|---|---|
| stock, image build | 13,965 | 257.8 | 14,315 | 31.04 | 91.9 |
| collection-id patch | 14,032 | 256.5 | 14,485 | 30.79 | 91.9 |

The paired figure is now a 1.1% saving, where the first version gave 0.2%. The code that runs at every hit is the
same in both versions, so we do not read this as a change of the patch. Pools on one node differ by up to about 1%, and the telemetry put the lookup at 0.9% of the loop. A saving of about 1% is plausible and not
established. The long run is 0.5% faster than stock outer and 1.2% in the loop, inside the node-to-node spread.

The allocation count of golden events 2 and 3 repeats: 22.31 million calls unpatched, 10.63 million patched.

## Upstream

DD4hep: the change is in upstream code (`Geant4SensDetAction`). Geant4 could make the same lookup cheap for every
user, for example by comparing the two parts of the name without building strings in `G4HCtable`, or by caching the
id in `G4VSensitiveDetector`. Nothing has been sent, and decision 0006 limits pull requests to the forks we own.

## What was not checked

- The size of the CPU saving: two paired measurements give 0.2% and 1.1%, both at or below what the method resolves.
- Other DDG4 sensitive actions that do not go through `collection()`; the reference steering uses only ones that do.
- Bit identity beyond the first 256 golden events.
- Whether fewer allocations lower the memory or the time of multithreaded runs, where all threads share the allocator.
