# The physics gate: reference sample and test

Decision [0005](../decisions/0005-physics-gate-design.md). A change that is not bit-identical is accepted only if
the agreed downstream quantities move by less than 0.1%, on a sample that can resolve 0.1%
([handbook](../lab/handbook.md), "Acceptance"). This page fixes the quantities, describes the reference sample and
the tool, and gives what the sample can resolve.

## Design

1. The quantities are fixed here, before any change is tested against them.
2. The reference is 102,400 golden events, simulated once with stock Geant4 and passed through the chain after
   Geant4. They are the Release 1 generator files left on disk.
3. A test sample is made from the same generator events, so every difference is taken event by event. Most of the
   spread of a ttbar sample comes from the generator event, and it cancels in the difference.
4. The reference runs with the DD4hep seeding patch of [issue 10](reproducibility.md). With it the random numbers
   of an event depend on the run seed and the position of the event in its file only. A test with the same seeds
   then shares its random numbers with the reference until the change first acts.
5. Every result states the difference, its standard error and the smallest shift the sample resolves. A quantity
   passes only if the sample would have shown a shift of 0.1%.

## Quantities

Fixed on 2026-12-08. A change to this list is a decision of its own.

| Stage | Quantity | Columns of the event summary |
|---|---|---|
| Generation | cross-section after merging, per run | MadGraph log, `bench/generation/gen_physics.sh` |
| Generation | fraction of requested events that survive the merging, per run | the same |
| Generation | number of final-state particles; those with pT > 1 GeV and \|eta\| < 2.5, and their summed pT | `stable`, `central`, `central_sumpt` |
| Generation | pT spectrum of the central particles, six bins from 1 GeV | `pt_*` |
| Generation | \|eta\| spectrum of particles with pT > 1 GeV, six bins | `eta_*` |
| Geant4 | tracker hits from the simulation, all and per subdetector, and their summed deposit | `tracker_simhits*`, `tracker_simhit_de` |
| Geant4 | particles kept in the truth record | `particles` |
| Tracking | tracker measurements, all and per subdetector, and their channels | `tracker_hits*`, `tracker_hit_channels` |
| Tracking | tracks, truth tracks, hits on them, hits per track, matched fraction | `tracks`, `truth_tracks`, `*_hits`, `hits_per_track`, `matched_fraction` |
| Tracking | mean absolute residual of d0, z0, phi, theta and q/p against the matched particle, and the mean residual | `res_abs_*`, `bias_*` |
| Calorimeter | cells and energy, all and per subdetector; clusters and their energy | `calo_cells*`, `calo_energy*`, `calo_clusters`, `calo_cluster_energy` |
| Particle flow | particle-flow objects and their energy: all, charged, photons, neutral hadrons; energy per object | `pfos*`, `pfo_energy*`, `energy_per_pfo` |

Subdetectors carry the detector codes of the ColliderML tables. The tracker has codes 0 to 8. The calorimeters
have codes 9 to 14. Residuals: a track is matched to the particle in `majority_particle_id`. phi, theta and q/p are
compared at the vertex of the particle. d0 and z0 are compared for particles made within 1 mm of the beam line.
Each absolute residual is clipped:

| d0 | z0 | phi | theta | q/p |
|---|---|---|---|---|
| 0.5 mm | 2 mm | 10 mrad | 10 mrad | 50% |

## Tools

| Tool | What it does |
|---|---|
| `bench/jobs/reference_g4_job.sh`, `bench/gate/reference_g4.sh` | Geant4 for a list of generator files, one process per file, seed = run number |
| `bench/jobs/reference_chain_job.sh`, `bench/gate/reference_chain.sh` | tracking, Pandora and tables in the packed layout of [chain.md](chain.md), then the summaries |
| `bench/gate/event_summary.py` | one row per event with the sums and counts behind the quantities above |
| `bench/gate/gen_event_summary.py` | the same for a generator file (HepMC2 or HepMC3 text) |
| `bench/gate/physics_gate.py` | reference against test: difference, standard error, verdict per quantity |
| `bench/gate/gate_power.py` | what a paired test resolves, from replicas of the same generator events |

Naming an event. The chain numbers events by their position in the simulation output, and with threads that order
changes from run to run. In the 16 golden replicas of [chain.md](chain.md) about half of the events of a run have
another position in the next run. The summary therefore carries `gen_key`, made from the bits of the generator
momentum of the first particle. It is the same in every simulation of a generator event and unique in each sample
we checked.

