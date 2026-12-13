# ODD shower experiment

Read the [decision and cost table](../../../docs/benchmarks/gpu_native.md)
and [experiment log](../../../docs/benchmarks/gpu_native_experiments.md)
before using a number from this directory. These programs are research
drivers. They do not enable a production configuration.

## Source map

| File | Responsibility |
| :--- | :--- |
| `restore.cpp`, `depth.cpp` | Join Geant4 flight starts to preceding walks and check integrated interaction depth |
| `prepare_charge.cpp`, `history.hh` | Reconstruct a replay state or read the live Geant4 history on entry |
| `adjacent.hh`, `edge.cuh` | Verify shared faces, restrict layer searches, evaluate directional containment |
| `flight.cuh`, `reuse.cuh` | Integrate optical depth to collision or exit and select a final state |
| `lepton.cuh`, `../shower/charged.cuh` | Evaluate charged steps with scattering history and cached rate bounds |
| `engine.cuh` | Run the conditional CUDA graph, queue daughters, account for energy and classify returns |
| `output.cuh`, `equivalent.cuh` | Sort contributions, sum cells and compare all track endings and returns by identity |
| `scale.cu`, `pipeline.cu` | Time multiple devices from a common clock through delivery to host memory |
| `graph_service.cu`, `capture.inc`, `compact.cuh` | Export completed histories and index their packets for the host |
| `receive.inc`, `../shower/bridge.cpp` | Play back the histories through Geant4 callbacks and handle continuation |
| `gate.sh`, `prepare_gate.py` | Check event identity, read back real output, run reconstruction and evaluate the paired gate |

A track has a counter-based random stream. Within one input batch,
the stream depends on the event, the ancestry key and the step. A
charge can take more than one consecutive step in a thread. At a
material change its cached bounds must be evaluated again. The
particle carries dimensionless residual optical depths, already
debited for the preceding step.

A wave can leave the photon bank unread while charged tracks make
progress. In this case new photons append to the unread bank. When
the graph reads the bank, it moves the write pointer to the other
bank. Rays that need general navigation have a separate pending
queue. Both the active and pending populations participate in the
termination test. Exceeding a storage bound invalidates the run.

## Replaying a result

The scripts are site-specific to the Perlmutter worktree in
`Geant5_work/gpu/astra/native`. The parent directory holds the large
inputs, build products, Slurm logs and raw outputs. The
[records directory](../../../results/gpu-native-2026-12-13)
holds small results. Use the prediction revision and build revision
recorded for a run. In particular, compiling two revisions can
change floating point contraction. The device comparisons use
a control in the same binary.

Run builds and measurements on compute nodes. For this allocation
commit the prediction first and append the script, resources, limit
and expected charge to the project ledger before each submission.
Use CPU regular for preprocessing, builds and analysis. The GPU
scripts request four A100s. The job arguments below identify the
data flow in this campaign. They are not a submission script.

| Driver or job argument | Input and output |
| :--- | :--- |
| `input.sbatch`, then `restore.sbatch` | Recorded Geant4 job 63085096 and geometry 63090933 to the corrected bank in `p3-input-63103922` |
| `charge_data.sbatch` | Same charged records to `p3-charge-63102215` |
| `atomic.sbatch` | Live material switches in `geo-63102599/geometry.bin.active` |
| `build.sbatch append` | Compiles the standalone persistent photon queue sweep with G4HepEm |
| `loop.sbatch BUILD 63103922 63102599` | Uses `build-BUILD/replay` and writes rank clocks to `p3-loop-JOB` |
| `golden.sbatch` | Rebuild the original subset byte for byte, then add the remaining 112 events. Job 63107126 wrote the 128-event bank. |
| `angles.sbatch` | Couple the corrected angular distribution to the installed Geant4 implementation. Job 63107284 supplies the release check. |
| `refresh.sbatch readout parallel leased` | Compile the verified GPU sampler into the direct readback, multithreaded and pooled live services. Job 63107208. |
| `offset.sbatch 63107212-offset 63103922 63102599 63107284` | Two corrected common clocks for different photon batch sizes. |
| `corrected.sbatch 63107208 63107284`, `check_corrected.sbatch JOB` | Matched Celeritas and native loops, then all native particle, link, hit and contribution checks. |
| `readout_test.sbatch 63107208-readout 63107284`, `workload.sbatch JOB` | Development workload with all callbacks and direct device hit checks against the CPU profile from job 63091925. |
| `phased.sbatch 63107918 63103922 63102599 63107284` | Submit the next graph before starting the prior download. The third configuration uses the 128-event bank. |
| `grouped.sbatch 63108086 63107126 63102599 63107284` | Measure two event orderings and compare all sorted contributions across partitions. |
| `golden_pair.sbatch 63107964-bank` | Compare native and Celeritas event loops on the 128 distinct events in one allocation. |
| `team_run.sbatch screen 63107964-team`, `team_compare.sbatch JOB` | Final development identity screen with the checked outward photon hand-back. |
| `team_run.sbatch production 63107964-team` | Reserved generator events for the independent production test. |
| `gate.sbatch JOB 1016 256 team` | Order the multithreaded output, check every collection, reconstruct, compare with the approved-drop CPU reference and verify every uncertainty. |

