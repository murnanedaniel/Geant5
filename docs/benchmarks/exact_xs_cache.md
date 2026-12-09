# Exact speedup: hadronic cross sections recomputed at every boundary

WP2, candidate 3. Measured on 2026-12-08 in the pinned image on Perlmutter CPU nodes. The patch is
[`stack/patches/geant4/hadronic-xs-material-cache.patch`](https://github.com/murnanedaniel/Geant5/blob/main/stack/patches/geant4/hadronic-xs-material-cache.patch),
applied to Geant4 11.3.2 by `stack/patch_source.sh`. Result files are in `results/exact-2026-12-08/`.

## The numbers

| Quantity | Value | Where from |
|---|---|---|
| Bit identity against the image build, 256 golden events, one thread, all 37 collections | identical, 0 of 256 events differ | job 62910750 |
| Bit identity at 16 x 8 threads, candidate against control, both with the per-event seeding patch of issue 10 | identical, 0 of 256 events differ | job 62910923 |
| CPU time of the event loop, patched over unpatched Geant4 (both from source), paired by worker | 0.980 (log ratio -0.020, standard error 0.0012) | job 62910750, 32 workers x 8 events |
| The same, paired by event | 0.980 (log ratio -0.020, standard error 0.0006) | 224 events |
| Loop CPU ratio of the patched build over the image build, by worker | 0.976 | job 62910750 |
| Long run, 16 x 8, 1,024 events per worker, first start to last exit | 14,287 events per node-hour, 252 node-ms per event | job 62911001 |
| Stock image build, the same long run on another node of the same job | 14,103 events per node-hour, 255 node-ms per event | job 62911001 |

These figures are for the patch as it is after review. The sections from "Physics gate" to "Long run" describe the
first version of the patch and its jobs; "After review" repeats every measurement on the present patch.

## Why the same cross section was computed again

The telemetry charged 6.2% of the event loop to `G4HadronicProcess::UpdateCrossSectionAndMFP` in the step-length
phase, a fifth of the neutron time. In Geant4 11.3.2 (`source/processes/hadronic/management/src/G4HadronicProcess.cc`)
a neutral particle has the cross-section type `fHadNoIntegral`, so every call of
`PostStepGetPhysicalInteractionLength` ends in `DefineXSandMFP()`, which asks the process's
`G4CrossSectionDataStore` for the cross section in the current material:

```cpp
inline G4double G4CrossSectionDataStore::GetCrossSection(const G4DynamicParticle* dp, const G4Material* mat)
{
  if(dp->GetKineticEnergy() != matKinEnergy || mat != currentMaterial || dp->GetDefinition() != matParticle) {
    ComputeCrossSection(dp, mat);
  }
  return matCrossSection;
}
```

So Geant4 already has a cache, with one entry: the last particle, kinetic energy and material. A neutron loses no
energy between interactions, so per step only the material can change. In the baseline, 3.5 of the 4.0
million neutron steps per event end on a volume boundary, and in the ECal a neutron moves about 1 mm per step.
A neutron at one energy therefore crosses the same few materials over and over, and each crossing replaces the one
entry, so the next crossing computes again what was computed two steps earlier. `ComputeCrossSection` sums the
element cross sections of the material, which for the neutron data sets means a lookup in a physics vector per
element and per process (inelastic, elastic, capture). Each process has its own store.

The answer to the question of the issue is: the same cross section is recomputed per step, for the same energy,
whenever the material differs from the material of the previous step.

## The change

`G4CrossSectionDataStore` keeps, for the current particle and kinetic energy, the result of every material it has
computed: the material cross section and the cumulative per-element sums `xsecelm`, indexed by the material index.
A change of particle or energy invalidates all entries at once (a stamp counter). `GetCrossSection` first checks the
existing one-entry cache, then this table, and only then computes. On a hit it restores the complete state that
`ComputeCrossSection` would have left (`currentMaterial`, `matParticle`, `matKinEnergy`, `matCrossSection`, and
`xsecelm`), because `SampleZandA` reads `matCrossSection` and `xsecelm` in the following `PostStepDoIt` to choose the
target element. `ComputeCrossSection` always fills the table, so a direct call (the path of charged particles) keeps
it consistent. `BuildPhysicsTable` and both `AddDataSet` methods invalidate it.

The restored value is the double that `ComputeCrossSection` returned for the same particle, energy and material. That
holds only for data sets whose cross section is a function of those three and draws no random numbers. It does not
hold for all of them: with Doppler broadening, `G4ParticleHPElasticData::GetCrossSection` samples a thermal nucleus,
so a reused value would skip random draws and change the stream (review by Astra; the first version of the patch
cached every data set). The table is therefore used only when every data set of the store is on an allow-list, set
in `ResetMaterialCache` whenever the list of data sets changes: `G4NeutronInelasticXS`, `G4NeutronElasticXS` and
`G4NeutronCaptureXS`, the three neutron data sets of `FTFP_BERT`. The exact type of each data set is compared
(`typeid`), so a derived class or another class with the same name is not cached. We read their source in Geant4 11.3.2: tabulated
element cross sections, no random numbers, no dependence on the direction or on earlier calls; the isotope choice
is drawn afresh in `SelectIsotope`. Stores with any other data set compute as before. The gate checks the outcome.

The class layout of `G4CrossSectionDataStore` changes, so the whole of Geant4 is rebuilt. Neither DD4hep nor the
detector plugin includes this header, so the image's DD4hep runs on the rebuilt Geant4 through the preload path of
`stack/env.sh`.

## Physics gate

The gate and the timing are the ones of the truth-handler page (`docs/benchmarks/exact_truth_handler.md`, PR 27):
three pools side by side (image build, unpatched Geant4 from source, patched Geant4), each 32 one-thread processes x 8
golden events, fingerprints of all collections compared event by event.

| Job | image vs candidate | image vs control | control vs candidate |
|---|---|---|---|
| 62884802 | identical (256 events, 37 collections) | identical | identical |
| 62885738 | identical (256 events, 37 collections) | identical | identical |

### With threads

PR 25 added a DD4hep patch (`stack/patches/dd4hep/0001-event-seed-per-thread.patch`) with which runs of the golden
steering are bit-identical across thread layouts. On top of it we compared control and candidate at the production
layout in job 62892183: 16 processes x 8 threads each, side by side on one node, with the per-worker input slices of
`bench.py`. Both sides carry the seeding patch (`base_patches.txt`, `patch_apply*.log`). For the Geant4 candidate each side has its own DD4hep with that patch, built against its Geant4. The 256 events are
identical in all 37 collections. This check is against the control and not the image build, because the seeding patch
changes the random streams.

## Paired timing

| Pair (job 62885738) | Loop CPU ratio | Log ratio by worker (s.e.) | Log ratio by event (s.e.) |
|---|---|---|---|
| control over image | 1.004 | 0.0043 (0.0013) | 0.0039 (0.0005) |
| candidate over control | 0.983 | -0.0169 (0.0018) | -0.0174 (0.0008) |
| candidate over image | 0.987 | -0.0126 (0.0018) | -0.0135 (0.0008) |

The saving is 1.7% of the loop against the control, above the pool-to-pool differences of up to about 1% that the
truth-handler page lists, but not by a wide margin. It is a quarter of the 6.2% that `UpdateCrossSectionAndMFP` had.
Two reasons we can name without having measured them: every interaction changes the energy and empties the table,
so the first visit of each material after an interaction still computes; and charged hadrons do not use this path.
The hit rate of the table was not measured.

## Long run

In job 62888074 (interactive QOS) we ran the long run of the ledger convention on the patched Geant4, preloaded
under the image's DD4hep, and at the same time on another node on the stock image build. The layout is 16 processes
x 8 threads. Every process simulates all golden events, with its own seed.

| Build (job 62888074) | Events per node-hour, outer | node-ms per event | In the event loops | CPU-s per event (loop) | Peak RSS, node (GiB) |
|---|---|---|---|---|---|
| stock, image build | 14,089 | 255.5 | 14,391 | 30.92 | 91.7 |
| cross-section cache patch | 14,235 | 252.9 | 14,649 | 30.45 | 91.5 |
| ledger value of the stock long run (job 62876519) | 13,963 | 257.8 | 14,379 | 31.02 | 90.7 |

The patched run is 1.0% faster than stock outer and 1.8% in the loop, 1.5% less CPU per event. The paired figures are of
the same size: 1.7% against the unpatched control and 1.3% against the image build. A single pair of long runs on two
nodes does not resolve an effect of this size: in the same job the collection-id candidate, with a paired effect of 0.2%,
ran 2.5% slower than stock. The paired timing is the measure of the effect; the long run is the ledger figure.

The allocation count of this job did not work for the Geant4 candidate (3,091 calls per run, which is the launching
shell and not `ddsim`); the patch does not allocate per step, so it was not repeated.

## After review

The patch changed in review: the table is used only for stores whose data sets are all on an allow-list (see "The
change"). The allow-list went through three builds, and each is a different patch file.

| Allow-list | Jobs | One-thread and threaded gate | Paired log ratio by worker (s.e.) |
|---|---|---|---|
| by name, with two wrong names (`nInelastic`, `nCapture` are process names) | 62906408 | identical | +0.0017 (0.0016) |
| by name, `Default_Name()` of the three classes in Geant4 11.3.2 | 62907997, 62909064 | identical | -0.0167 (0.0015) |
| by exact type (`typeid`), the present patch | 62910750, 62910923 | identical | -0.0203 (0.0012) |

With the wrong names the table was almost never used, and the build saved nothing. Astra then asked for the exact
type in place of the name, so that a class of another kind with one of the three names is not cached. The figures
below are for the present patch (checksum `f7071455...` in `patch.sha256` of the three jobs).

| Check | Job | Result |
|---|---|---|
| One thread, image vs candidate, image vs control, control vs candidate | 62910750 | identical, 256 events, 37 collections |
| 16 x 8 threads on the seeding patch, control vs candidate | 62910923 | identical, 256 events, 37 collections |

| Pair (job 62910750) | Loop CPU ratio | Log ratio by worker (s.e.) | Log ratio by event (s.e.) |
|---|---|---|---|
| control over image | 0.996 | -0.0040 (0.0012) | -0.0075 (0.0009) |
| candidate over control | 0.980 | -0.0203 (0.0012) | -0.0200 (0.0006) |
| candidate over image | 0.976 | -0.0243 (0.0013) | -0.0275 (0.0008) |

| Build (job 62911001) | Events per node-hour, outer | node-ms per event | In the event loops | CPU-s per event (loop) | Peak RSS, node (GiB) |
|---|---|---|---|---|---|
| stock, image build | 14,103 | 255.3 | 14,525 | 30.71 | 92.3 |
| cross-section cache patch | 14,287 | 252.0 | 14,682 | 30.38 | 92.0 |

The paired saving is 2.0% against the unpatched control. The two earlier measurements of a working table gave 1.7%,
on other nodes, and the three agree within the 1% we see between pools. The restricted table saves as much as the
first version, which cached every store; the timings do not say which store contributes what. The long run is
1.3% faster than the stock run of the same job, outer, and 1.1% less CPU per event in the loop. The long run of the
second build (job 62907997) was 2.9% faster than its stock run; single pairs of long runs on two nodes scatter by
that much.

## Upstream

Geant4 (hadronic cross sections, `G4CrossSectionDataStore`). Nothing has been sent, and decision 0006 limits
pull requests to the forks we own.

## What was not checked

- The hit rate of the table, and how the remaining time of `UpdateCrossSectionAndMFP` splits between first visits
  and other particles: no profile of the patched build was taken.
- Physics lists other than `FTFP_BERT`. Other data sets are not cached; adding one to the allow-list needs the same
  reading of its source.
- Neutral hadrons other than the neutron (K0L, anti-neutron, hyperons) use other data sets and are not cached.
- Bit identity beyond the first 256 golden events.
- Memory: one entry per material and process per thread. The node peak in the long run after review is 92.0 GiB against 92.3
  for stock; no separate measurement.
