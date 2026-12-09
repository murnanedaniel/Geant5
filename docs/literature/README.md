# Literature map: parallel and GPU transport, WP4

Draft written by Carbon; checked against sources by the reference checker on 2026-12-08.

Each entry gives what the work does, the speedup its authors report (with workload, hardware and link), what stops
it from solving our problem, and what we can test in a week. Only figures found in the linked source are kept. A
figure we could not find is marked "not verified" and carries no number. The sections "What stops it for us" and
"Test in a week" are Carbon's reasoning. Where one leans on a figure the check changed, it is marked
"[Depends on a corrected figure.]". Pages on epj-conferences.org refused automated fetches, so EPJ Web of Conferences
papers were checked through their DOI metadata, arXiv, Indico or a repository copy.

Not yet covered: the standalone benchmarks from the seed list (FullSimLight, HepExpMT, the Geant4 extended examples).

## Our numbers, for reference

From [baseline](../benchmarks/baseline.md), [baseline tables](../benchmarks/baseline_tables.md),
[strategy](../plan/strategy.md), [decision 0002](../decisions/0002-gpu-node-hours.md) and the
[free-calorimeter bound](../benchmarks/free_calorimeter.md).

| Quantity | Value |
|---|---|
| Stock golden event, CPU-s per event | 23.9 (one thread, idle node) to 30.8 (production layout, full node) |
| Stock throughput, measured | 13,963 events per node-hour, 258 node-ms per event |
| Budget, whole chain | 36 node-ms per event (10,000 node-hours for 10^9 events) |
| Budget share for Geant4 in the strategy | 20 node-ms per event |
| Cost by particle (time) | e- 34.5%, neutron 26.3%, gamma 24.8%, e+ 7.2%, all others 7.2% |
| Cost by subdetector (time) | ECal barrel plus endcap 68% |
| CPU node | 2 x AMD EPYC 7763, 128 cores |
| GPU node | 4 x NVIDIA A100 plus 1 x EPYC 7763, 64 cores; one node-hour each (decision 0002) |
| Geant4 with calorimeters killed | 13.6 node-ms, 1.38 core-s per event |

## Check summary

| # | Work | Status | Carbon wrote | Sources say |
|---|---|---|---|---|
| 1 | AdePT | corrected | 1 GPU matches 35-65 cores; 1.4x-2.4x end to end; EPJ 295, 11011 | Neither figure found; 1.6x on 1 A100 + 16 EPYC cores (ATLAS calorimeter); EPJ 295, 11011 is an unrelated IceCube paper |
| 2 | Celeritas | corrected | 6x-32x on V100/A100; 1.8x-2.3x in CMS-like apps | 6x-32x on Summit (V100); 1.8x-2.3x in an ATLAS test beam |
| 3 | G4HepEm | verified | 2.1x-2.2x; 14.1%, 16.3%, 21.0%; EPJ 295 | Numbers hold; source is arXiv:2611.39772 |
| 4 | VecGeom | corrected | CPU navigation 16%-20%; GPU surface model 2x-4x | CPU 2%-7% on ttbar; GPU surface model at parity with solids in AdePT |
| 5 | Opticks | verified | above 1,500x, EPJ 214 (2019) | Holds; the figure is in EPJ 245 (2020); repository now on GitHub |
| 6 | Tasking, sub-event | corrected | Sub-event in 11.2; tasking 0%-5%; Asai EPJ 295 | Full sub-event mode in 11.3; no tasking figure; Asai paper not found |
| 7 | GeantV | corrected | 1.5x-2.4x vs Geant4 10.4; SIMD gave 15%-30% | 1.43x-2.12x vs Geant4 10.5; module vectorisation gave 0%-12% |
| 8 | Woodcock tracking | verified | 17.5%-18%, 50% fewer steps; Geant4 11.1+; Bernius EPJ 295 | Numbers hold; ATLAS patch and G4HepEm only; Bernius paper not found |
| 9 | ATLAS and CMS tuning | corrected | Both about 2x; EPJC 84, 733 | ATLAS 1.84x-1.92x, CMS 32% less ttbar CPU time (about 1.47x); EPJC 85 (2025) 234 |
| 10 | GPU neutron transport | corrected | OpenMC 1 A100 = 200 cores; MC-GPU 20x-100x; Celeritas below-20-MeV prototype | 5.4x a 48-core node; MC-GPU 27x; Celeritas prototype is high-energy |
| 11 | Fast simulation | corrected | AtlFast3 3x-15x; CaloChallenge 100x-1,000x | AtlFast3 factor of 5 on ttbar; CaloChallenge gives no Geant4 comparison |

Counted per entry, 3 are verified, 8 corrected and none entirely unverifiable. Six individual figures were not found
in any source and are removed. Five references did not exist as cited and one had the wrong volume:

- AdePT, "Amadio et al., EPJ Web Conf. 295, 11011".
- Woodcock and ATLAS tuning, "C. Bernius et al., EPJ Web Conf. 295" (cited twice).
- Tasking, "M. Asai et al., EPJ Web Conf. 295".
- G4HepEm, "M. Novák et al., EPJ Web Conf. 295".
- ATLAS Run 3 software paper, cited as EPJC 84, 733. It is EPJC 85 (2025) 234.