For a quantity with per-event values r in the reference and t in the test, `physics_gate.py` prints the relative
difference mean(t - r) / mean(r) and its standard error sd(t - r) / sqrt(N) / mean(r). A ratio of two sums, such as
a mean residual per track, is linearised first. The verdict at 0.1%, with d the difference and s its standard
error:

- pass: \|d\| < 0.1% and 2 s <= 0.1%;
- fail: \|d\| >= 0.1% and \|d\| > 3 s (three standard errors, because some sixty quantities are tested at once);
- unresolved: everything else.

Checks of the tool. A copy of a summary with the calorimeter energy scaled by 1.003 fails on that quantity and
passes on the others. The chain was run twice on the same Geant4 file of 1,024 events, once on CFS and once on scratch. All 66
quantities have zero difference. The CFS run is from jobs 62883038 and 62886018, the scratch run from job 62908101.

## The reference sample

| | |
|---|---|
| Generator events | 102,400: Release 1 runs 1000 to 1158 (even numbers), 1,280 events each; checksums in `input_SHA256SUMS` |
| Geant4 | 11.3.2 and `FTFP_BERT` from the pinned image, golden steering, DD4hep with the seeding patch; one process per file, 12 threads, seed = run number |
| Geant4 job | 62908101, 4 nodes, 20 processes per node, 2 h 06 min; all 80 runs ended with code 0 |
| Chain job | 62911058, 8 debug nodes, 10 runs per node, 21 min; the tables of run 1040 again in job 62911514 |
| Summary | 102,400 rows, 102,400 distinct `gen_key`, no missing value; one file of 29 MB |
| Node-hours | 11.3 for these three jobs and one failed start (62910945) |

The first 1,024 events of run 1000 are the golden input of [golden_unit.md](golden_unit.md).

The Geant4 job spent its first 18 minutes copying the Geant4 data from CFS to the nodes. From the first process
start to the last exit the 80 runs took 6,419 s, or 251 node-ms per event. This is not a ledger figure: the layout
and the DD4hep build differ from the baseline. Job 62910945 stopped after a minute, because the v23 digitisation
config names its seeds for runs 0 to 999 only; the chain now numbers its units from 0. In job 62911058 the
container of one tables unit did not start (`pasta failed with exit code 1`), and that unit alone was run again.

