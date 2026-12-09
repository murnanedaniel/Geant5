# Calorimeter stepping: G4HepEm, Woodcock tracking and a slab estimate

WP4. Measured on 2026-12-09 in the pinned image on Perlmutter CPU nodes. Geant4 is 241 of the 330 node-ms per
event of the chain, and most of its steps are in the calorimeters. This page tests changes to how those steps are
made, against the physics gate of [decision 0005](../decisions/0005-physics-gate-design.md). Result files are in
`results/calo-steps-2026-12-09/`.

No change on this page is accepted. The closest is G4HepEm for photons only, with Woodcock tracking in the two ECal
regions (`hepem_g_wdt` below). On the full reference the total calorimeter cells and energy pass the gate,
but the simulated hits of two long-strip tracker detectors move by about 0.25%, so it does not pass.

## The candidates

| Name | What changes | Build |
|---|---|---|
| `stock` | nothing: the image build | image |
| `combined` | the three exact patches of `stack/patches` ([page](exact_combined.md)) | rebuilt |
| `gg` | `/process/em/UseGeneralProcess true` | combined |
| `twm` | `/process/em/transportationWithMsc Enabled` | combined |
| `hepem` | G4HepEm tracking manager for e-, e+ and photons everywhere | combined |
| `hepem_wdt` | `hepem` with Woodcock tracking of photons in the two ECal regions | combined |
| `hepem_nomsteps`, `hepem_nomsteps_wdt` | the same with G4HepEm's combined MSC and transportation step off | combined |
| `hepem_e`, `hepem_g`, `hepem_g_wdt` | G4HepEm for e-/e+ only, or for photons only (with or without Woodcock) | combined |
| `hepem_calo`, `hepem_calo_wdt`, `hepem_calo_e`, `hepem_calo_g_wdt` | meant: G4HepEm inside the four calorimeter regions only. What ran: only particles born inside them (see below) | combined |
| `pgo-<name>` | that configuration on the profile-guided build of [WP2](build_level.md) | profile-guided |

The configurations are in `bench/jobs/calo_configs.sh`. G4HepEm is the tag `20261120` (commit `9127109`), built
with `-DG4HepEm_EARLY_TRACKING_EXIT=ON` by `bench/hepem/build.sh`. No G4HepEm source is kept in this repository.

### How G4HepEm is attached

`bench/hepem` builds `libGeant5HepEm.so`, a DDG4 physics constructor that gives e-, e+ and photons a
`G4HepEmTrackingManager` per thread, and a stepping action. Three things had to be handled for DD4hep and ODD:

1. DD4hep registers every slice and layer of a calorimeter as a root volume of its region (435 root volumes for
   the two ECal regions). G4HepEm's Woodcock tracking works inside one root volume at a time, so with these roots
   it was a no-op. The plugin keeps only the outermost root volume of each region.
2. For the configurations with regions (`hepem_calo*`), a subclass of the tracking manager was meant to hand a
   track either to G4HepEm or to the stock Geant4 tracking, by region. It did not do so for tracks that enter a region
   (see the diagnosis grid). Geant4 does not build process tables for a particle that has
   a tracking manager, so the subclass builds them itself.
3. G4HepEm calls the user's pre-tracking action only at step 0, so the subclass calls it when a track resumes.

## Speed

The long runs follow the ledger convention (16 processes x 8 threads x 1,024 events, seed 3001). Each
configuration had one node of job 62917968.

| Configuration | Events per node-hour | Node-ms per event | Peak RSS, sum over workers |
|---|---|---|---|
| `stock` | 14,055 | 256.1 | 91.7 GB |
| `combined` | 14,973 | 240.4 | 101.5 GB |
| `hepem` | 18,446 | 195.2 | 88.2 GB |
| `hepem_wdt` | 19,912 | 180.8 | 89.3 GB |

These two G4HepEm rows fail the gate below, so they are not ledger figures.

The screens put three pools side by side on interleaved cores, each 32 one-thread processes x 8 golden events,
and pair the CPU time of the event loop by worker (`bench/paired_timing.py`). The log ratio is candidate over
reference, with its standard error; negative is faster.