## 1. AdePT

#### What it does

Offloads e-, e+ and gamma transport from Geant4 to a GPU. Current versions plug in through a specialised
`G4VTrackingManager` with an asynchronous mode in which a dedicated CPU thread runs the GPU transport loop. The 2021
version used fast-simulation hooks and synchronous batches. Physics comes from G4HepEm, geometry from VecGeom (solid
or surface model), and the field from a helix stepper (uniform field) or Runge-Kutta.

#### Reported speedup

| Workload | Hardware | Result | Source |
|---|---|---|---|
| Full ATLAS calorimeter in FullSimLight, 1,000 ttbar | 1/4 Perlmutter GPU node: 1 A100 + 16 EPYC 7763 cores | 1.6x (G4HepEm alone on CPU: 1.3x) | [Diederichs, HSF/WLCG 2025 slides](https://indico.cern.ch/event/1484669/contributions/6456374/attachments/3061445/5413660/SDiederichs_AdePT_HSFWLCG_workshop_2025.pdf) |
| Same | RTX 4090 + 16-core Ryzen 9 | 0.9x on the full machine | same slides |
| CMS Run 3 geometry, ttbar, Example1 | RTX 4090 + 16-core Ryzen 9 | about 1.4x | same slides |
| CMS 2018 geometry, 100 x 10 GeV e- per event | Xeon E5-2630v3 + RTX 2070 | more than 2x throughput | [CHEP 2023 slides](https://indico.jlab.org/event/459/contributions/11427/attachments/9538/13835/CHEP2023-AdePT.pdf) |
| Simple setups | one consumer GPU with 36 SMs | about 32 CPU cores in hyperthreaded mode | same slides |

The 2025 slides add "Results cannot be extrapolated!". Not verified: Carbon's "1 A100 or RTX 3090 matches 35-65
cores in TestEm3", and "1.4x-2.4x end to end with CMS ECAL/HGCAL, ATLAS TileCal and ODD". No source names ODD. The
2.4x in the ACAT 2021 paper is a comparison between two GPU navigators, with no Geant4 timing.

References: J. Apostolakis et al., "AdePT - Enabling GPU electromagnetic transport with Geant4", EPJ Web Conf. 337,
01081 (2025), [doi:10.1051/epjconf/202533701081](https://doi.org/10.1051/epjconf/202533701081)
([open copy](https://wrap.warwick.ac.uk/id/eprint/199489/1/epjconf_chep2025_01081.pdf)). G. Amadio et al.,
"Offloading electromagnetic shower transport to GPUs", J. Phys.: Conf. Ser. 2438, 012055 (2023),
[arXiv:2209.15445](https://arxiv.org/abs/2209.15445). Code: [apt-sim/AdePT](https://github.com/apt-sim/AdePT).

#### What stops it for us

It transports only e-, e+ and gamma, so neutrons (26%) and the other hadrons stay on the GPU node's 64 host cores. Our
ECal produces millions of fine steps per event. Returning them across PCIe to the DD4hep hit callbacks (9.4% of
cycles) would hold up host threads unless hits are accumulated on the device.

[Depends on a corrected figure.] Carbon counted electrons as 35% and left positrons in the remainder. With e+ (7.2%)
included, the offloadable share is about 66%. The Perlmutter row above is the closest measurement to our hardware. If
per-core speed is equal, 1.6x on a quarter node means a full GPU node would do about 0.8 times a 128-core CPU node on
that workload.

#### Test in a week

Export ODD to GDML and build AdePT with `ADEPT_USE_SURF=ON` (the option exists, default OFF) on a Perlmutter GPU node.
Run ttbar through `examples/Example1` with hits scored on the device, and measure events per node-hour with 64 cores
and 4 A100. Carbon named `IntegrationBenchmark`; it was removed from the repository in commit f1b0dd5, and `Example1`
is the remaining example.

## 2. Celeritas

#### What it does

GPU Monte Carlo transport code from the US DOE labs, coupled to multithreaded Geant4 through its `accel` library
(`G4VTrackingManager` or fast-simulation integration). It runs e-, e+ and gamma physics, field propagation (a
Dormand-Prince integrator is in the code), and VecGeom or its own surface geometry ORANGE. ORANGE reads GDML through
`g4org`; `G4TessellatedSolid` and twisted solids are not converted. `celer-g4` exists as an app.

#### Reported speedup

| Workload | Hardware | Result | Source |
|---|---|---|---|
| EM physics, workload not named in the abstract | Summit (V100) GPUs against CPUs only | 6x to 32x | Johnson et al. 2024 (abstract) |
| ATLAS test beam, multithreaded Geant4, full hadronic physics, Celeritas for EM | not named in the abstract | 1.8x to 2.3x on GPU; 1.2x on CPU | Johnson et al. 2024 (abstract) |
| Simplified 6-cylinder CMS-like geometry, 1 GeV photons, no field | Xeon Gold 5218 + V100 | GPU about 30x a 16-core OpenMP Celeritas run; about 240 CPUs running Geant4 | Tognini et al. 2022 |
| Celeritas code optimisations, GPU against GPU | 1 A100 + 16 EPYC cores | 1.5x to 2x | Lund et al. 2025 |
| Agent-translated Compton function (CDES), about 250k inputs, function level only | 10 GB partition of an H100 | 14.9% more GPU throughput than the Celeritas Compton code; about 3% less time with transfers | Jha et al. 2026 |

References: S. R. Johnson et al., "Celeritas: Accelerating Geant4 with GPUs", EPJ Web Conf. 295, 11005 (2024),
[doi:10.1051/epjconf/202429511005](https://doi.org/10.1051/epjconf/202429511005). S. C. Tognini et al., "Celeritas:
GPU-accelerated particle transport for detector simulation in High Energy Physics experiments",
[arXiv:2203.09467](https://arxiv.org/abs/2203.09467). A. Lund et al., [arXiv:2503.17608](https://arxiv.org/abs/2503.17608). P. Jha, A. Ghosh,
V. Ganesh, ML4PS workshop, [arXiv:2609.34069](https://arxiv.org/abs/2609.34069).
Code: [celeritas-project/celeritas](https://github.com/celeritas-project/celeritas).

#### What stops it for us

The same non-EM host floor as AdePT. ORANGE conversion misses tessellated and twisted solids, and ODD would need
checking. DD4hep hit integration needs batching on the GPU side.

[Depends on a corrected figure.] Carbon read 1.8x-2.3x as a CMS-like V100/A100 result. It is an ATLAS test beam with
the hardware not given in the abstract, so it says little about a 64-core GPU node.

Jha et al. used an LLM agent with formal and numerical checks to translate two Geant4 CPU functions to CUDA:
Compton scattering, and a "Fermi" function that assigns energy and momentum to fragments of a nucleus. Against the
standalone Geant4 CPU functions they report 13.78x and 23.54x, with conversion and transfers included. Accepted code
passes differential tests at fixed tolerances (values not given) and statistical tests. Bit identity is not claimed,
so our gate would treat such code as a physics change. The paper gives no code release, and full-simulation gains
are left to future work. The authors report no existing GPU version of the Fermi function, so we read the method as
a way to write GPU kernels where none exist. Our telemetry does not yet give the Fermi function's share of CPU time.

#### Test in a week

Build `celer-g4` against our Geant4 on Perlmutter. Load ODD GDML with a uniform 3 T field on one GPU node (16 host
threads per A100). Record which ODD solids ORANGE and VecGeom fail to convert, and time host-device hit transfer.

## 3. G4HepEm and its tracking manager

#### What it does

`G4HepEmTrackingManager` implements Geant4's `G4VTrackingManager` (introduced in 11.0) for e-, e+ and gamma with
compact, table-driven EM physics. It keeps Geant4's native geometry and navigation. Sensitive detectors and user
actions run through the standard interfaces.

#### Reported speedup

| Workload | Result |
|---|---|
| 10 GeV e- in a TestEm3-like sampling calorimeter | about 2.1x |
| 20 GeV e- in the CMS HGCAL test beam | 2.2x |
| Pions in the CMS HGCAL test beam | 1.6x |
| CMS Run 3, ttbar, full detector | 14.1% less time |
| CMS Run 4 (preliminary), ttbar | 21.0% less time |
| ATLAS Run 3, ttbar, MSC substeps off (default mode) | 16.3% (20.1%) less time |

Hardware for the shower tests: two AMD EPYC 7302. CMS compares `FTFP_BERT_EMM` with `FTFP_BERT_EMH`. ATLAS uses
`FTFP_BERT_ATL_HepEm`, against a baseline that already has EMEC Woodcock tracking. Source: M. Novák, J. Hahnfeld,
B. Morgan, "G4HepEm: A Geant4 Extension for Efficient Electromagnetic Shower Simulation in High-Energy Physics",
[arXiv:2611.39772](https://arxiv.org/abs/2611.39772) (2026). The AdePT slides in entry 1 also give 1.3x on a
Perlmutter quarter node for the full ATLAS calorimeter.

Code: [Geant4/g4hepem](https://github.com/Geant4/g4hepem); the `mnovak42` URL redirects there. EPJ Web Conf. 295 has
no G4HepEm paper. The nearest is J. Hahnfeld et al., "Geant4 electromagnetic physics for Run3 and Phase2 LHC", EPJ
Web Conf. 295, 03018 (2024), [doi:10.1051/epjconf/202429503018](https://doi.org/10.1051/epjconf/202429503018).

#### What stops it for us

Whole-event gains cap around 1.2x to 1.3x. It shrinks EM physics (15.3% of cycles) and part of the stepping kernel.
Navigation (22%), field (10.3%), hadronic physics and DD4hep hits (9.4%) are untouched.

#### Test in a week

Register `G4HepEmTrackingManager` in ODD `ddsim` and run 200 ttbar events on a CPU node. Compare ECal hits with the
physics gate and record the saving. Carbon expected 18% to 22%. The sources give 14% to 21% on CMS and ATLAS. Our EM
share (about 66%) is higher than theirs, so the number has to be measured.

## 4. VecGeom, including the surface model

#### What it does

Geometry library with vectorised and CUDA-capable solids and navigators. Its surface (boundary-representation) model
is meant to remove deep solid recursion and thread divergence on GPUs. In Geant4 it is enabled with
`GEANT4_USE_USOLIDS` (`ALL`, a CMake true value, or a list of shapes). The installation guide calls it experimental.

#### Reported speedup

| Use | Workload | Result | Source |
|---|---|---|---|
| CPU, VecGeom solids in Geant4 | CMS ttbar (minbias), 2017 | 4% (11%) CPU gain | [Elvira, Geant4 meeting 2017](https://indico.cern.ch/event/647154/contributions/2719234/attachments/1528994/2393695/DElvira-CMS-CP-v3.pdf) |
| CPU | CMS ttbar (minbias), 2018 | time ratio 0.93 (0.87) | [Lund, Geant4 meeting 2018](https://indico.cern.ch/event/727112/contributions/3108802/attachments/1705098/2747180/G4-CMS-CP-Lund18.pdf) |
| CPU, cones, tubes, polycones | ATLAS ttbar | 2% to 7% depending on CPU | ATLAS, EPJC 85 (2025) 234 ([arXiv:2404.06335](https://arxiv.org/abs/2404.06335)) |
| Surface model, propagation and relocation | trackML geometry | about 2x on CPU, about 6x on GPU | [Gheata, CHEP 2023 slides](https://indico.jlab.org/event/459/contributions/11455/attachments/9539/13930/CHEP2023_VecGeom_surface_model.pdf) |
| Surface model, safety | trackML geometry | 2x slower on CPU, 2x faster on GPU | same slides |
| Surface model inside AdePT, no field | GPU | 156 s surface, 152 s BVH, 162 s Loop navigator | same slides, slide 11 |
| Surface model inside AdePT, Bz = 1 T | GPU | 184 s surface, 194 s BVH, Loop navigator marked "bug" | same slides, slide 11 |
| Surface model inside AdePT | GPU | "comparable performance to the solids model" | AdePT, EPJ Web Conf. 337, 01081 (2025) |

Not verified: Carbon's 16% to 20% CPU navigation gain, and its 2x to 4x GPU navigation gain for the surface model.
The "bug" in the CHEP 2023 table belongs to the solid Loop navigator at 1 T; it is not a thin-layer fix.

References: J. Apostolakis et al., "Surface-based GPU-friendly geometry modeling for detector simulation", EPJ Web
Conf. 295, 03039 (2024), [doi:10.1051/epjconf/202429503039](https://doi.org/10.1051/epjconf/202429503039). Code:
[gitlab.cern.ch/VecGeom/VecGeom](https://gitlab.cern.ch/VecGeom/VecGeom).

#### What stops it for us

On CPU, solid distance code is a small part of our 22% navigation share (solids are 3.1% of cycles). The likely gain
is under 1.1x, in line with the 2% to 7% above. On GPU the surface model does not yet cover every solid, and it helps
only the offloaded EM tracks.

[Depends on a corrected figure.] Synthesis step 4 assumed the surface model speeds GPU navigation. The sources show
parity with solids.

#### Test in a week

Build Geant4 with `-DGEANT4_USE_USOLIDS=ALL` and measure the navigation share in perf on ODD. Run VecGeom's
`test/surfaces/testRaytracing` on the ODD calorimeters to list unsupported solids. It loads GDML and converts it to
surfaces; it is a test program rather than a packaged tool.

## 5. Opticks

#### What it does

Moves optical photon simulation (scattering, absorption, re-emission, boundary processes, detection) to NVIDIA GPUs.
Geant4 geometry is translated into CSG for ray tracing "without approximation". Since the OptiX 7 rewrite it is CUDA
based, with OptiX used only for intersection tests.

#### Reported speedup

More than 1,500 times single-threaded Geant4 for optical photons. This is on one NVIDIA Turing (first-generation RTX)
GPU with the full JUNO analytic geometry. Source: S. Blyth, "Meeting the challenge of JUNO simulation with Opticks:
GPU optical photon acceleration via NVIDIA OptiX", EPJ Web Conf. 245, 11003 (2020),
[doi:10.1051/epjconf/202024511003](https://doi.org/10.1051/epjconf/202024511003).

The 2019 paper Carbon cited only says a large speedup is "expected": S. Blyth, EPJ Web Conf. 214, 02027,
[doi:10.1051/epjconf/201921402027](https://doi.org/10.1051/epjconf/201921402027). Later paper: S. C. Blyth, EPJ Web
Conf. 295, 11014 (2024), [doi:10.1051/epjconf/202429511014](https://doi.org/10.1051/epjconf/202429511014). Code:
[simoncblyth/opticks](https://github.com/simoncblyth/opticks); its README says the Bitbucket copy is months behind.

#### What stops it for us

No overlap with our cost map. ODD with `FTFP_BERT` does not produce optical photons, and our "photons 24.8%" are
gamma rays that shower. The A100 also has no RT cores: NVIDIA's Ampere page lists RT cores for the A40 only.

#### Test in a week

None on ODD. At most half a day reading its CSG tree handling, if ODD Boolean solids fail VecGeom or ORANGE conversion.

## 6. Geant4 tasking and sub-event parallelism

#### What it does

Since Geant4 11.0 the default run manager from `G4RunManagerFactory` is `G4TaskRunManager`, built on PTL with
optional TBB ([11.0 release notes](https://geant4.web.cern.ch/download/release-notes/notes-v11.0.0.html)). Sub-event
parallelism splits one event into sub-events that workers process and merge back. The first `G4SubEvent` structures
came in [Geant4 11.2](https://geant4.web.cern.ch/download/release-notes/notes-v11.2.0.html). The first full
implementation, with `G4SubEvtRunManager`, is in
[Geant4 11.3](https://geant4.web.cern.ch/download/release-notes/notes-v11.3.0.html).

#### Reported speedup

Not verified. No source gives a throughput figure for tasking against `G4MTRunManager`, and the cited Asai paper was
not found. Asai's
[slides "Toward Sub-Event Parallelism"](https://indico.cern.ch/event/1307331/contributions/5558287/attachments/2721645/4728571/TowardSubEventParallelism.pdf)
describe the plan with no performance numbers.

#### What stops it for us

With 10^9 independent events, event-level parallelism already fills every core. Splitting single events across
threads adds queue and merge cost without cutting instructions per event. Sub-event queues may matter only for
feeding 4 A100s from 64 host threads.

#### Test in a week

Compare 128 and 256 hardware threads on a CPU node with NUMA pinning. Carbon's expected 15% to 25% SMT gain has no
source. Our baseline already has layout runs to start from: the best in-loop layout, 128 processes x 2 threads, did
15,415 events per node-hour.

## 7. GeantV

#### What it does

A 2013-2019 prototype that gathered tracks from several events into per-volume and per-process "baskets", to run EM
physics, geometry and field with SIMD instructions.

#### Reported speedup

| Workload | CPU | GeantV over Geant4 10.5 |
|---|---|---|
| Sixteen 10 GeV electrons, CMS detector | Intel E2620 (Sandy Bridge) | 2.12x |
| Same | Intel E2680 (Broadwell) | 1.43x |
| Same | AMD Opteron 6128 | 1.53x |
| CMSSW, EM-only list, two 50 GeV electrons, 3.8 T, one thread | three Intel Xeon models | 1.66x to 2.63x |
| Same, full thread count | same | 1.18x to 2.18x |

Vectorising each module gained 0% to 12% over scalar mode. The authors write that "the performance gain from the
vectorization of the individual software components is largely lost in the process of reshuffling the particles".
They credit most of the speedup to data and code locality and more compact code. Limits named in the paper:
basketising overhead of 10% to 25%, gather/scatter and memcpy costs, starvation at the event tail, and worse thread
scaling than Geant4. Reference: G. Amadio et al., Comput. Softw. Big Sci. 5, 3 (2021),
[arXiv:2005.00949](https://arxiv.org/abs/2005.00949).

Corrected: Carbon's 1.5x-2.4x against Geant4 10.4 on Haswell and Skylake. Also corrected: its 15%-30% from SIMD. Removed: "worse
cache misses", since the paper reports fewer instruction-cache misses than Geant4. Also removed: "rewriting hadronic
physics was untenable", which is not in the paper (the prototype vectorised EM only).

#### What stops it for us

A discontinued prototype with no hadronic physics and no DD4hep integration. Its lesson is against SIMD basketising
of low-energy shower tails.

#### Test in a week

None. Its surviving pieces are G4HepEm and VecGeom (entries 3 and 4).

## 8. Woodcock tracking

#### What it does

Delta tracking for photons. Inside a region, gamma tracks step with the largest total cross section over the region's
materials and skip boundary intersections. Fictitious collisions are rejected with a material lookup. It is not in
stock Geant4: the official 11.0 to 11.4 release notes do not mention it. `G4WoodcockProcess` lives in ATLAS-patched
Geant4 tags ([v10.6.3.4](https://gitlab.cern.ch/mnovak/geant4/-/tags/v10.6.3.4)). A general multi-region version is
in G4HepEm (arXiv:2611.39772).

#### Reported speedup

In the ATLAS EMEC, about 50% fewer photon steps and 17.5% faster ttbar simulation in Athena, added in the MC23
campaign. No source names the CPU. Sources: ATLAS, "Software and computing for Run 3 of the ATLAS experiment at the
LHC", Eur. Phys. J. C 85 (2025) 234, [arXiv:2404.06335](https://arxiv.org/abs/2404.06335); B. Morgan,
[CHEP 2024 slides](https://indico.cern.ch/event/1338689/contributions/6015953/attachments/2951138/5188513/OptimizingATLASGeant4Simulation-BenMorgan-CHEP2024.pdf).
The G4HepEm paper gives about 18%. The cited Bernius paper was not found.

#### What stops it for us

It works for neutral particles and is wired for gammas only (24.8% of our time), so e- and e+ are left out. In a
tungsten-silicon ECal the cross-section contrast between absorber and sensor is large at 0.1 to 1 MeV, where we spend
39.7% of our time. Many null collisions are expected unless a low-energy floor is applied. Carbon's "more than 50x"
ratio for tungsten over silicon has no source and should be computed from the material tables before we rely on it.

#### Test in a week

Enable Woodcock tracking on the ODD ECal region through G4HepEm; Carbon wrote `G4GammaGeneralProcess`, which has no
Woodcock mode in stock Geant4. Scan the low-energy floor from 0.2 MeV up to 2 MeV. Measure the change in Transportation
time (46.4%) and navigation (22%).

## 9. ATLAS and CMS Geant4 tuning for Run 3

#### What it does

Production CPU tuning: range cuts, `G4GammaGeneralProcess`, Russian roulette for neutrons and photons, time cuts,
VecGeom for some solids, a custom EMEC solid, a single static library and link-time optimisation. ATLAS also uses
Woodcock tracking. Frozen showers (pre-simulated forward calorimeter showers) are a fast-simulation shortcut.

#### Reported speedup

| Item | Result (ttbar) | Source |
|---|---|---|
| ATLAS Run 2 to Run 3 (MC23) | 48% less CPU per event, 92% more events for the same CPU | EPJC 85 (2025) 234 |
| ATLAS throughput, 1,000 WLCG jobs x 100 ttbar | factor 1.84 | [Chapman, PoS(ICHEP2024)1000](https://pos.sissa.it/476/1000/pdf) |
| CMS Run 2 (13 TeV) to Run 3 (14 TeV), CPU time per event, 500 events, single thread | 32% lower for ttbar (1 / 0.68 = 1.47x); 27% (T1tttt), 36% (minimum bias) | Srimanobhas et al., EPJ Web Conf. 295, 03017 (2024), [proceedings PDF](https://indico.jlab.org/event/459/papers/11421/files/1262-CHEP_2023_20240108.pdf) |
| ATLAS neutron and photon Russian roulette (thresholds and weights not given in this source) | about 10% | PoS(ICHEP2024)1000 |
| ATLAS EM range cuts | 6% to 10% | same |
| ATLAS `G4GammaGeneralProcess` | 3% | same |
| ATLAS VecGeom solids | 2% to 7% | same |
| ATLAS EMEC custom solid | 5% to 6% | same |
| ATLAS Woodcock in EMEC | 17.5% | same |
| ATLAS static "Big Library" | 5% to 7% | same |
| ATLAS link-time optimisation | about 5% | same |
| ATLAS frozen showers (in use since Run 2) | about 25% less ttbar time | EPJC 85 (2025) 234 |
| ATLAS summary, ACAT 2022 | 33% less CPU on an AMD EPYC 7302 | [ATL-SOFT-PROC-2023-002](https://indico.cern.ch/event/1106990/papers/4991201/files/11661-ATL-SOFT-PROC-2023-002.pdf) |

The per-technique numbers are measured one at a time and do not add.

| CMS default in [g4SimHits_cfi.py](https://raw.githubusercontent.com/cms-sw/cmssw/master/SimG4Core/Application/python/g4SimHits_cfi.py) | Value |
|---|---|
| Maximum track time | 500 ns (2,000 ns forward) |
| Neutron Russian roulette | below 10 MeV, survival probability 0.1 (survivor weight 10) |
| Gamma Russian roulette | below 5 MeV, survival probability 0.3 (survivor weight 3.3) |

`G4NeutronKiller` is a stock Geant4 class with no default time cut; its threshold is `DBL_MAX`
([source](https://geant4.kek.jp/lxr/source/processes/transportation/src/G4NeutronKiller.cc)).

Corrected: the ATLAS citation is EPJC 85 (2025) 234. "Both doubled" holds for ATLAS only. Frozen showers were already
in Run 2 production. Not verified: any allocator (`jemalloc`) gain, and the figures of the CMS paper in EPJ Web Conf.
251 (page not reachable).

#### What stops it for us

Frozen showers are fast simulation, so they fall under decision 0003 and outside exact transport.

[Depends on a corrected figure.] Carbon estimated that stacking the exact-transport tunings gives 2.0x to 2.6x. ATLAS
reached 1.84x to 1.92x with the full set, Woodcock and EMEC work included. CMS reached about 1.47x (32% less ttbar CPU time). So 2x is an
optimistic bound for us, and the gap to the target stays large either way.

#### Test in a week

1. Rebuild Geant4 and DD4hep statically with `-O3 -march=znver3 -flto`.
2. Russian roulette for neutrons and photons with ATLAS-like settings, and an explicit neutron time cut (`G4NeutronKiller` has none by default; CMS uses 500 ns).
3. Larger range cuts in passive absorbers, sensor cuts unchanged.

Each goes through the physics gate.

## 10. GPU neutron transport

#### What it does

Reactor codes run continuous-energy neutron transport below 20 MeV on GPUs. They use "event-based" loops that queue
tracks by stage (lookup, flight, collision) to reduce divergence. HEP GPU codes do not do this yet.

#### Reported speedup

| Code | Workload | Hardware | Result | Source |
|---|---|---|---|---|
| Shift | depleted small modular reactor core | 1 V100 (P100) | more than 150 (90) CPU cores | S. P. Hamilton, T. M. Evans, Ann. Nucl. Energy 128, 236 (2019), [OSTI 1492181](https://www.osti.gov/biblio/1492181) |
| OpenMC | depleted-fuel pincell | 1 A100 against a dual Xeon Platinum 8260 node (48 cores) | 5.4x the node | Morgan et al., [arXiv:2402.08161](https://arxiv.org/abs/2402.08161), quoting Tramm et al. |
| MC-GPU | x-ray imaging of a voxelised phantom | 1 GPU against 1 CPU core | 27x | A. Badal, A. Badano, Med. Phys. 36, 4878 (2009), [doi:10.1118/1.3231824](https://doi.org/10.1118/1.3231824) |

OpenMC primary: J. Tramm et al., "Performance Portable Monte Carlo Particle Transport on Intel, NVIDIA, and AMD GPUs",
[arXiv:2403.12345](https://arxiv.org/abs/2403.12345) (2024). Earlier: J. R. Tramm et al., "Toward Portable GPU
Acceleration of the OpenMC Monte Carlo Particle Transport Code",
[PHYSOR 2022](https://www.ans.org/pubs/proceedings/article-51248/). Neither states "1 A100 equals about 200 Xeon
cores". By our arithmetic, 5.4 times a 48-core node is roughly 260 cores. The MC-GPU README says 20x to 40x
([DIDSR/MCGPU](https://github.com/DIDSR/MCGPU)). PRAGMA (Seoul National University) and LLNL Mercury/Imp
([OSTI 1559415](https://www.osti.gov/biblio/1559415-status-llnl-monte-carlo-transport-codes-sierra-gpus)) exist; their
numbers were not checked.

Celeritas, corrected: its [v0.5.0 release notes](https://github.com/celeritas-project/celeritas/releases/tag/v0.5.0) list "High-energy neutron physics" as a prototype. The code has CHIPS elastic
scattering, a Bertini-like inelastic model and neutron capture. It has no evaluated-data transport below 20 MeV, the
reverse of Carbon's description.

#### What stops it for us

Reactor codes handle neutrons below 20 MeV in reactor geometry, with no field, no DD4hep and no GeV hadronic physics.
Porting all of `FTFP_BERT` to GPU is a multi-year job.

#### Test in a week

A stepping-action profiler in ODD `ddsim` that splits neutron time (26.3%) by kinetic energy and by global time. The
energy bins: below 1 MeV, up to 20 MeV, and above. The time split: inside and outside the readout window. The cost
map already puts 7.9% of time in neutrons at 0.1 to 1 MeV, as a starting point.

## 11. Fast simulation, for context

#### What it does

Replaces calorimeter showers through `G4VFastSimulationModel` regions with parameterisations or generative models:
ATLAS AtlFast3, Geant4 example Par04, CaloChallenge models.

#### Reported speedup

AtlFast3 was timed on 1,000 ttbar events on an 8-core Xeon E5 at 3.2 GHz. Geant4 takes 167 s per event and AtlFast3
32 s, "a factor of five". The calorimeter part alone is O(500) faster. Source: ATLAS, "AtlFast3: the next generation
of fast simulation in ATLAS", Comput. Softw. Big Sci. 6, 7 (2022), [arXiv:2109.02551](https://arxiv.org/abs/2109.02551).

CaloChallenge: C. Krause et al., "CaloChallenge 2022: A Community Challenge for Fast Calorimeter Simulation",
[arXiv:2410.21611](https://arxiv.org/abs/2410.21611). It reports generation time per shower on a Xeon Gold 6138 and
an A100, with the fastest models at about 1 ms or less per shower. It has no Geant4 comparison.

Par04 is in `examples/extended/parameterisations/Par04` and runs ONNX Runtime, LWTNN or LibTorch inference
([README](https://raw.githubusercontent.com/Geant4/geant4/master/examples/extended/parameterisations/Par04/README.md)).

Corrected: AtlFast3 "3x to 15x"; the paper gives a factor of 5 on ttbar. Not verified: "100x to 1,000x" for
CaloChallenge models against Geant4.

#### What stops it for us

These are shortcuts rather than exact transport. Under decision 0003 a shortcut is allowed only where its difference
from the reference is measured and negligible. Training also needs large full-simulation samples.

#### Test in a week

Carbon proposed a Par04-style region that kills e-, e+ and gamma at calorimeter entry, to measure the non-EM host
floor. The free-calorimeter bound (issue 1) already gives a related number: 1.38 core-s per event with the
calorimeters killed. That run also kills neutrons in the calorimeters, so an EM-only kill is still a useful separate
run.

## Synthesis (Carbon, checked)

Carbon's argument, with the arithmetic redone on our numbers. Carbon used 25 to 31 CPU-s per event. The checked
column uses our measured range, 23.9 to 30.8. T is the stock core-s per event.

### Baseline and target

| Quantity | Carbon | Checked |
|---|---|---|
| Events per node-hour, 128 cores all busy | 14,900 to 18,400 | 14,960 to 19,280 |
| Node-hours for 10^9 events, ideal | 54,300 to 67,300 | 51,900 to 66,800 |
| Node-hours for 10^9 events, measured stock (13,963 per node-hour) | not given | 71,600 |
| Gain needed for 10,000 node-hours, against ideal | 5.4x to 6.7x | 5.2x to 6.7x |
| Gain needed, against measured 258 node-ms | not given | 7.2x |
| Host budget on a 64-core GPU node, whole 36 node-ms | 2.30 core-s | 2.30 core-s |
| Host budget with the strategy's 20 node-ms for Geant4 | not given | 1.28 core-s |

Correction to the framing: Carbon gave Geant4 the whole 36 node-ms. That budget covers the whole chain, and the
strategy gives Geant4 20 node-ms of it. The free-calorimeter bound also puts the rest of the chain at about
120 node-ms today. So Geant4 work alone is not enough to reach the target.

### The EM-only GPU ceiling

Carbon took the offloadable share as electrons plus photons, 60%. The cost map also has e+ at 7.2%, and AdePT and
Celeritas transport e+ too. The offloadable share is then about 66%. The remainder is about 34%: neutrons 26.3% and
everything else 7.2%.

Assume an infinitely fast GPU and no host cost for the offload. A GPU node then does 64 / (remainder x T) events per
second, and a CPU node does 128 / T. The ratio does not depend on T.

| Remainder on host | GPU node over stock CPU node | Node-hours for 10^9 | Per-core Amdahl limit |
|---|---|---|---|
| 40% (Carbon) | 1.25x | 41,500 to 53,500 (Carbon: 43,400 to 53,800) | 2.5x |
| 33.5% (e+ offloaded too) | 1.49x | 34,800 to 44,800 | 3.0x |

Carbon's 1.25x ceiling is sound arithmetic for its inputs, but the inputs leave out e+. The bound is about 1.5x. The
conclusion holds in direction: an EM-only offload with an untouched host stays far from the 5.2x to 7.2x needed.

The measured numbers sit under the bound. AdePT on a quarter Perlmutter node gave 1.6x over the same 16 cores (full
ATLAS calorimeter, ttbar). Scaled to a full node, that is about 0.8x of a CPU node.

Carbon's "realistic" case does not follow from its own inputs:

| Input or result | Value |
|---|---|
| Share offloaded | 54% |
| Each A100 | 10 core-equivalents |
| GPU rate, 40 core-equivalents for 0.54 T | 74 / T events per second |
| Host rate, 64 cores for 0.46 T | 139 / T events per second |
| Node over stock CPU node | about 0.58x |

The GPUs are the bottleneck in this case. Carbon wrote "about 1.0x parity while starving all 4 A100s"; with these
inputs the A100s set the limit. The AdePT quarter-node result is a different quantity: 1.6x on 16 cores means one A100
adds about 9.6 cores' worth of node throughput. That is a net node figure. The table above uses EM-only core-equivalents,
and the EM share of that workload is not given, so the two cannot be compared directly.

### Host floor and the tuned plateau

| Quantity | Carbon | Checked |
|---|---|---|
| Neutron time per event | 6.5 to 8.1 core-s | 6.3 to 8.1 core-s |
| Neutrons over the 2.30 core-s host budget | 2.8x to 3.5x | 2.7x to 3.5x |
| Neutrons over the 1.28 core-s Geant4 host budget | not given | 4.9x to 6.3x |
| Tuned plateau, host 3.2 to 4.2 core-s: events per second | not given | 15.2 to 20.0 |
| Tuned plateau, node-hours for 10^9 | 11,500 to 16,000 | 13,900 to 18,200 |
| Tuned plateau over stock CPU node | 3.8x to 4.8x | about 3.7x |

The plateau row pairs each host time with its own baseline. Carbon also assumed 18 to 25 events per second from
4 A100s, with no source. With the EM share at 66.5%, that implies each A100 does the EM work of about 72 to 128
cores. For comparison, the AdePT Perlmutter measurement adds about 9.6 cores of net node throughput per A100.

Other items in Carbon's synthesis:

- "~7.8M events per 128-core node over 10,000 node-hours" equals 10^9 / 128 and does not follow from the inputs; dropped.
- The "2.5x to 3.2x" CPU bar after step 3 has no source. The nearest evidence is the full ATLAS Run 3 campaign (1.84x to 1.92x) and CMS (about 1.47x).
- "68% Transportation steps" in step 2 holds as a step share. Transportation is 46.4% of time, and the ECal is 68% of time.
- The DD4hep (9.4%), navigation (22%) and field (10.3%) shares match our perf table.
- The share for 0.1 to 1 MeV (39.7%) matches the cost map.

### Testing order, Carbon's, with the checked changes

1. Host and DD4hep (weeks 1-2): static build with LTO and `znver3`, SMT and NUMA pinning, slimmer DD4hep hit handling, an EM-only kill run next to the free-calorimeter bound, and the neutron energy and time profiler.
2. Variance and step reduction (weeks 2-3): neutron and photon Russian roulette, an explicit neutron time cut, range cuts by region, field stepper parameters. Each through the physics gate.
3. Drop-in CPU accelerators (weeks 3-4): G4HepEm tracking manager, VecGeom solids, ECal Woodcock tracking through G4HepEm. The combined gain is unknown; the ATLAS and CMS totals above are the nearest evidence.
4. Calorimeter EM offload (months 2-3): AdePT and Celeritas on ODD with hits accumulated on the device, on 64 cores and 4 A100. In AdePT the surface model is at parity with solids, so the geometry choice is about solid coverage rather than speed. This replaces the EM gains of step 3 and multiplies those of steps 1 and 2.
5. Neutron transport on GPU (month 3 onward): only if host work after the earlier steps stays above the host budget. Celeritas has no evaluated-data neutron transport below 20 MeV today, so this would be new work modelled on OpenMC or Shift.
