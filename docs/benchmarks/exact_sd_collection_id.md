# Exact speedup: the collection lookup at every hit (issue 22)

WP2, candidate 2. Measured on 2026-12-08 in the pinned image on Perlmutter CPU nodes. The patch is
[`stack/patches/dd4hep/sd-collection-id-cache.patch`](https://github.com/murnanedaniel/Geant5/blob/main/stack/patches/dd4hep/sd-collection-id-cache.patch),
applied to DD4hep `a3fdbc43` (the `colliderml` fork) by `stack/patch_source.sh`. Result files are in
`results/exact-2026-12-08/`.

## The numbers

| Quantity | Value | Where from |
|---|---|---|
| Bit identity against the image build, 256 golden events, one thread, all 37 collections | identical, 0 of 256 events differ | jobs 62884802 and 62885738 |
| CPU time of the event loop, patched over unpatched DD4hep (both from source), paired by worker | 0.998 (log ratio -0.0018, standard error 0.0018) | job 62885738, 32 workers x 8 events |
| The same, paired by event | log ratio -0.0019, standard error 0.0007 | 224 events |
| Allocation calls, events 2 and 3 of the golden file | MALLOC_SD | MALLOC_JOB |
| Long run, 16 x 8, 1,024 events per worker | LONGRUN_CANDIDATE | LONGRUN_JOB |
| Stock long run in the same job | LONGRUN_STOCK | |

## Where the cost was

For every hit, the DD4hep sensitive action asks for its hits collection with
`Geant4SensDetActionSequence::collection(which)`. In DD4hep `a3fdbc43` that function calls
`m_detector->GetCollectionID(which)`, which is Geant4's `G4VSensitiveDetector::GetCollectionID(int)`:

```cpp
return G4SDManager::GetSDMpointer()->GetCollectionID(SensitiveDetectorName + "/" + collectionName[i]);
```

`G4HCtable::GetCollectionID(const G4String&)` then builds the string "detector/collection" once more for every
registered collection to compare it (Geant4 11.3.2, `source/digits_hits/detector/src/G4HCtable.cc`). The names are
longer than the 15 characters of the short-string buffer, so each of these strings is a heap allocation. The
telemetry counted 53% of all allocation calls of the event loop here, about 7 million per event, and 0.9% of the CPU
time (issue 22).

The id of a collection does not change after the sensitive detectors are registered.
`Geant4SensDetActionSequence::begin()` already asks for it once per collection at the start of every event, to hand
the new collection to Geant4.

## The change

`begin()` keeps the ids it looks up in a new member, `std::vector<int> m_collectionIDs`, and `collection()` uses them.
If `collection()` is called for an index that `begin()` has not seen, it asks Geant4 as before. The value used is the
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

## Long run (ledger convention)

LONGRUN_SECTION

## Upstream

DD4hep: the change is in upstream code (`Geant4SensDetAction`). Geant4 could make the same lookup cheap for every
user, for example by comparing the two parts of the name without building strings in `G4HCtable`, or by caching the
id in `G4VSensitiveDetector`. Nothing has been sent.

## What was not checked

- Whether the CPU saving is above zero: it is below what the paired timing can resolve.
- Other DDG4 sensitive actions that do not go through `collection()`; the reference steering uses only ones that do.
- Bit identity with threads (issue 10) and beyond the first 256 golden events.