| Candidate | Reference | Ratio | Log ratio (s.e.) | Job |
|---|---|---|---|---|
| `combined` | `stock` | 0.937 | -0.065 (0.005) | 62917968 |
| `hepem_wdt` | `stock` | 0.719 | -0.329 (0.004) | 62917968 |
| `gg` | `combined` | 1.002 | +0.001 (0.001) | 62917968 |
| `twm` | `combined` | 1.047 | +0.046 (0.004) | 62917968 |
| `hepem` | `combined` | 0.832 | -0.184 (0.005) | 62917968 |
| `hepem_wdt` | `combined` | 0.770 | -0.262 (0.004) | 62917968 |
| `hepem_nomsteps` | `combined` | 0.868 | -0.143 (0.004) | 62924954 |
| `hepem_nomsteps_wdt` | `combined` | 0.809 | -0.212 (0.005) | 62924954 |
| `hepem_g` | `combined` | 0.961 | -0.039 (0.004) | 62924954 |
| `hepem_g_wdt` | `combined` | 0.897 | -0.109 (0.004) | 62924954 |
| `hepem_calo_wdt` | `combined` | 0.828 | -0.189 (0.005) | 62924954 |
| `hepem_calo_g_wdt` | `combined` | 0.939 | -0.063 (0.005) | 62924954 |

On top of the profile-guided build (job 62926964). G4HepEm and the two plugins are built there with the image's
flags, since the WP2 profile holds no counts for them.

| Candidate | Reference | Ratio | Log ratio (s.e.) |
|---|---|---|---|
| `pgo-combined` | `combined` | 0.854 | -0.158 (0.002) |
| `pgo-hepem_nomsteps_wdt` | `pgo-combined` | 0.838 | -0.176 (0.005) |
| `pgo-hepem_g_wdt` | `pgo-combined` | 0.912 | -0.093 (0.004) |
| `pgo-hepem_nomsteps_wdt` | `combined` | 0.719 | -0.330 (0.005) |
| `hepem_nomsteps_wdt` | `combined` | 0.811 | -0.210 (0.005) |

The two gains only partly add. If they were independent, the log ratio of `pgo-hepem_nomsteps_wdt` to `combined`
would be the sum of the two separate gains:

| | Log ratio to `combined` |
|---|---|
| `pgo-combined` | -0.158 |
| `hepem_nomsteps_wdt` | -0.210 |
| sum of the two | -0.368 |
| measured together | -0.330 |

The photon gain is also smaller on the profile-guided build (-0.093 against -0.109, from different jobs).

## Where the time goes

From the step profile of 256 golden events (job 62917968). The profiler is attached, so the absolute times are
inflated.

| Per event | `combined` | `hepem_wdt` |
|---|---|---|
| stepping time | 26.51 s | 20.34 s |
| steps | 15.32 million | 8.58 million |
| photon transport steps in the ECal | 5.30 million (3.99 s) | 0.16 million (0.15 s) |
| e- stepping time | 9.20 s | 6.96 s |
| photon stepping time | 6.83 s | 3.18 s |
| neutron stepping time | 6.59 s | 6.75 s |
| e+ stepping time | 1.96 s | 1.45 s |

G4HepEm does not track neutrons. They come close to the largest share of what is left, just behind e-.

Neutrons by global time, for issue 19 (`--profile-time`, `bench/telemetry/time_table.py`, `combined`). Neutrons
take 24.9% of the stepping time. FTFP_BERT already stops them at 10 us. No neutron cut was tested here;
decision 0010 has since set a 25 ns limit, in retarded time, while this table is in global time.

| Global time | Share of stepping time, neutrons | Share of all energy deposits |
|---|---|---|
| 1 to 10 ns | 1.4% | 29.2% |
| 10 to 100 ns | 13.5% | 66.1% |
| 0.1 to 1 us | 7.4% | 2.6% |
| 1 to 10 us | 2.5% | 2.0% |
| after 10 us | 0.01% | 0.1% |

## Physics gate

These gates were run before [decision 0010](../decisions/0010-readout-window.md), which removes hits and particles
past 25 ns from both samples. No variant was gated again with that window, and the verdicts below are for all hits.

