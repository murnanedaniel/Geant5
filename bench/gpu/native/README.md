# ODD shower experiment

Read the [decision and cost table](../../../docs/benchmarks/gpu_native.md)
and [experiment log](../../../docs/benchmarks/gpu_native_experiments.md)
before using a number from this directory. These programs are research
drivers. They do not enable a production configuration.

## Current delivery and live measurements

The results directory contains a [job index](../../../results/gpu-native-2026-12-13/README.md).
Driver arguments below describe historical measurements. Some
jobs used earlier revisions. For a repeat, locate the predicted
revision and the exact submission in the external ledger.

For the current allocation, prepare submissions with `freeze.py`
from a committed revision. The tool accepts reviewed drivers only.
It assembles the source and scripts in a private archive, records
the hashes and returns a read-only, hash-named submission file.
Each job unpacks its own snapshot and verifies every script before
use. Record a plan and the frozen filename before submitting. A
driver that is missing from the reviewed set needs a dependency
review before use.

| Clock or check | Entry point | Evidence |
| :--- | :--- | :--- |
| Fresh delivery | `extended.sbatch 63120345 63119700 refill` | Job 63120471. Raw records through host receipt, including preparation on every pass |
| Matched flight variants | `hardware_series.sbatch` | Job 63119937. Check individual arm status before reading any timing |
| Full event | `whole_gpu.sbatch first 32 128 63113742-pathasync normal shared early` | Job 63120763. Start from HepMC and include saved DD4hep output |
| Full output check | `whole_audit.sbatch 63120763 63117650 63117887` | Job 63120767. Native event fingerprints, raw bytes and readout on both sides |
| Host feedback | `feedback.sbatch` | Job 63121722. Release, trained and early service arms |
| Coupling diagnostic | `precision_chain.sbatch` | Job 63123015. Digitize and reconstruct the development pilot in generator order |

The fresh implementation in `refill.cu` combines compact photon
navigation, counter-based streams, the evolved collision grid,
columnar scoring and overlapped downloads. Each input group has
an untiled reference. `fresh_report.py` verifies the denominator
and receipt counts independently of the timing program.
`series_report.py` also checks each score against its manifest
and records failed arms.

For comparisons across executables, use
`compare_delivery.py ASTRA REFERENCE TRIAL DEST`. Examine
`same_receipts` as well as `same_binary`. A same-binary
preflight alone can miss changes shared by the control
and the candidate. Keep mismatches in the archive and out
of the speed ranking. The timed hit digest covers cell ID,
track, step and energy. The full preflight separately checks
the unpacked fields.

The larger `file_stream.cu` configuration groups five sections
of the input independently and reserves less work for the last
four groups of the final section. Use `file_receipts.py` to
verify individual inputs and the aggregate counts in the
common prefix. Only groups with the same members in the same
order can share an order-dependent digest. The fixed-work
scaling driver `refill_scale.sbatch` instead keeps the same
groups at each hardware width.

The live implementation uses `async.inc` to give each worker
exclusive ownership of a reply while another graph can run.
`closed.inc` and `mark_branches.cuh` are experimental controls
for completed histories. They retain the original stack actions.
The ordinary live result is connected to the independent decision
through file comparisons. A passing queue comparison alone
cannot establish statistical equality.

## Reading the full-event comparisons

In `whole.csv`, the job field can contain an arm suffix.
The corresponding job directory contains the two process
clocks. The audit directory holds per-rank file checks and
a SHA256 manifest for the larger files. For a time in the
loop, take the interval from the earliest event start to
the last event end across all processes. Through exit,
use the interval from the launch of that engine through
the last worker exit. Divide either interval by the event
count once for the node. Worker exchange and playback
intervals overlap across events.

Keep both engines on the same generator input. In regional
mode Celeritas must find all six regions, including both
absorbers. The frozen steering must register those plates
before Celeritas initializes. Job 63124673 failed that check.
The production reader and its Celeritas comparator write
the original EDM4hep records. The optional auxiliary receipt
reader also computes SHA256 on the complete sorted raw
stream, before the buffer can be reused. `receipt_check.py`
compares each event to the corresponding file from job
63119977. The independent readback then uses those bytes to
verify the saved DD4hep output.

The live graph pool study retains the two original queues
as its control. `graph_widths.py` checks the actual execution
lane count, memory and request totals. `handler_clocks.py`
instead checks the effect of using persistent threads to
submit GPU work and deliver the response. The latter runs
on the calorimeter bank. It cannot replace the full-event
comparison.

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

