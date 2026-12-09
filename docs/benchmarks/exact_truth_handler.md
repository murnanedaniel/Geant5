# Exact speedup: the DD4hep truth handler

WP2, candidate 1, from issue 22. Measured on 2026-12-08 in the pinned image on Perlmutter CPU nodes. The patch is
[`stack/patches/dd4hep/truth-handler-path-compression.patch`](https://github.com/murnanedaniel/Geant5/blob/main/stack/patches/dd4hep/truth-handler-path-compression.patch),
applied to DD4hep `a3fdbc43` (the `colliderml` fork) by `stack/patch_source.sh`. Result files are in
`results/exact-2026-12-08/`.

## The numbers

| Quantity | Value | Where from |
|---|---|---|
| Bit identity against the image build, 256 golden events, one thread, all 37 collections | identical, 0 of 256 events differ | job 62906408 |
| Bit identity at 16 x 8 threads, candidate against control, both with the per-event seeding patch of issue 10 | identical, 0 of 256 events differ | job 62906408 |
| Bit identity with every 20th secondary suspended once, against the image build | identical, 0 of 256 events differ | job 62907968 |
| CPU time of the event loop, patched over unpatched DD4hep (both from source), paired by worker | 0.964 (log ratio -0.037, standard error 0.0013) | job 62906408, 32 workers x 8 events |
| The same, paired by event | 0.965 (log ratio -0.034, standard error 0.0008) | 224 events |
| Loop CPU ratio of the patched build over the image build, by worker | 0.960 | job 62906408 |
| Long run, 16 x 8, 1,024 events per worker, first start to last exit | 14,382 events per node-hour, 250 node-ms per event | job 62907997 |
| Stock image build, the same long run on another node of the same job | 13,965 events per node-hour, 258 node-ms per event | job 62907997 |
| Allocation calls, golden events 2 and 3, one thread | 22.31 million unpatched, 20.14 million patched (-9.7%) | job 62907997 |

These figures are for the patch as it is after review. The sections from "Physics gate" to "Long run" describe the
first version of the patch and its jobs; "After review" repeats every measurement on the present patch.

## Where the time went

In the telemetry of the golden unit (issue 22, `docs/benchmarks/telemetry.md`), the full-truth particle handler is
8.1% of the event loop. The largest parts are the self time of `Geant4ParticleHandler::end`, called at the end of
every track (3.7%), and the self time of `rebaseSimulatedTracks` at the end of the event (2.0%).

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
   its direct parent. Later walks that pass through this track stop after one step. This is only done while every
   track of the event so far has ended with `fStopAndKill` or `fKillTrackAndSecondaries`. Then every ancestor of a
   track has finished tracking before the track starts, so the skipped tracks never enter the particle map
   afterwards; the map only loses entries at the end of the event. Every later walk, in `end()` and in
   `rebaseSimulatedTracks`, therefore ends on the same particle as before. Geant4 11.3.2 pushes a track that ends
   with `fSuspend`, `fSuspendAndWait` or `fStopButAlive` back onto a stack (`G4EventManager::DoProcessing`), and its
   secondaries can be tracked before it resumes and is stored. After the first such end, the direct parent is
   stored for the rest of the event, as in stock. If the walk fails (the "FATAL: No real particle parent" case) the
   direct parent is stored as before.
2. In `rebaseSimulatedTracks`, the map `orgParticles` was filled and never read; it is removed. The new
   equivalents are inserted in ascending key order, so they are inserted with `emplace_hint` at the end.
3. `Geant4ParticleMap::adopt` copied both maps and then cleared the source; it now moves them.

The output record is the same by construction, and the gate checks it.

## Physics gate

`bench/jobs/exact_role.sh` builds the unpatched control and the patched candidate from the same pristine source on
node-local disk. It then runs three pools side by side: the image build, the control and the candidate. Each pool has
32 one-thread processes, and worker w runs the golden events 8w to 8w+7 with seed 1001 + w. Every EDM4hep file
is fingerprinted with `bench/gate/bitwise.py` (one SHA-256 per event and collection over the raw bytes of every
field) and the merged fingerprints are compared event by event.

| Job | image vs candidate | image vs control | control vs candidate |
|---|---|---|---|
| 62884802 | identical (256 events, 37 collections) | identical | identical |
| 62885738 | identical (256 events, 37 collections) | identical | identical |

One thread per process, because the multithreaded run is not seed-reproducible (issue 10). Each file stores every
event twice with one thread (issue 5); the fingerprint compares the first copies and reports that the second copies
agree with them.

### With threads

PR 25 added a DD4hep patch (`stack/patches/dd4hep/0001-event-seed-per-thread.patch`) with which runs of the golden
steering are bit-identical across thread layouts. On top of it we compared control and candidate at the production
layout in job 62892183: 16 processes x 8 threads each, side by side on one node, with the per-worker input slices of
`bench.py`. Both sides carry the seeding patch (`base_patches.txt`, `patch_apply*.log`). The 256 events are
identical in all 37 collections. This check is against the control and not the image build, because the seeding patch
changes the random streams.

### Suspended tracks

The guard of the first version looked at `m_haveSuspended`, which DD4hep sets for `fSuspend` only. Astra pointed out
in review that a track ending with `fSuspendAndWait` is also resumed later, after its secondaries. The reference
steering never suspends a track, so we built a test: `G5SuspendTestAction` of the benchmark plugin suspends every
20th secondary once with `fSuspendAndWait` (`bench.py --suspend-test 20`). All three pools of the gate run with it.
In the candidate pool, worker 0 alone suspends 179,642 tracks.

| Patch (job 62907968) | image vs candidate | image vs control | control vs candidate |
|---|---|---|---|
| first version (`truth_v1.patch` in the result files) | different | identical | different |
| present patch | identical (256 events, 37 collections) | identical | identical |

The first version fails this test, so the case Astra described does occur in it. The present patch passes.
The job hit its 30-minute limit while fingerprinting the candidate files. The pools had finished, and we made the
candidate fingerprints and the comparisons afterwards from the files on scratch with the same script
(`digest_note.txt`).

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

## Long run

In job 62888074 (interactive QOS) we ran the long run of the ledger convention on the patched build, and at the same
time on another node on the stock image build. The layout is 16 processes x 8 threads. Every process simulates all
golden events, with its own seed. The gate result for this build is the one of job 62885738; the
build in the long run is made from the same patch file (checksum in `patch.sha256`).

| Build (job 62888074) | Events per node-hour, outer | node-ms per event | In the event loops | CPU-s per event (loop) | Peak RSS, node (GiB) |
|---|---|---|---|---|---|
| stock, image build | 14,089 | 255.5 | 14,391 | 30.92 | 91.7 |
| truth handler patch | 14,492 | 248.4 | 14,847 | 30.05 | 97.8 |
| ledger value of the stock long run (job 62876519) | 13,963 | 257.8 | 14,379 | 31.02 | 90.7 |

The patched build is 2.9% faster than the stock run of the same job, outer and in the loop, and 3.8% faster than the
ledger value. That agrees with the paired figure (3.0% against the unpatched control, 3.8% against the image build).
Two long runs on two nodes are one sample each: in the same job the collection-id candidate, whose paired effect is
0.2%, ran 2.5% slower than stock outer and 0.6% slower in the loop. Node-to-node differences of that size are the
resolution of a single long-run comparison, so the paired timing is the better measure of the effect, and the long
run is the ledger figure.

The peak resident memory of the node is 6.6% higher with the patch: 97.8 GiB against 91.7 GiB. The largest worker
peaks at 6.62 GiB against 6.18 GiB. The patch stores the same entries. At the end of every event the two maps are now
moved where they were copied and then freed, so the pattern of frees is different. We have not checked whether the difference
comes from the patch or from the node, and it needs a repeat before it is believed either way.

We counted allocation calls with the allocation counter of the telemetry work, on golden events 2 and 3 with one
thread. The patch removes 2.2 million calls over the two events, about 1.1 million per event. That fits the copy of the track-equivalence map in
`adopt`, which had one entry per track.

## After review

The patch changed in review (the guard, see "Suspended tracks"), so every measurement was repeated on the present
patch file (checksum in `patch.sha256` of each job).

| Check | Job | Result |
|---|---|---|
| One thread, image vs candidate, image vs control, control vs candidate | 62906408 | identical, 256 events, 37 collections |
| 16 x 8 threads on the seeding patch, control vs candidate | 62906408 | identical, 256 events, 37 collections |
| Suspend test, image vs candidate | 62907968 | identical, 256 events, 37 collections |

| Pair (job 62906408) | Loop CPU ratio | Log ratio by worker (s.e.) | Log ratio by event (s.e.) |
|---|---|---|---|
| control over image | 0.995 | -0.0049 (0.0014) | -0.0044 (0.0006) |
| candidate over control | 0.964 | -0.0365 (0.0013) | -0.0336 (0.0008) |
| candidate over image | 0.960 | -0.0414 (0.0015) | -0.0380 (0.0009) |

| Build (job 62907997) | Events per node-hour, outer | node-ms per event | In the event loops | CPU-s per event (loop) | Peak RSS, node (GiB) |
|---|---|---|---|---|---|
| stock, image build | 13,965 | 257.8 | 14,315 | 31.04 | 91.9 |
| truth handler patch | 14,382 | 250.3 | 14,735 | 30.21 | 99.0 |

The paired saving is 3.6% against the unpatched control, where the first version gave 3.0%. The two figures come
from different nodes and differ by less than the 1% we see between pools. The long run is 3.0% faster than the
stock run of the same job, outer, and 2.9% in the loop, as in the first long run.

The node peak memory is again higher with the patch, by 7.8% (table above). The first long run gave 6.6%. Two long runs on different nodes agree, which points at the patch. Both compare against the stock image on
another node. The difference is about 0.45 GiB per worker.

Job 62917637 then compared the patch with a control on one node ([combined page](exact_combined.md), section
"Where the memory goes"). The patch raises the peak memory per process by 8.7%, with an error of 2.1%. The rise
follows the change of `Geant4ParticleMap::adopt` from a copy to a move: without that hunk the build is within the
error of the control.

## Upstream

The code changed is upstream DD4hep code (`Geant4ParticleHandler`, `Geant4ParticleMap`), not one of the fork's own
changes, so the patch would belong upstream in DD4hep after a rebase onto upstream `master`. Nothing has been sent, and
decision 0006 limits pull requests to the forks we own.

## What was not checked

- Chain lengths and the split of the saving between `end()` and `rebaseSimulatedTracks`: no profile of the patched
  build was taken.
- Suspension in physics runs: the reference steering with `FTFP_BERT` never suspends a track, as far as we know; the
  suspend test above covers the path with a test action. We did not count the end statuses of the golden events.
- Bit identity beyond the first 256 golden events.
- Memory: why the adopt change costs memory, and the gate and timing of the patch without it
  ([combined page](exact_combined.md)).