The gate is `bench/gate/physics_gate.py` against the 102,400-event reference ([page](physics_gate.md)). A test
uses the same generator events and seeds as the reference, and every quantity must lie within 0.1% at two standard
errors. Gates are staged: 8 reference runs first, then 24, and all 80 only if nothing failed. A reference run has
1,280 events.

### `hepem_wdt` at 80 runs

The first gate ran directly at 80 runs (jobs 62918934 and 62920975) and failed. Of 66 quantities, 25 fail and 9
pass. Of the failures, 20 hold at a family-wise 0.05.

| Quantity | Shift % (s.e.) |
|---|---|
| tracker_hit_channels | +2.53 (0.05) |
| calo_cells | -1.95 (0.02) |
| tracker_simhits | +0.96 (0.04) |
| tracker_hits | +0.42 (0.04) |
| pfos_neutral_hadron | -0.47 (0.06) |
| pfo_energy_photon | +0.35 (0.07) |
| calo_energy | +0.14 (0.02) |

### Diagnosis grid at 8 runs

To find which G4HepEm setting moves these, each variant changes one thing toward stock (jobs 62921743 and
62924976). The settings compared, from the run logs:

| Setting | FTFP_BERT (EM option 0) | G4HepEm |
|---|---|---|
| Urban MSC, range factor 0.04, safety factor 0.6, step function (0.2, 1 mm) | same | same |
| MSC above 100 MeV | WentzelVI with single Coulomb scattering | Urban at all energies |
| Rayleigh scattering | on | none |
| Photoelectric model | Livermore | G4HepEm's own |
| Combined MSC and transportation step for e-/e+ | off (`transportationWithMsc Disabled`) | on |
| Electron tracking cut, loss-table bins, fluctuations | 1 keV, 84, on | same |
| G4UserLimits | honoured | ignored |

| Quantity, shift % (s.e.) | `hepem` | `hepem_e` | `hepem_calo` | `hepem_nomsteps` | `hepem_g` | `hepem_g_wdt` | `hepem_calo_g_wdt` |
|---|---|---|---|---|---|---|---|
| tracker_simhits | +0.92 (0.12) | +0.65 (0.12) | -0.14 (0.11) | +0.11 (0.12) | +0.00 (0.12) | -0.08 (0.12) | -0.07 (0.12) |
| tracker_hit_channels | +2.46 (0.16) | +2.34 (0.16) | -0.14 (0.15) | +0.16 (0.15) | +0.06 (0.16) | +0.11 (0.15) | +0.01 (0.16) |
| particles | +0.11 (0.14) | -0.10 (0.14) | -0.88 (0.15) | +0.04 (0.14) | -0.09 (0.15) | -0.03 (0.15) | -0.12 (0.14) |
| calo_cells | -2.08 (0.07) | -2.01 (0.07) | -2.07 (0.07) | -0.23 (0.07) | -0.11 (0.07) | -0.17 (0.07) | -0.00 (0.07) |
| calo_energy | +0.09 (0.06) | +0.10 (0.06) | +0.04 (0.06) | +0.16 (0.06) | -0.11 (0.06) | -0.12 (0.06) | -0.02 (0.06) |
| failing quantities | 16 | 12 | 7 | 0 | 0 | 0 | 0 |

The `combined` control on the same 8 runs has no failure (54 of 66 pass). Its Geant4-level quantities are
identical; only reconstruction quantities that depend on event order differ.

What the grid shows:

1. The large shifts follow the electrons. G4HepEm for e-/e+ only (`hepem_e`) has them. G4HepEm for photons only
   (`hepem_g`) does not.
2. Inside the electrons, they follow G4HepEm's combined MSC and transportation step. With it off
   (`hepem_nomsteps`), tracker_hit_channels goes from +2.46% to +0.16%. calo_cells goes from -2.08% to -0.23%.
3. The calorimeter-only variants (`hepem_calo*`) show no tracker shifts. With electrons in G4HepEm they keep the calo_cells
   shift and add a particles shift of about -0.9%. These four variants did not run as meant, so no conclusion is drawn
   from them or from their timings. A test with a 10 GeV gun after the fact showed why: none of the 1,926 tracks that
   entered a region in the photon run was handed to G4HepEm, nor any of the 1,267 in the electron run. They stayed with
   stock Geant4, and only particles born inside the regions used G4HepEm. With the hand-over corrected, G4HepEm
   crashes on a track that resumes, so the option is now refused.

