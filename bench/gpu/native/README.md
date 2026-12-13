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
| `build.sbatch offset`, `offset.sbatch BUILD 63103922 63102599` | Two corrected common clocks for different photon batch sizes |
| `build.sbatch pipeline`, `scale.sbatch BUILD 63103922 63102599` | Measures host delivery while the next bank runs |
| `parallel.sbatch`, `host.sbatch` | Build the worker service and a host-only change using the same device library |
| `matched.sbatch`, `check_match.sbatch JOB` | Use the pinned builds of the worker service and Celeritas, then check event collections and step files |
| `audit.sbatch` | Build the instrumented GPU service and the private DD4hep plugin with enlarged buffers |
| `live.sbatch screen BUILD`, `workload.sbatch JOB` | Development workload with all callbacks, using the existing CPU profile from job 63091925 |
| `production.sbatch production BUILD` | New generator events for the independent comparison |
| `gate.sbatch JOB 1016 256` | Verify the production sample against the recorded CPU reference with the approved electron drop |

`BUILD` denotes the corresponding build job and `JOB` the producing run.
The integration builds use a private archive of the Geant5 plugin at
`0386e724d918bc1d826ca4a6bd7339aef66ec5f1`. The library dependencies
remain outside Git. The standalone build log records the G4HepEm
revision. The live loader checks the placement transforms, materials,
readouts and geometry faces against the export before accepting tracks.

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
