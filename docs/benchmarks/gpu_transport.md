# GPU transport of e-, e+ and gamma: first measurements

Work package 5, 2026-12-09. Question: how many golden events per node-hour does a Perlmutter GPU node (4 A100,
64 cores) reach with electromagnetic transport on the GPUs, and can the output pass the physics gate? Decision 0002
counts a GPU node-hour like a CPU node-hour.

Short answer: with Celeritas 0.7.1 on VecGeom, one GPU node ran the golden unit at 266 node-ms per event in a
256-event screen. Geant4 alone on the same node type gave 602, the stock CPU node gives 262.9, and the
profile-guided CPU build 196.3. The four GPUs were at 100% utilisation. The output as integrated here is far from the gate:
tracker hit counts are 23% to 89% higher and the truth record holds 65% fewer particles. No ledger row: no run
has 1,024 events per worker.

## 1. The bound

Shares of Geant4 CPU time on the stock build, from the [telemetry](telemetry.md) page:

| Part | Share |
|---|---|
| e- | 28.7% |
| e+ | 6.6% |
| gamma | 21.1% |
| EM together | 56% (66% in the stepping cost map) |
| neutrons | 26.4% |
| between tracks (truth handler, end of event) | 10.6% |

A GPU node has half the cores of a CPU node. If the EM share cost nothing
and the rest kept its cost per core, Geant4 on a GPU node would take 2 x (1 - f) of the CPU node time:

| EM share f | node-ms per event (CPU node 196.3) | Events per node-hour (CPU node 18,337) |
|---|---|---|
| 56% | 171 | 21,000 |
| 66% | 132 | 27,400 |

EM transport on GPUs can therefore gain at most 1.15 to 1.5 times over our CPU node. The shares are from the stock
build and were not remeasured on the profile-guided build. A larger gain needs neutron and hadron transport to
leave the host cores as well.

## 2. Choice of code

Celeritas 0.7.1 (tag of 2026-12-07) has a DDG4 plugin (`src/ddceler`, action `CelerPhysics`) and a ddsim example.
AdePT 0.4.3 needs VecCore, VecGeom 2.2.1 and G4HepEm, and its README names no DD4hep integration. AdePT uses the
G4HepEm physics, where our gate failure came from the combined multiple-scattering and transportation step
([free calorimeter](free_calorimeter.md) line of work). Celeritas offers Urban, WentzelVI, or Urban below 100 MeV with
WentzelVI above (`MscModelSelection` in `celeritas/ext/GeantPhysicsOptions.hh`), and no single Coulomb scattering
in the plugin's example.

## 3. Build

All in a work folder, inside the pinned image, nothing added to the image.

- The image has no CUDA toolkit. The host toolkit (`/opt/nvidia/hpc_sdk`, CUDA 12.9) is mounted at the same path and
  the container runs with `podman-hpc --gpu`. `curand_kernel.h` and the run-time libraries sit in the toolkit's
  `math_libs` and `cuda/12.9/lib64` folders, which the build and the run need on their paths.
- `stack/build_celeritas.sh`: Celeritas with its own geometry (ORANGE). `stack/build_celeritas_vecgeom.sh`:
  VecGeom 1.2.11 with CUDA, then Celeritas on it (G4VG, covfie and CLI11 fetched by the Celeritas build).
- `stack/patches/celeritas-0.7.1-ddg4-truth.patch`, three hunks, needed for EDM4hep output and threads:
  1. the user tracking action is called for a track before it is offloaded, so the DD4hep truth record knows it;
  2. a hit of a track created on the GPU carries the identity of the offloaded Geant4 track it descends from;
  3. the plugin's look-up of a "configure" phase no longer stops a multithreaded ddsim.
  Without 1 and 2 the EDM4hep output stage throws on hits of unknown tracks. The upstream example writes DD4hep
  ROOT output.
- Field: DD4hep's solenoid for the ODD is 3 T inside r = 1,160 mm. It is 0.5 T from there to 1,200 mm and zero
  outside, all for |z| < 3 m. The plugin takes a constant field or a covfie map. `bench/celeritas/make_odd_field.cc` writes an
  r-z map with cells of 5 mm by 10 mm; the edges of the field are linear over one cell.
- `stack/ddsim_golden.py --celeritas` adds the plugin; `bench.py` assigns worker i to GPU i modulo
  `G5_WORKER_GPUS`.

What the sw recipe would need: a CUDA toolkit (or the host mount as a run mode), VecGeom with CUDA, and Celeritas
with the patch.

## 4. Geometry: ORANGE against VecGeom

One A100, one thread, stock Geant4 as the control on the same node (jobs 62926369 and 62927261):