`BUILD` denotes the corresponding build job and `JOB` the producing run.
The numeric build IDs above select artifacts in the original campaign.
Job arguments must point at the actual rebuilt artifacts in a repetition.
The comparison tests in the earlier history used a faulty angular law.
Use the corrected service and the production seeding patch for new work.

The integration builds use a private archive of the Geant5 plugin at
`0386e724d918bc1d826ca4a6bd7339aef66ec5f1`. The library dependencies
remain outside Git. The standalone build log records the G4HepEm
revision. The live loader checks the placement transforms, materials,
readouts and geometry faces against the export before accepting tracks.

### Interpreting output formats

The compact live service omits empty histories only after full transport.
`G5_READBACK` links every device contribution to the host action for
that step. `G5_AUDIT` records the live queue population, energy ledger
and interrupted-flight count. The team configuration holds a single
GPU workspace but private hit, history and queue arrays for each caller.
The source and receiving plugin must use compatible packet layouts.

The standalone pipeline can also return all initial and final
kinematics. The grouped variant sorts only by the sum of initial
particle energies. The continuous driver waits for the return copy
and validates cell sums before reusing a slot. Neither replaces the
DD4hep particle handler or resolves a nuclear process.

## Interpreting checks

* `loop_summary.py` expects the run directory, a destination directory
  and a numeric schedule. With replicated banks, it counts a single
  copy of the work and divides the clocks by all processed events.
  A replica is not an independent generator event.
* `scale_summary.py` expects a directory with `clock.csv` and
  `partitions.csv`, followed by a destination. It checks that the
  one-card and four-card runs covered the same partitions.
* `archive.py` takes the Astra root, the records directory and a
  destination. It cross-checks the warm-up and final identity logs
  before recording the measured schedule costs.
* `chronology.py` regenerates a CSV from the reachable Git history
  and UTC Slurm accounting. Pending jobs have no start time.
* `power.py` accepts a gate JSON and an output CSV. Its projection
  assumes fixed per-pair variance. It cannot confer acceptance.

The standalone clock includes recording the state of particles
leaving the graph. Geant4 resolves the requests in the live path.
Neither byte equality between schedules nor successful job exit
establishes physics equality. Inspect `gate.json`, `verdict` and
`verdicts.csv`. The batch wrapper returns success for a completed
analysis even when the gate rejects the candidate.

## Reproducing the range correction

Use `range.sbatch` to export the small additional range file. The
device loader in `stack_range.cuh` uses the copy from job 63109035.
The comparison with the official stack is in `../shower/export_range.inc`.
The replay of the rejected sample is intentionally separate from
the production release.

| Driver and arguments | Purpose |
| :--- | :--- |
| `plate.sbatch` | Build an instrumented shared workspace with authoritative range curves |
| `prefix.sbatch production BUILD` | Repeat the regression prefixes of job 63108307 |
| `fresh.sbatch PREFIX BUILD` | Verify regression closure and unchanged binaries before using the independent production files |
| `gate.sbatch JOB 1024 256 team` | Verify all saved events, reconstruct and compare against CPU Geant4 |
| `refresh.sbatch range_wide_service range_wire range_raw range_resident` | Compile the comparison and standalone delivery binaries |
| `range_pair.sbatch BUILD-range_wide_service` | Measure native and Celeritas on the same node with the same inputs |