## Reproducing the at-rest test

The range-only build exposed a separate lost rest mass. Use the
revision carrying the at-rest correction for the subsequent jobs.
The audit reader observes the Geant4 track status on both steps
and the official disposition of both late photons. An incomplete
annihilation is fatal. The production release verifies the original
incident energy loss, step, event, photon pair and the library hashes.

| Driver | Inputs and checks |
| :--- | :--- |
| `plate.sbatch` | Build the audited transport and the window observer together |
| `rest_prefix.sbatch production BUILD` | Run the four prefixes including event 165 in file 1030 |
| `readout_test.sbatch BUILD 63107284` | Observe all callbacks, keeping the production processor and direct hit comparisons |
| `workload.sbatch PROFILE` | Reconcile saved hits and profile quantities against the original host sample |
| `rest_release.sbatch PREFIX BUILD` | Start separate production files after the regression and development readback |
| `gate.sbatch PRODUCTION 1032 256 team` | Match HepMC headers, verify saved events, reconstruct and check the decision |
| `decision.py ASTRA PRODUCTION GATE 1032 256` | Require completeness of manifests, readback, decision and independent errors |
| `range_pair.sbatch BUILD-range_wide_service` | Compare against Celeritas with the same host and input configuration |
| `range_files.sbatch PAIR rest` | Check both stored outputs and hash the event files for the original campaign |

The manifest job names the original artifact directories under
the experiment root. A repeat needs the corresponding local job
numbers. The unchanged Geant4 reference is checked by SHA256.

### Throughput trials

The parameter to `refresh.sbatch` selects a translation unit.
The resulting standalone executable is in `build-JOB-NAME`.
For the linked service it is in `link-JOB-NAME/lib`. Standalone
tests take a build label, the bank job, the activation job and
the photon check job in that order. The latter three are
`63107126 63102599 63107284` in this campaign.

* `consumer` compares the time of CPU verification and two joins
  in the conditional graph. The checks precede every buffer reuse.
* `strong` compares one and four cards on the same groups. The
  single card has all eight groups staged in advance. Use
  `strong_summary.py` with the run, build and destination directories.
* `bundle` combines larger groups with lossless transfer. The
  complete control arrays are held on the device for round trips.
* `dual` combines independent Geant4 requests already waiting for
  a GPU workspace. The readers share immutable packet storage
  until the last reader returns. The control disables pairing
  within the same binary. Use `dual_check.sbatch` for the event
  counts, ownership and EDM4hep comparison.

Once the gate and independent derivative checks have finished,
`harvest.py ASTRA PRODUCTION GATE FIRST_RUN DEST` assembles the
small record of the four 256-event files. Give it the Astra
directory, simulation and gate job numbers, the first file
number and the destination results directory. It creates a new
subdirectory and refuses to overwrite an existing decision.
It verifies the sample, every live event key, direct contribution
counts, manifests and independent errors before drawing the
intervals and recording the power projection. The physics verdict
is recorded even if the independent comparison is a failure.

## Diagnosing suspended tracks

Use `influence.sbatch` only after the independent decision is
recorded. Its selected rows are exploratory. `truth.sbatch` and
`birth_links.sbatch` then read separate, already used development
files to locate shifts in stored particle counts. A calorimeter
contribution can reference a recorded ancestor. Its own particle
code and that ancestor's code need not agree.

The optional `reason.sbatch` build links the transport binary
from job 63109475. It uses the full selection of the existing
Geant5 truth control. The change is confined to a private build
of the plugin. At suspension it saves the reasons to retain a
particle. The final decision sees those reasons and the later hits.
It refuses to run in either shortened truth mode.

| Driver | What it verifies |
| :--- | :--- |
| `reason_run.sbatch BUILD` | Repeat the original profile with all callbacks and the same device binary |
| `reason_check.sbatch PROFILE` | Compare contributions with job 63109488, check per-event counters, truth, hit window and changes to stored particles |
| `final_truth.sbatch CHECK BUILD PROFILE` | Verify the development result and unchanged binaries, then process four new event files |
| `gate.sbatch JOB 1040 128 team` | Evaluate the same statistical gate independently of the previous files |

The harvest tool recognizes first run 1040 as a 128-event prefix
per file. Pass that number as the first run and keep its result
directory separate. The 512 pairs cannot be pooled with a different
host implementation.
