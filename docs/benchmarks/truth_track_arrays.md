# Exact speedup: truth handler with track arrays

Idea X19, WP2, measured on 2026-12-09. The patch is `stack/patches/dd4hep/truth-handler-track-arrays.patch`. It goes on top of the
path compression of the [truth handler page](exact_truth_handler.md). Result files are in `results/truth-arrays-2026-12-09/`.

## The change

`Geant4ParticleHandler` needs two things for every track: the stored particle, if there is one, and the nearest ancestor. Both were in
a `std::map` with the track identifier as the key. An event has about 1.6 million tracks, so most of the tree nodes are outside
the caches.

- Geant4 numbers the tracks of an event consecutively from 1. The records are now in one array with the identifier as the index.
- Identifiers outside the array go to a map. Geant4 gives negative identifiers to tracks that are postponed to the next event.
- At the end of the event, the stored particle of every track is found in one pass in ascending order. An ancestor has a smaller
  identifier than its descendants, so its particle is already known. The chain is followed only where this does not hold.
- `Geant4ParticleMap::particleID()` reads an array too. The output writer calls it for the hits.

The back-scatter handler of the [calorimeter truth page](calo_truth.md) is a user handler inside the same class, so the patch applies to
it as well.

## Identity

Every row compares 256 golden events in all 37 collections (`bench/gate/bitwise.py`). The reference is the same build without the patch.
The one-thread rows on the image's Geant4 also agree with the unchanged image.

| Build | Threads | Case | Events that differ | Job |
|---|---|---|---|---|
| DD4hep on the image's Geant4 | 1 | stock record | 0 | 62946016 |
| same | 1 | stock record, every 20th secondary suspended once | 0 | 62946016 |
| same | 1 | back-scatter handler | 0 | 62946016 |
| same | 1 | back-scatter handler, suspended | 0 | 62946016 |
| check build | 1 | stock record | 0 | 62946016 |
| check build | 1 | stock record, suspended | 0 | 62946016 |
| array limit 1,000 | 1 | stock record | 0 | 62946016 |
| array limit 1,000 | 1 | stock record, suspended | 0 | 62946016 |
| full stack | 1 | stock record | 0 | 62946018 |
| full stack | 16 x 16 | stock record | 0 | 62946018 |
| full stack, 25.5 ns limit, slab walk | 1 | stock record | 0 | 62946018 |
| full stack, 25.5 ns limit, slab walk | 16 x 16 | stock record | 0 | 62946018 |

- The suspended runs have 7.08 million suspensions each.
- The check build (`-DDDG4_CHECK_TRACK_RECORD`) keeps the two maps in parallel. It compares them with the records after every event, and
  it finds the stored particle of every track again by following the chain in the maps. All 256 events agree in both cases.
- The array limit of 1,000 (`-DDDG4_TRACK_RECORD_LIMIT=1000`) sends nearly all tracks to the map that is meant for the other identifiers.

## Time

Paired CPU time of the event loop, one thread, the same events side by side on one node, 224 event pairs:

| Build | Patched over unpatched | Standard error |
|---|---|---|
| DD4hep on the image's Geant4 | 0.956 | 0.001 |
| same, back-scatter handler | 0.952 | 0.001 |
| full stack | 0.953 | 0.001 |
| full stack, 25.5 ns limit, slab walk | 0.941 | 0.001 |

Pools in the 16 x 16 layout, alone on the node, with 128 events per process (job 62946018). The order was reference, patch, patch,
reference:

| Build | Reference, node-ms per event | Patched, node-ms per event | Change |
|---|---|---|---|
| full stack | @REF@ | @CAND@ | @CH@ |
| full stack, 25.5 ns limit, slab walk | 107.1 and 107.2 | 101.9 and 101.9 | -4.9% |

These are times in the event loop. There is no long run with 1,024 events per process yet, so the ledger has no row for the patch.
The summed memory of the workers was @MEM@ GiB lower with the patch in each comparison.

The [profile of the production stack](https://github.com/murnanedaniel/Geant5/pull/70) puts the handler at 7.7% of the event loop and expected 4% to 5.5% from this change.

The profile of the profile-guided build was taken without the patch. The compiler therefore has no profile for the functions that
changed.

A first version filled the public map of the track equivalents only on request. It saved 5.3% in place of 4.9% in the last row of the table
(job 62945019). Code that reads the map directly or writes it with ROOT would have seen an empty map, so we fill it in every event again.

## What changes for other code

- The two public maps of `Geant4ParticleMap` have the same type and content as before.
- A change of `equivalentTracks` after `adopt` is not seen by `particleID()`. An object that ROOT reads into again has to be cleared
  first.
- The protected member `m_equivalentTracks` of the handler is gone, and `m_particleMap` is empty until the end of the event. DD4hep has no
  class that derives from the handler.
- The layout of both classes is new, so plugins that use them have to be rebuilt.
- `INT_MIN` is reserved and can't be a particle identifier.

## What was not checked

- Tracks postponed to the next event. Nothing in our setup postpones a track. The limit of 1,000 tests the same map with positive identifiers.
- A suspended primary.
- A failed memory allocation during the end of the event can lose a reference to a particle, as in the code before.