| Run | Geant4, s per event | Celeritas ORANGE | Celeritas VecGeom |
|---|---|---|---|
| 10 GeV e-, barrel | 0.2 | 10 to 29 | 0.3 to 0.4 |
| 100 x 10 GeV e- in one event | 21 to 23 | no event in 19 min | 2.4 to 3.7 |
| ttbar, 8 threads, wall of 8 events | 34.6 | not run | 12.2 |
| ttbar, 8 threads, host CPU-s per event | 24.5 | not run | 10.5 |

With ORANGE, Celeritas warns that the ODD has surfaces incompatible with its simple safety algorithm, and the GPU
was at 89% utilisation while at least 50 times slower than one core. We did not test whether that warning is the
cause. With VecGeom, 100 showers in one event run 8 times faster than on one core, and a single shower gains
nothing.

## 5. One node, packed

256 golden events with seed 3001, on the stock Geant4 and DD4hep of the image, workers unpinned. Celeritas had
131,072 track slots per thread. Jobs 62928113 and 62928545. "Steady" is the sum of the workers' event-loop rates, as in the ledger.

| Layout | Code | node-ms per event | Events per node-hour | GPU utilisation, median |
|---|---|---|---|---|
| 8 x 8, 32 events each | Geant4 alone | 602 | 5,979 | |
| 16 x 8 on hyperthreads, 16 each | Geant4 alone | 523 | 6,885 | |
| 8 x 8, 2 processes per GPU | Celeritas | 266 | 13,535 | 100% |
| 16 x 4, 4 processes per GPU | Celeritas | 303 | 11,869 | 100% |

- Celeritas is 2.3 times Geant4 alone on the same node and equal to the stock CPU node (262.9). It is 1.35
  times slower than the profile-guided CPU node (196.3).
- The GPUs are the limit in this configuration: utilisation is at 100% for most of the event loop and more host
  processes lower the rate. The bound of section 1 assumes the GPU side is free, so the measured figure is
  above it (266 against 132 to 171).
- Start-up is long: the 8 x 8 run took 410 s in all. Its event loop was 63 to 79 s per worker. A 16 x 8 run on the hyperthreads did
  not end inside the job.
- These are runs of 32 and 16 events per worker, which overstate the cost per event against a long run. Not
  tuned: track slots, processes per GPU, hit reconstruction options, the profile-guided Geant4.

## 6. Output against Geant4

The same 256 events and seeds, Celeritas against Geant4 in the 8 x 8 layout (`bench/celeritas/compare_sums.py`).
Differences are of the per-event means, with the paired standard error. The events share primaries
but use random numbers differently.

| Quantity | Difference |
|---|---|
| Energy in the four calorimeters | -1.7% to +0.5%, each within its error of 3% to 7% |
| ECal cells, barrel and endcap | -3.2% (2.8), -4.0% (3.9) |
| Tracker hits, six collections | +23% to +89%, errors 3% to 5% |
| Energy in the trackers | within 3.6%, errors about 3% |
| MC particles | -65% (3.8) |

- Tracker hit counts rise with unchanged energy. Our reading, which we have not checked in the code: the DD4hep tracker action
  joins the steps of one track in a layer into one hit, and the steps returned from the GPU no longer look like
  one continuing track to it.
- Particles created on the GPU never reach Geant4, so the truth record has none of them (upstream documents
  this in `accel/SetupOptions.hh`).
- This comparison resolves a few percent. It shows two large differences and says nothing at 0.1%.

## 7. Where this leaves the GPU route

- The gate was not run: the screen does not beat the CPU node, and two quantities differ by tens of percent for
  integration reasons.
- To count, this route needs: hits that the DD4hep actions treat as on the CPU or scoring on the device, truth
  particles from the GPU, a GPU side that is not the limit (tuning, or fewer host cores per GPU than 16), and then
  the gate on the remaining physics differences (no single Coulomb scattering, field edge).
- Even then section 1 caps the gain near 1.5 times while neutrons and hadrons stay on 64 cores.

Cost: 1.1 node-hours on GPU debug nodes.

| Job | Node-hours |
|---|---|
| 62926369 | 0.36 |
| 62927261 | 0.08 |
| 62928113 | 0.15 |
| 62928545 | 0.50 |

## Reproduce

```bash
source bench/jobs/env_perlmutter.sh   # plus G5_CELER, G5_CELER_FIELD as in bench/jobs/gpu_screen_job.sh
stack/run_in_image.sh env G5_WP5=<work folder> stack/build_celeritas_vecgeom.sh
sbatch bench/jobs/gpu_probe_job.sh
sbatch bench/jobs/gpu_screen_job.sh
```

The job scripts expect `G5_WORK` and the layout of our work folder (`wp5/env_wp5.sh`, `wp5/install`). Results: `results/gpu-transport-2026-12-09/`.