The summary is at `Geant5_work/gate/summaries/reference_102400.parquet` on CFS (SHA-256 `e675fde2...52ffb97`).
The full outputs, 646 GB from Geant4 plus the chain files, are on scratch and will be purged. Any run can be made
again from its input file and its seed. Result files:
[`results/physics-gate-2026-12-08/`](https://github.com/murnanedaniel/Geant5/tree/main/results/physics-gate-2026-12-08).

## What the sample resolves

Standard error of a relative difference between the reference and a test sample of the same 102,400 events. The
paired column is for a test with its own random numbers. It comes from the 16 golden replicas of
[chain.md](chain.md): 1,024 generator events, each simulated 16 times with other seeds (`gate_power.py`,
`power_replicas.json`). The unpaired column is for an independent sample of the same size.

| Quantity | Reference mean | Unpaired, % | Paired, other seeds, % |
|---|---|---|---|
| `tracker_simhits` | 4,232.6 | 0.122 | 0.038 |
| `tracker_hits` | 4,016.2 | 0.122 | 0.037 |
| `tracks` | 61.77 | 0.137 | 0.018 |
| `truth_tracks` | 49.83 | 0.144 | 0.016 |
| `particles` | 7,196.9 | 0.237 | 0.048 |
| `calo_cells` | 31,012 | 0.158 | 0.023 |
| `calo_energy` (GeV) | 997.1 | 0.197 | 0.019 |
| `calo_energy_det10` | 356.3 | 0.246 | 0.035 |
| `calo_energy_det13` | 55.36 | 0.336 | 0.091 |
| `calo_clusters` | 265.5 | 0.113 | 0.029 |
| `pfos` | 268.1 | 0.113 | 0.029 |
| `pfo_energy` (GeV) | 1,371.8 | 0.199 | 0.026 |
| `pfo_energy_neutral_hadron` | 371.1 | 0.244 | 0.074 |

Over all 53 counts and sums the paired standard error is 0.015% to 0.091%. The unpaired one is 0.11% to 0.50%.
The pass rule asks for two standard errors within 0.1%. With other seeds, 21 of the 53 meet it: the totals of
every stage. The 32 others are per-subdetector counts and energies and the particle-flow energy by type. They
resolve 0.10% to 0.18%. The residuals are not in this table. In 1,024 paired events their standard errors are
0.7% to 1.5%. At the size of the reference that scales to 0.07% to 0.15%.

So a test with other seeds settles the totals and leaves the finer quantities unresolved at 0.1%. Common seeds
should do better, and we have not measured by how much: that needs a first change that is not bit-identical. A test
on fewer events loses as the square root: 10,000 events resolve 3.2 times less.

## First use: generation in the packed layout

The ledger rows of [generation_packed.md](generation_packed.md) are pending this gate. This test cannot be paired.
A MadGraph run draws its events from its seed, its integration grids and the way its channels are cut into jobs.
The build in the image has its own grids, and the packed layout cuts the channels differently. No event of the new
sample is the same event as one in Release 1. The comparison is between two independent samples, and the events
carry signed weights: 34% are negative, which leaves about a tenth of the statistical weight.

Reference: the 102,400 Release 1 events. Test: the 259,268 events of the ledger layout (16 runs per node,
`nevt_job = 50`, job 62883241). Weighted means per event, `physics_gate.py --weighted`.

| Quantity | Release 1 | Packed | Difference, % | Standard error, % |
|---|---|---|---|---|
| `stable` | 249.2 | 249.0 | -0.06 | 0.29 |
| `central` | 80.61 | 80.69 | +0.10 | 0.42 |
| `central_sumpt` (GeV) | 478.7 | 479.2 | +0.12 | 0.58 |
| `pt_1_2` | 29.14 | 29.24 | +0.36 | 0.47 |
| `pt_2_5` | 27.98 | 27.95 | -0.11 | 0.48 |
| `pt_5_10` | 12.72 | 12.73 | +0.08 | 0.56 |
| `pt_10_20` | 6.679 | 6.675 | -0.06 | 0.71 |
| `pt_20_50` | 3.214 | 3.202 | -0.36 | 0.98 |
| `pt_50_inf` | 0.878 | 0.887 | +1.07 | 1.64 |
| `eta_0_0.5` | 21.76 | 21.92 | +0.72 | 0.88 |
| `eta_0.5_1` | 20.11 | 19.91 | -0.97 | 0.77 |
| `eta_1_1.5` | 16.84 | 16.83 | -0.09 | 0.82 |
| `eta_1.5_2.5` | 21.90 | 22.03 | +0.61 | 0.83 |
| `eta_2.5_4` | 11.62 | 11.60 | -0.19 | 1.12 |
| `eta_4_inf` | 3.121 | 3.118 | -0.10 | 1.39 |

The two per-run quantities are those of [generation_packed.md](generation_packed.md). The cross-section differs
by +0.90% ± 0.59%. The merging survival differs by -0.01% ± 0.17%.

Verdict: 0 pass, 0 fail, 15 unresolved. No quantity differs by more than 1.3 standard errors, and none is
resolved at 0.1%. The rows stay pending. The other layouts of job 62883241 give the same verdict
(`gate_gen_*.json`).

What 0.1% would cost here. The best quantity, `stable`, has a standard error of 0.29%. Two standard errors within
0.1% need about 5 million events on each side. The spectrum above 50 GeV needs about 30 times more. The
Release 1 side cannot be made again in the image, since the image has its own build of the process. The
gate as written is out of reach for a generation change that cannot be paired.

## Second use: the seeding patch against stock DD4hep

The reference uses the seeding patch, and the baseline and the chain benchmarks used the stock DD4hep of the image.
The 16 golden replicas are stock runs of the first 1,024 events of run 1000, so they pair with the reference. Test:
the mean of the 16 replicas per generator event. Result (`gate_stock_dd4hep_golden1024.json`): 0 fail, 1 pass,
65 unresolved. No quantity differs by more than 1.5 standard errors. With 1,024 generator events the totals are
resolved to 0.2% to 0.6%. This shows that nothing large moved. It is not a pass at 0.1%.
