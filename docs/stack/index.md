# The software stack

The reference build is one container image. We pin it by digest, run `ddsim` inside it, and build Geant4 and DD4hep
from source inside the same image when we need to change them. No Geant4 or DD4hep source is kept in this
repository.

## The pinned image

| | |
|---|---|
| Image | `ghcr.io/opendatadetector/sw`, tag `pr-9` |
| Digest | `sha256:d91907fa137af5321ea2d5cacd16e3dd13b6464f07b403cc24af4ec5b4dc0b1b` |
| Image id | `e11755838b16fd67942bf25757532cf039c452041e5920d4c5e3751489f20040` |
| Geant4 | 11.3.2, built by Spack: Release, C++20, multithreaded, system CLHEP 2.4.7.2, GDML on, no TBB, no VecGeom |
| DD4hep | commit `a3fdbc43`, branch `colliderml` of `github.com/murnanedaniel/DD4hep` (a fork, see below) |
| Detector | OpenDataDetector under `/opt/odd`, plugin library under `/opt/odd-install` |
| Compiler | GCC 13.3.0, target flags `-march=x86-64 -mtune=generic` |
| Also inside | ROOT 6.38.00, podio 1.4.1, EDM4hep 0.99.2, HepMC3 3.3.0, MadGraph5_aMC@NLO 3.5.9, Pythia 8.313 |

