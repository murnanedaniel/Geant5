# Exact speedup: the DD4hep truth handler (issue 22)

WP2, candidate 1. Measured on 2026-12-08 in the pinned image on Perlmutter CPU nodes. The patch is
[`stack/patches/dd4hep/truth-handler-path-compression.patch`](https://github.com/murnanedaniel/Geant5/blob/main/stack/patches/dd4hep/truth-handler-path-compression.patch),
applied to DD4hep `a3fdbc43` (the `colliderml` fork) by `stack/patch_source.sh`. Result files are in
`results/exact-2026-12-08/`.

## The numbers

| Quantity | Value | Where from |
|---|---|---|
| Bit identity against the image build, 256 golden events, one thread, all 37 collections | identical, 0 of 256 events differ | jobs 62884802 and 62885738 |
| CPU time of the event loop, patched over unpatched DD4hep (both from source), paired by worker | 0.970 (log ratio -0.030, standard error 0.0015) | job 62885738, 32 workers x 8 events |
| The same, paired by event | 0.971 (log ratio -0.027, standard error 0.0008) | 224 events |
| The same, patched over the image build | 0.962 | |
| Long run, 16 x 8, 1,024 events per worker | LONGRUN_CANDIDATE | LONGRUN_JOB |
| Stock long run in the same job | LONGRUN_STOCK | |

## Where the time went

The telemetry of the golden unit charged 8.1% of the event loop to the full-truth particle handler, with 3.7% self
time in `Geant4ParticleHandler::end`, called at the end of every track, and 2.0% self time in
`rebaseSimulatedTracks` at the end of the event (issue 22; `docs/benchmarks/telemetry.md` on the telemetry branch).

The source (`DDG4/src/Geant4ParticleHandler.cpp` at `a3fdbc43`) gives the reason. An event has about 1.6 million
tracks. For every track it does not keep, which with the `Geant4FullTruthParticleHandler` is most tracks of a
calorimeter shower, `end()` records the direct parent in `m_equivalentTracks` (a `std::map<int,int>`) and then walks
up the parents until it finds one that is kept, to pass on the flags of the track:

```cpp
for(ip=m_particleMap.find(pid); ip == m_particleMap.end(); ip=m_particleMap.find(pid))  {
  if (iequiv=m_equivalentTracks.find(pid); iequiv == iend) break;  // ERROR
  pid = (*iequiv).second;
}
```

Each generation of dropped ancestors costs two lookups in red-black trees, one of them with an entry per track of
the event, so most nodes are outside the caches. In a shower the kept ancestor can be many generations up. At the end
of the event, step (2) of `rebaseSimulatedTracks` walks the same chains again for every entry of
`m_equivalentTracks`. We did not count the chain lengths; the timing below is the evidence that the walks were the
cost.

## The change

1. Path compression in `end()`. After the walk, the track is recorded with the kept ancestor it found, instead of
   its direct parent. Later walks that pass through this track stop after one step. This is only done while no track
   has been suspended (`m_haveSuspended` false, which is always the case in the reference steering). Without
   suspension, every ancestor of a track has finished tracking before the track starts, so the skipped tracks never
   enter the particle map afterwards; the map only loses entries at the end of the event. Every later walk, in
   `end()` and in `rebaseSimulatedTracks`, therefore ends on the same particle as before. If the walk fails (the
   "FATAL: No real particle parent" case) the direct parent is stored as before.
2. In `rebaseSimulatedTracks`, the map `orgParticles` was filled and never read; it is removed. The new
   equivalents are inserted in ascending key order, so they are inserted with `emplace_hint` at the end.
3. `Geant4ParticleMap::adopt` copied both maps and then cleared the source; it now moves them.

The output record is the same by construction, and the gate checks it.

## Physics gate

`bench/jobs/exact_role.sh` builds the unpatched control and the patched candidate from the same pristine source on
node-local disk, then runs three pools side by side: the image build, the control and the candidate, each 32
one-thread processes x 8 golden events (worker w runs input events 8w to 8w+7 with seed 1001 + w). Every EDM4hep file
is fingerprinted with `bench/gate/bitwise.py` (one SHA-256 per event and collection over the raw bytes of every
field) and the merged fingerprints are compared event by event.

| Job | image vs candidate | image vs control | control vs candidate |
|---|---|---|---|
| 62884802 | identical (256 events, 37 collections) | identical | identical |
| 62885738 | identical (256 events, 37 collections) | identical | identical |

One thread per process, because the multithreaded run is not seed-reproducible (issue 10). Each file stores every
event twice with one thread (issue 5); the fingerprint compares the first copies and reports that the second copies
agree with them.

## Paired timing

The three pools of the gate run the same events with the same seeds on the same node at the same time, so their CPU
times can be paired worker by worker and event by event (`bench/paired_timing.py`). In the first gate job (62884802)
the pools were pinned to contiguous blocks of cores, and the candidate pool was alone on the second socket. All three
candidates of that job came out 7 to 8% faster than their controls, including one that removes far less work, which
points at a higher clock on the less loaded socket (issue 23), not at the patches. The second job interleaves the
pools core by core over both sockets (`--core-list`), and its figures are the ones used here.

| Pair (job 62885738) | Loop CPU ratio | Log ratio by worker (s.e.) | Log ratio by event (s.e.) |
|---|---|---|---|
| control over image | 0.991 | -0.0091 (0.0013) | -0.0087 (0.0005) |
| candidate over control | 0.970 | -0.0300 (0.0015) | -0.0272 (0.0008) |
| candidate over image | 0.962 | -0.0391 (0.0016) | -0.0359 (0.0009) |

The unpatched control from source is 0.9% faster than the image build here. On the node of the collection-id
candidate the same comparison gave 0.2%, and on the Geant4 candidate's node the image was faster by 0.4%. We read
these as differences between pools on one node of up to about 1%, which is also the floor for any single paired
figure on this page. The candidate against its own control, -3.0%, is well above it.

The truth handler was 8.1% of the loop; the patch removes about 3 points of it.

## Long run (ledger convention)

LONGRUN_SECTION

## Upstream

The code changed is upstream DD4hep code (`Geant4ParticleHandler`, `Geant4ParticleMap`), not one of the fork's own
changes, so the patch belongs upstream in DD4hep after a rebase onto upstream `master`. Nothing has been sent.

## What was not checked

- Chain lengths and the split of the saving between `end()` and `rebaseSimulatedTracks`: no profile of the patched
  build was taken.
- Runs with suspended tracks. The compression switches itself off once a track has been suspended; no such run was
  made, so that path is checked only by reading.
- Bit identity with threads (issue 10) and on events beyond the first 256 golden events.
- Memory: the patch does not change what is stored, and peak RSS was not compared.
