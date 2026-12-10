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
  identifier than its descendants, so its particle is already known. For an ancestor with a larger identifier, the chain is followed.
- `Geant4ParticleMap::particleID()` reads an array too. The output writer calls it for the hits.

The back-scatter handler of the [calorimeter truth page](calo_truth.md) is a user handler inside the same class, so the patch applies to
it as well. The patch is also [pull request 6](https://github.com/murnanedaniel/DD4hep/pull/6) on the DD4hep fork.

## Identity

Every row compares 256 golden events in all 37 collections (`bench/gate/bitwise.py`). The reference is the same build without the patch.
The one-thread rows on the image's Geant4 also agree with the unchanged image.

| Build | Threads | Case | Events that differ | Job |
|---|---|---|---|---|
| DD4hep on the image's Geant4 | 1 | stock record | 0 | 62946709 |
| same | 1 | stock record, every 20th secondary suspended once | 0 | 62946709 |
| same | 1 | back-scatter handler | 0 | 62946709 |
| same | 1 | back-scatter handler, suspended | 0 | 62946709 |
| check build | 1 | stock record | 0 | 62946709 |
| check build | 1 | stock record, suspended | 0 | 62946709 |
| array limit 1,000 | 1 | stock record | 0 | 62946709 |
| array limit 1,000 | 1 | stock record, suspended | 0 | 62946709 |
| full stack | 1 | stock record | 0 | 62946771 |
| full stack | 16 x 16 | stock record | 0 | 62946771 |
| full stack, 25.5 ns limit, slab walk | 1 | stock record | 0 | 62946771 |
| full stack, 25.5 ns limit, slab walk | 16 x 16 | stock record | 0 | 62946771 |
| full stack, slab walk (the configuration of the ledger) | 16 x 16 | stock record | 0 | 62947752 |

- The suspended runs have 7.08 million suspensions each.
- The check build (`-DDDG4_CHECK_TRACK_RECORD`) keeps the two maps in parallel. It compares them with the records after every event, and
  it finds the stored particle of every track again by following the chain in the maps. All 256 events agree in both cases.
- The array limit of 1,000 (`-DDDG4_TRACK_RECORD_LIMIT=1000`) sends nearly all tracks to the map that is meant for the other identifiers.

## Time

Paired CPU time of the event loop, one thread, the same events side by side on one node, 224 event pairs:

| Build | Patched over unpatched | Standard error |
|---|---|---|
| DD4hep on the image's Geant4 | 0.956 | 0.001 |
| same, back-scatter handler | 0.957 | 0.001 |
| full stack | 0.953 | 0.001 |
| full stack, 25.5 ns limit, slab walk | 0.942 | 0.001 |

The pools use the 16 x 16 layout, alone on the node (job 62946771). Each process runs 128 events. The order was reference, patch,
patch, reference:

| Build | Reference, node-ms per event | Patched, node-ms per event | Change |
|---|---|---|---|
| full stack | 160.3 and 159.4 | 152.9 and 153.6 | -4.1% |
| full stack, 25.5 ns limit, slab walk | 108.3 and 108.9 | 102.8 and 103.6 | -5.0% |

These are times in the event loop.
The summed memory of the workers was about 4 GiB lower with the patch on both builds.

Long runs for the ledger: full stack with the slab walk, without the time limit, 16 x 16 threads, 1,024 events per process. The times
include the start, the exit and the wait for the last process.

| Job and pool | Build | Node time, node-ms per event | Event loop, node-ms per event | CPU time, s per event | Waiting, s of thread time per event |
|---|---|---|---|---|---|
| 62947752, first | reference | 142.9 | 138.9 | 34.08 | 0.25 |
| 62947752, second | patched | 134.7 | 131.5 | 32.60 | 0.09 |
| 62947753, first | patched | 134.7 | 131.4 | 32.44 | 0.09 |
| 62947753, second | reference | 147.2 | 138.8 | 33.57 | 0.88 |

| Patched over reference | Node time | Event loop | CPU time |
|---|---|---|---|
| job 62947752, reference first | 0.942 | 0.947 | 0.956 |
| job 62947753, patched first | 0.915 | 0.947 | 0.966 |

The CPU time is 3.4% to 4.4% lower, and this is the gain that we ascribe to the patch. The node time falls by more, because the
threads of the reference waited longer.

Waiting is the time of an event without CPU time, from the times that the benchmark plugin keeps for every event. In the last pool 5 of the 16
processes waited more than 1 s per event. The longest was 2.5 s per event. In the other three pools no process reached 1 s. The waits last for the whole run,
and all 16 threads of such a process wait about equally. We do not know the cause. No patched process waited more than 0.21 s, but
two pools are too few to say that the patch prevents the waits. The [lean step loop](electron_step.md) page has a run with such
processes too, without this patch.

The chain total does not include the patch yet ([hill climb](../hill_climb.md)). The event files of these runs were written to the
memory of the node.

The [profile of the production stack](next_targets.md) puts the handler at 7.7% of the event loop. It expected
3% to 5% from this change.

The profile of the profile-guided build was taken without the patch. The compiler therefore has no profile for the functions that
changed.

## What changes for other code

- The two public maps of `Geant4ParticleMap` have the same type and content as before.
- A change of `equivalentTracks` after `adopt` is not seen by `particleID()` for an identifier in the array. An object that ROOT reads into again has to be cleared
  first.
- The protected member `m_equivalentTracks` of the handler is gone, and `m_particleMap` is empty until the end of the event. DD4hep has no
  class that derives from the handler.
- The layout of both classes is new, so plugins that use them have to be rebuilt.
- `INT_MIN` is reserved and can't be a particle identifier.

## What was not checked

- Tracks postponed to the next event. Nothing in our setup postpones a track. The limit of 1,000 tests the same map with positive identifiers.
  The end of the event does not finish for a postponed secondary that is not stored, if Geant4 gives it its own identifier as
  the parent. Astra found this by reading the code. The code without the patch has the same loop, and we did not change it.
- A suspended primary.
- A failed memory allocation during the end of the event can lose a reference to a particle, as in the code before.