The values live in [`stack/image.env`](https://github.com/murnanedaniel/Geant5/blob/main/stack/image.env).
`stack/run_in_image.sh` refuses to start a container when the local image has neither the pinned digest nor the
pinned image id. (The id is accepted because podman-hpc reports no manifest digest for its read-only store on
compute nodes.)

Three facts about the image matter for later work:

1. DD4hep comes from a fork, which carries multithreading fixes for `ddsim` and the
   `Geant4FullTruthParticleHandler` used by the reference steering. Anything we want to send upstream has to be
   rebased onto upstream DD4hep first.
2. The Geant4 physics datasets are not in the image. The image expects them under `/g4data`.
   `stack/fetch_g4data.sh <dir>` downloads the twelve datasets of Geant4 11.3.2 (about 2 GB), and
   `G5_G4DATA=<dir>` hands them to the container. We have not run the download script end to end: on Perlmutter we
   use an existing copy of the same datasets.
3. DD4hep and the detector plugin are linked with an `RPATH` to the image's Geant4. `LD_LIBRARY_PATH` does not
   override it. This shapes the from-source path below.

## Running ddsim on the golden unit

```bash
export G5_G4DATA=/path/to/g4data
stack/run_in_image.sh python3 stack/ddsim_golden.py \
    --input ttbar_pu0_1024.hepmc3 --output out/edm4hep.root --events 8 --threads 8 --seed 1001
```

`stack/ddsim_golden.py` is the reference steering in one file. It reproduces the configuration of the ColliderML
ttbar production without depending on the production repository:

| Setting | Value |
|---|---|
| Geometry | `/opt/odd/xml/OpenDataDetector.xml` |
| Physics list | `FTFP_BERT`, DD4hep default range cut (0.7 mm) and field stepper |
| Random numbers | `random.enableEventSeed = True`, run seed from `--seed` |
| Vertex smearing | sigma 0.0125 mm in x and y, 55.5 mm in z, 0.185 ns in t |
| Truth record | `Geant4FullTruthParticleHandler`, 100 MeV kinetic energy threshold |
| Output | EDM4hep through podio |

The same script has a particle gun (`--gun e- --gun-energy 10`) for the single-particle battery and takes the
benchmark plugin (`--bench-json`, `--profile-steps`). Without those options the run is the unmodified reference.

### The golden input

A fixed HepMC3 file of ttbar events at 14 TeV (MadGraph5_aMC@NLO with FxFx merging, showered with Pythia 8). It
is published as a release asset of this repository under CC-BY-4.0, the licence of ColliderML Release 1. Download
it and verify the checksum:

```bash
stack/fetch_golden_input.sh $DATA      # leaves $DATA/ttbar_pu0_1024.hepmc3
```

| File | Events | Bytes | SHA-256 |
|---|---|---|---|
| [`ttbar_pu0_1024.hepmc3`](https://github.com/murnanedaniel/Geant5/releases/download/golden-input-v1/ttbar_pu0_1024.hepmc3) | 1,024 | 127,098,918 | `a38a3e5cf80fc775f837b22826379060157b190761fe3449703dd83198a310bf` |

The script refuses a file with another checksum. The URL and the checksum are in `stack/image.env`.

How the file was made, for the record: it is the first 1,024 events of one generator file of ColliderML Release 1
(`hard_scatter/ttbar/v1/runs/1000/events.hepmc`, 1,280 events, SHA-256
`692d0f66fe7b1feaa270b2a6bd3dd2a68ee3983d32aa742b6d7d4d82147b73cf`), cut with `stack/make_golden_input.py`. That
run was generated but never simulated for the release, so the golden events do not overlap the published dataset.
`make_golden_input.py` is only needed to cut a new input from another generator file.

## Building Geant4 from source

The goal is a Geant4 we can patch, with a first build that reproduces the image's own.

```bash
# 1. Sources, on a machine with network access (nothing is copied into this repository)
stack/fetch_sources.sh $SRC

# 2. Build inside the image, with the configuration Spack used for the image's Geant4
stack/run_in_image.sh stack/build_geant4.sh $SRC/geant4-v11.3.2 $BUILD/geant4 $PREFIX/geant4

# 3. Run on it
G5_G4_PREFIX=$PREFIX/geant4 stack/run_in_image.sh python3 stack/ddsim_golden.py ...
```

`stack/build_geant4.sh` takes the CMake options from the Spack record in the image
(`/spack/opt/spack/linux-x86_64/geant4-*/.spack/spack-configure-args.txt`) and the same target flags. Extra CMake
arguments and `G5_CXX_FLAGS` are passed through, which is where build-flag studies start.

There are two ways to put the rebuilt Geant4 under DD4hep:

- Preload, the fast path. With `G5_G4_PREFIX` set and no `G5_DD4HEP_PREFIX`, `stack/env.sh` preloads the rebuilt
  `libG4*.so`. The image's DD4hep then runs on the new libraries in spite of its `RPATH`. This is valid as long as
  the rebuilt Geant4 has the same version and the same configuration as the image's, which means the same binary
  interface. A patch that changes a class layout or a public signature breaks that.
- Rebuild DD4hep, the full path. `stack/build_dd4hep.sh` builds the pinned DD4hep commit against the active
  Geant4 and rebuilds the OpenDataDetector plugin against the result. Set `G5_DD4HEP_PREFIX` to use it.

`stack/build_dd4hep.sh` applies the patches in `stack/patches/dd4hep/` to the source tree before it configures
(`G5_DD4HEP_PATCHES=0` builds the pinned commit unpatched). There is one so far,
`0001-event-seed-per-thread.patch`, which makes event seeding work with threads (issue #10, see
[reproducibility with threads](../benchmarks/reproducibility.md)). It changes the output of every run with
`random.enableEventSeed = True`, one-thread runs included, and of multithreaded runs without it (generator draws
move to the worker's engine), so a patched build is not bit-identical to the image build. The bit-identity check of a from-source DD4hep against the image build below needs `G5_DD4HEP_PATCHES=0`.

Every run prints which libraries it loaded, as a line `G5_LIBS geant4=<dir> dd4hep=<dir>`, so a result cannot be
attributed to the wrong build.

The check for a from-source build is bit identity against the image build on the same events and seed
(`bench/gate/bitwise.py`). The result of that check is reported with the baseline.

## What is not covered

- A build of the image itself. We consume the image; its recipe lives with the OpenDataDetector `sw` project.
- Other detectors, other Geant4 versions, VecGeom, GPU builds. These come with later work packages.
