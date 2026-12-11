# GPU transport of e-, e+ and gamma: first measurements

Work package 5, 2026-12-09. Question: how many golden events per node-hour does a Perlmutter GPU node (4 A100,
64 cores) reach with electromagnetic transport on the GPUs, and can the output pass the physics gate? Decision 0002
counts a GPU node-hour like a CPU node-hour.

Short answer: with Celeritas 0.7.1 on VecGeom, one GPU node ran the golden unit at 266 node-ms per event in a
256-event screen, counted over the event loops. Geant4 alone on the same node type gave 602, the stock CPU node
gives 262.9, and the profile-guided CPU build 196.3. With start-up included, the Celeritas batch took twice as
long as the Geant4 batch. The sampled GPU utilisation was 100% for most of the event loop. The output as integrated here is far from the gate:
tracker hit counts are 23% to 89% higher and the truth record holds 65% fewer particles. No ledger row: no run
has 1,024 events per worker.

The CPU figures on this page are those of 9 December. Later changes brought Geant4 on the CPU node to 83.6 node-ms per event, with a time limit,
a readout window and dropped electrons that these GPU runs did not have ([hill climb](../hill_climb.md)). The ratios below were not redone for that build.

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

Under these assumptions EM transport on GPUs gains at most 1.15 to 1.5 times over our CPU node. The shares are
from the stock build and were not remeasured on the profile-guided build, and the 66% is a share of stepping time
applied here to the whole. If the shares hold, a larger gain needs neutron and hadron transport to leave the host
cores as well, or their cost per core to fall.

## 2. Choice of code

Celeritas 0.7.1 (tag of 2026-12-07) has a DDG4 plugin (`src/ddceler`, action `CelerPhysics`) and a ddsim example.
AdePT 0.4.3 needs VecCore, VecGeom 2.2.1 and G4HepEm, and its README names no DD4hep integration. AdePT uses the
G4HepEm physics. The calorimeter work package traced our G4HepEm gate failure to its combined multiple-scattering
and transportation step ([calorimeter steps](calo_steps.md)). Celeritas offers Urban, WentzelVI, or Urban below 100 MeV with
WentzelVI above (`MscModelSelection` in `celeritas/ext/GeantPhysicsOptions.hh`). Our runs let Celeritas ignore
`CoulombScat`, as the plugin's example does, and its log reports "Omitting coulomb_scat". Which multiple-scattering
model was active in our runs was not dumped.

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
| 10 GeV e-, barrel, 8 events | 0.2 | 10 to 29 | 0.3 to 0.4 |
| 100 x 10 GeV e- in one event, 4 events | 21 to 23 | timed out after 1,200 s with no result file | 2.4 to 3.7 |
| ttbar, 8 threads, wall of 8 events | 34.6 | failed at set-up (patch hunk 3) | 12.2 |
| ttbar, 8 threads, host CPU-s per event | 24.5 | | 10.5 |

With ORANGE, Celeritas warns that the ODD has surfaces incompatible with its simple safety algorithm. Over the 8
single-shower events it was 82 times slower than one core, and the device of the 100-shower run was at 89% mean
utilisation in `nvidia-smi` samples (`gpu.csv`). We did not test whether that warning is the cause. With VecGeom
the event loop of the 100-shower run is 6.7 times shorter than on one core (13.3 s against 88.2 s). That of the
single showers is 1.7 times longer (3.0 s against 1.75 s).

## 5. One node, packed

256 golden events with seed 3001, on the stock Geant4 and DD4hep of the image, workers unpinned. Celeritas had
131,072 track slots per thread. Jobs 62928113 and 62928545. "Steady" is the sum of the workers' event-loop rates, as in the ledger.

| Layout | Code | node-ms per event | Events per node-hour | With start-up and exit | GPU utilisation, median |
|---|---|---|---|---|---|
| 8 x 8, 32 events each | Geant4 alone | 602 | 5,979 | 4,513 | |
| 16 x 8 on hyperthreads, 16 each | Geant4 alone | 523 | 6,885 | 4,912 | |
| 8 x 8, 2 processes per GPU | Celeritas | 266 | 13,535 | 2,285 | 100% |
| 16 x 4, 4 processes per GPU | Celeritas | 303 | 11,869 | 1,363 | 100% |

- In the event loop Celeritas is 2.3 times Geant4 alone in the same layout, and 2.0 times the faster Geant4
  layout. It is within 1.2% of the stock CPU node (262.9), with no repeat to give a run-to-run error. It is
  1.35 times slower than the profile-guided CPU node (196.3).