The settings that differ in models (MSC above 100 MeV, Rayleigh, photoelectric) are not separable in this grid.
A variant without Rayleigh in the stock physics could not be built under DD4hep (the UI command fails at that
stage, and a physics constructor ran before the process existed), so it was dropped.

### 24 runs

The first 24 reference runs (30,720 paired events), from jobs 62921743, 62924976 and 62926880.

| Quantity, shift % (s.e.) | `hepem_nomsteps_wdt` | `hepem_g_wdt` |
|---|---|---|
| tracker_hit_channels | +0.19 (0.09) | +0.07 (0.09) |
| calo_cells | -0.13 (0.04) | -0.03 (0.04) |
| calo_energy | +0.22 (0.03) fail | -0.01 (0.03) pass |
| calo_energy_det10 | +0.32 (0.06) fail | +0.07 (0.06) |
| pfo_energy_photon | +0.42 (0.12) fail | +0.03 (0.12) |
| all 66 | 5 pass, 3 fail, 58 unresolved | 9 pass, 0 fail, 57 unresolved |

`hepem_nomsteps_wdt` fails on calorimeter energy. With the combined step off, e-/e+ still differ from stock in
the MSC model above 100 MeV; we posit that this moves the energy scale, but no variant isolates it.

### `hepem_g_wdt` at 80 runs

All 80 reference runs, 102,400 paired events (jobs 62921743, 62926880 and 62931561). The result is **not a pass**:
19 quantities pass, 45 are unresolved and 2 fail. The tool ends with code 4, "fails, none of which stands at the
family-wise level".

| Quantity | Shift % (s.e.), 80 runs | Verdict |
|---|---|---|
| tracker_simhits_det6 (long-strip endcap, negative z) | +0.267 (0.078) | fail |
| tracker_simhits_det7 (long-strip barrel) | +0.246 (0.070) | fail |
| tracker_simhits_det8 (long-strip endcap, positive z) | +0.112 (0.078) | unresolved |
| tracker_simhits | +0.075 (0.037) | unresolved |
| tracker_hit_channels | +0.082 (0.049) | unresolved |
| particles | +0.045 (0.044) | unresolved |
| calo_cells | -0.002 (0.023) | pass |
| calo_energy | -0.004 (0.018) | pass |
| calo_clusters | -0.018 (0.029) | pass |
| pfos | -0.021 (0.029) | pass |
| tracks | -0.008 (0.018) | pass |

The two failures do not stand as shifts beyond 0.1% once the 66 quantities are allowed for. But each is about 3.5
standard errors from zero, which is unlikely by chance even among 66 quantities. The 56 runs that were not part of
the earlier stages show both again (`gate56_hepem_g_wdt`): +0.40% (0.09) and +0.27% (0.08). We posit that the shift
is real. This variant also hands the photons in the tracker to G4HepEm, which has no Rayleigh scattering and its own
photoelectric model; no run isolates either. The digitised hits of the same detectors are unresolved at +0.10%
(0.08) and -0.01% (0.07).

A full pass was out of reach for this variant at this size. With no true shift, only 12 of the 66 quantities would pass
with a probability of 0.9. A variant that keeps more of the reference's random numbers has smaller errors.

The first 8 and 24 runs are part of the 80, so the three stages are not independent tests. The job is marked FAILED
in Slurm because each node compared its own 14 runs with the number of summaries in a folder shared by four nodes.
All 56 summaries are complete, with 1,280 events each, and the check is fixed in `calo_grid_node.sh`.

## Not accepted

| Candidate | What was measured | Why it is out |
|---|---|---|
| Gamma general process (`gg`) | +0.001 (0.001) | no speed change |
| Transportation with MSC (`twm`) | +0.046 (0.004) | slower |
| Neutron general process | no switch in FTFP_BERT of 11.3.2 | cannot be enabled |
| G4HepEm for e-/e+ with its combined step (`hepem`, `hepem_wdt`, `hepem_e`) | gate at 8 and 80 runs | tracker and calo_cells shifts of 1 to 2.5% |
| G4HepEm in the calorimeters only (`hepem_calo*`) | not measured: the hand-over did not work | no conclusion |
| G4HepEm for e-/e+ without the combined step (`hepem_nomsteps_wdt`) | gate at 24 runs | calo_energy +0.22% |
| G4HepEm for photons only with Woodcock tracking (`hepem_g_wdt`) | gate at 80 runs | long-strip simulated hits about +0.25% |
| Native Geant4 photon Woodcock tracking | not in Geant4 11.3.2 (no such code or command) | exists in the ATLAS fork only; superseded by the analytic free flight of WP10 |

