# The physics gate: reference sample and test

Decision [0005](../decisions/0005-physics-gate-design.md). A change that is not bit-identical is accepted only if
the agreed downstream quantities move by less than 0.1%, on a sample that can resolve 0.1%
([handbook](../lab/handbook.md), "Acceptance"). This page fixes the quantities, describes the reference sample and
the tool, and gives what the sample can resolve.

## Design

1. The quantities are fixed here, before any change is tested against them.
2. The reference is 102,400 golden events: the 80 Release 1 generator files left on disk (1,280 events each),
   simulated once with stock Geant4 and passed through the chain after Geant4.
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

Subdetectors carry the detector codes of the ColliderML tables (0 to 8 in the tracker, 9 to 14 in the
calorimeters). Residuals: a track is matched to the particle in `majority_particle_id`. phi, theta and q/p are
compared at the vertex of the particle. d0 and z0 are compared for particles made within 1 mm of the beam line.
Each absolute residual is clipped (0.5 mm, 2 mm, 10 mrad, 10 mrad, 50%).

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
changes from run to run. In the 16 golden replicas of [chain.md](chain.md) about half of the events of a run sit at
another position than in the next run. The summary therefore carries `gen_key`, made from the bits of the generator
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
passes on the others. The chain run twice on the same Geant4 file (once on CFS in job 62886018, once packed on
scratch in job 62908101) gives 66 of 66 quantities with zero difference in 1,024 events.

RESULTS_PLACEHOLDER