- With start-up and exit included the 256-event Celeritas batch delivered half the rate of the Geant4 batch: its
  slowest worker took 403 s against 204 s. Start-up is paid once per process, so its weight falls with the run
  length; no long run was made.
- Device utilisation in the `nvidia-smi` samples is 100% for most of the event loop, and the 16 x 4 layout is
  slower. That fits a limit on the GPU side but does not prove it: the two layouts differ in three settings at
  once. The bound of section 1 assumes the GPU side is free, and the measured figure is above it (266 against
  132 to 171).
- A 16 x 8 run on the hyperthreads did not end inside the job.
- These are runs of 32 and 16 events per worker, which overstate the cost per event against a long run. Not
  tuned: track slots, processes per GPU, hit reconstruction options, the profile-guided Geant4.

## 6. Output against Geant4

The same 256 events and seeds, Celeritas against Geant4 in the 8 x 8 layout. `bench/celeritas/compare_sums.py`
joins the events on the event number. Errors are a bootstrap over events of the ratio of means; the events share
primaries but use random numbers differently. All rows are in `compare_sums_8x8.txt` in the results folder.

| Quantity | Difference, % (error) |
|---|---|
| ECal energy, barrel and endcap | -0.4 (0.7), -1.7 (1.2) |
| HCal energy, barrel and endcap | -0.2 (1.7), +0.5 (1.3) |
| ECal cells, barrel and endcap | -3.2 (0.6), -4.0 (0.9) |
| HCal cells, barrel and endcap | -0.9 (0.8), +0.3 (0.7) |
| Tracker hits, six collections | +23 to +89 (1.7 to 2.8) |
| Tracker energy, six collections | -3.6 to +1.6 (1.9 to 2.9) |
| Muon endcap hits and energy | +26.5 (3.6), -7.6 (2.7) |
| MC particles | -64.9 (0.9) |

- Tracker hit counts rise by tens of percent while the tracker energies stay within two errors. The DD4hep
  action (`Geant4TrackerWeightedSD.cpp` in our fork) keeps one current track and closes its hit when a step of
  another track arrives. On the CPU the steps of a track arrive one after another; from the GPU they arrive
  mixed with those of other tracks. Our patch also gives every track created on the GPU the identity of its
  offloaded ancestor. We have not separated the two effects with a test.
- Particles created on the GPU never reach Geant4, and the truth record has none of them (upstream documents
  this in `accel/SetupOptions.hh`).
- ECal cell counts are lower by 3% to 4%, several times their error. No cause identified.
- Calorimeter quantities are resolved to about 1%, tracker and muon quantities to 2% to 6%. Nothing here is
  resolved at 0.1%, and this is not a gate result.

## 7. Where this leaves the GPU route

- The gate was not run: the screen does not beat the CPU node, and two groups of quantities differ by tens of
  percent.
- To count, this route needs: hits that the DD4hep actions treat as on the CPU or scoring on the device, truth
  particles from the GPU, a GPU side that is not the limit (tuning, or fewer host cores per GPU than 16), and then
  the gate on the remaining physics differences (no single Coulomb scattering, field edge).
- Even then, if the shares of section 1 hold, the gain stays near 1.5 times while neutrons and hadrons stay on
  64 cores.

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
# Celeritas v0.7.1 and VecGeom v1.2.11 sources under <work folder>/src, with the patch applied:
git -C <work folder>/src/celeritas apply stack/patches/celeritas-0.7.1-ddg4-truth.patch
stack/run_in_image.sh env G5_WP5=<work folder> stack/build_celeritas_vecgeom.sh
# field map: build bench/celeritas/make_odd_field.cc against covfie, then
#   make_odd_field odd_solenoid_rz.covfie 3 0.5 116 120 300 0.5 1.0
sbatch bench/jobs/gpu_probe_job.sh
sbatch bench/jobs/gpu_screen_job.sh    # Celeritas and Geant4 pools
python3 bench/celeritas/compare_sums.py <scratch>/g4_8x8 <scratch>/celer_8x8
```

The Geant4 and Celeritas pools of section 5 came from two jobs, because the first job's Celeritas runs stopped on
an argument error; the script now runs both.

The job scripts expect `G5_WORK` and the layout of our work folder (`wp5/env_wp5.sh`, `wp5/install`). Results: `results/gpu-transport-2026-12-09/`.