## Slab navigator estimate

Before any navigator is written, a 64-event shadow trace of the ECal steps estimates what a navigator that knows the
ECal is a stack of parallel planes could save (job 62932022, image build, 64 threads). The stepping action
`G5SlabTraceAction` (`bench/plugin/src/Geant5SlabTrace.cpp`, `--slab-trace` of `stack/ddsim_golden.py`) counts every
ECal step and records every step of one track in 32. `bench/telemetry/slab_bound.py` reads the trace. The container
of a step is the volume below the ECal envelope, a stave.

| Question | Answer |
|---|---|
| Are the staves lateral stacks of uniform layers? | yes: all 32 have 383 inner planes (48 layers of 8 slices); 99.4% to 99.8% of the boundary points inside a stave are on them |
| Photon steps whose length the planes predict | 99.48% |
| Neutron steps whose length the planes predict | 99.31% |
| Steps that leave their stave (all particles) | 0.25% of 775 million ECal steps |
| Share of steps that end on a boundary | photons 90%, neutrons 94% |
| Boundaries per neutral flight between interactions, median | photons 3 (43% of flights cross none), neutrons 8 |
| Same, 90th percentile | photons 24, neutrons 37 |

A step counts as predicted if it ends on the next plane along its direction, or ends by physics before that plane.
The slice and material it ends in were not checked. The planes were taken from the 32 events with an even number, and
the prediction scored on the other 32.
The planes are read from the boundary points of the same trace. They were not compared with the geometry description. Electron steps are
predicted less often (94% of e-); field and multiple scattering both bend them, and the trace does not separate the two.

The estimate uses the `combined` step profile and the call-graph shares of the [telemetry page](telemetry.md). The
navigation shares are whole-detector figures; shares for the ECal alone were not measured.

| | Photons | Neutrons |
|---|---|---|
| ECal share of stepping time | 18.0% | 15.9% |
| navigation share of the particle's time | 43% | 23% |
| navigation in the ECal, of the stepping time | 7.7% | 3.7% |

Together that is about 11% of the stepping time, if slab navigation cost nothing. This is an estimate and not an upper
bound: the navigation share in the ECal may be higher than in the whole detector. With photon Woodcock tracking in
place the photon part is mostly gone.

## Tools added

- `bench/hepem`: the G4HepEm plugin and its build; options `--hepem`, `--woodcock`, `--hepem-region` (refused),
  `--hepem-particles`, `--hepem-no-multiple-steps` of `stack/ddsim_golden.py`.
- `bench/jobs/calo_*.sh`: stack build, roles (long run, screens, profile) and the staged gate grid, with per-node run
  lists for a full-size confirmation; `G5_CALO_PGO_TARS` runs configurations on the profile-guided build.
- `bench/gate/reference_g4.sh`: `G5_STEERING_ARGS`, part of the configuration hash.
- `bench/plugin`: the time table (`--profile-time`) and the slab trace; `bench/telemetry/time_table.py` and
  `slab_bound.py`.

## Cost

| Job | What | Node-hours |
|---|---|---|
| 62917968 | long runs, screens, profile | 5.4 |
| 62918934, 62920394, 62920975 | `hepem_wdt` gate at 80 runs, with chain reruns | 7.2 |
| 62920399 | `hepem` Geant4 stage at 80 runs, cancelled before the gate | 5.7 |
| 62921743, 62924976 | diagnosis grid at 8 runs | 10.3 |
| 62924954, 62926964 | timing screens | 0.7 |
| 62926880 | 24-run stage | 2.75 |
| 62932022 | slab trace | 0.05 |
| 62931561 | `hepem_g_wdt` 80-run confirmation | 5.96 |

In total 38.1 of the 60 node-hours of the WP4 budget.
