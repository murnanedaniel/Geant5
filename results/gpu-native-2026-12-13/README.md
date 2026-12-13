# Evidence for GPU-native ODD showers

Start with the [decision page](../../docs/benchmarks/gpu_native.md).
The [experiment log](../../docs/benchmarks/gpu_native_experiments.md)
keeps the predictions, revisions to the design, failures and controls.
Directory names are Slurm job IDs, sometimes with an arm name. Use the links below to review
the latest candidate without treating earlier clocks as measurements
of the corrected physics.

## Current measurements

- [Complete golden events from HepMC](whole.csv) include startup
  and event processing on CPU and GPU nodes in separate columns.
  The [regional process intervals](regional-spans.csv) show start
  and finish spreads for each checked pair. [Audit 63123876](63123876/)
  covers both engines on 5,120 complete golden events.
- [Matched q/p residuals](63125488/decomposition.csv) record the
  variance decomposition for the reconstructed pilot.
- The [photon queue search](lane1.json) records all seven fitness
  values and the proposed next population. The [rejection log](../../docs/benchmarks/gpu_native_choices.md)
  lists the changes that failed correctness or did not improve cost.
- [Calorimeter inputs](long.csv) compare Celeritas and native
  transport on 512 events through DD4hep.
- [All 5,120 distinct events](63124925/common-prefix.json) include
  a cross-check of common input counts. The [timings](63124925/rates.csv)
  are for the full single-pass configuration.
- [Target panel](target-panel.csv) counts distinct allocations
  for the two repeated 1,024-event executables. Job 63121287
  ran both programs on the same node.
- [Active card scaling](63124219/verified.json) compares one,
  two and four cards and [peak memory](63124219/resources.json).
- [The first fresh clock below target](63122107-base/rates.csv)
  and its [binary and output comparison](63122107-base/against-63120471.json)
  refer only to the control arm. The independent physics gate remains failed.
- [Compact photons](63121287-photonqueue/against-63120471.json)
  matched all group receipts. The [word-pair executable](63121287-words/against-63120471.json)
  changed them. Its clocks are diagnostic only.
- [Branch traversal](63123422-tree/forest.json) and the
  [shadow check](63123422-proof/forest.json) use full HepMC events.
- [First-flight audit](63123693/summary.json) and [reconstructed
  dispersion](63124265/precision.csv) include a matched reservation
  placebo. Both use development events.
- [Fresh delivery](63120471/rates.csv) includes staging and final
  host receipt. The [group receipts](63120471/stream.csv) distinguish
  the individual downloads. Neither clock includes CPU continuation.
- [Matched kernel variants](63119937/series.csv) compare compact
  photon navigation and refill on the same cards. A [second
  series](63119939/series.csv) includes the failed capture and
  digest checks. A failed arm has no score.
- [Host controls](host-controls.csv) and [schedule search](host3.json)
  report the regression tests on the shorter bank.
- [CPU identity](63122001/draws.json), [hybrid host draws](63122092/summary.json)
  and [reconstructed dispersion](63123015/precision.csv) use the same
  development sample. The official decision does not use those draws.
- The [midpoint audit](63122291) checks the complete auxiliary
  files and stored collections on the original decision events.

The [independent decision](63112424/decision.json) is for
the full-truth suspension repair. Its [individual verdicts](63112424/verdicts.csv)
and [error check](63112424/uncertainties.csv) use the same pairs. No fit to those pairs was retested on them. The [development check](63112053/summary.json) reports the
number of retained records before and after the change.
[Job 63111467](63111467/summary.json) and [replication 63112440](63112440/summary.json)
measure the sustained clock through host delivery.


| Question | Primary record | Cross-check |
| :--- | :--- | :--- |
| Did the earlier independent test pass? | [All verdicts, 63109500](63109500/verdicts.csv) | [Independent uncertainty checks](63109500/uncertainties.csv) and [power estimates](63109500/projection.csv) |
| Was the production sample complete? | [Reconstruction stages](63109500/reconstruction.json) | [Per-file coverage](63109500/decision.json) and [production hashes](63109500/production.sha256) |
| Were the recorded inputs identical? | [Bank 63107126](63107126/hashes.sha256) | [Input and library hashes for 63109514](63109514/inputs) |
| How did the live event loop compare with Celeritas? | [Clock and worker assignment, 63109514](63109514/times.json) and [offload warnings](63109514/configuration.json) | [Saved output checks, 63109522](63109522/) |
| Did the original workload test pass? | [All ratios and decisions, 63109490](63109490/workload.csv) | [Paired errors](63109490/errors.csv) and [diagnostics](63109490/workload.json) |
| Do contributions reach the event files? | [Readback totals, 63109490](63109490/direct.json) | [Event results](63109490/direct.csv) and [source file hashes](63109490/large.sha256) |
| What does one GPU cost compared with four? | [Medians and memory, 63109545](63109545/summary.json) | [All trials](63109545/widths.csv), [one card](63109545/stream-1.csv) and [four cards](63109545/stream-4.csv) |
| What if workers share a GPU request? | [Single and joint submissions, 63109734](63109734/combined.json) | [Collection comparisons, 63109754](63109754/) |
| Does the charged queue layout matter? | [Transposed and linear, 63110093](63110093/summary.json) | [Linear intervals](63110093/linear/stream.csv) and [transposed intervals](63110093/tiled/stream.csv) |

The continuous clock stops once the records have arrived and the
checks required at reuse have finished. The live event loop includes
the Geant4 continuation and DD4hep output. Neither clock substitutes
for independent reconstruction against CPU Geant4.

## Follow-up measurements

* [Four nominal failures by file and event influence](63111652/diagnostic.json)
* [Development truth counts by particle and hit links](63111754/summary.csv)
* [Birth position and particle codes of deposits](63111923/summary.csv)
* [Default versus blocking host waits](63110886/) and [output check](63110889/)
* [Delivery over one, five and twenty passes](resident.csv). Run time is through receipt of the records, before decoding or CPU continuation.

## Development history

| Observation | Evidence |
| :--- | :--- |
| Original incomplete physics comparison | [Individual verdicts from 63104136](63104136/verdicts.csv) and [conditional precision estimates](63105524/projection.csv) |
| Bremsstrahlung rate reuse at boundaries | [Recorded step comparison, 63106912](63106912/summary.txt) |
| Photon final states at fixed input | [Photoelectron directions, 63107284](63107284/angle.csv) and [Compton and pair directions, 63108759](63108759/directions.csv) |
| Geant4 rejected an electron the GPU kept | [Diagnostic, 63108925](63108925/witness.txt), [range checks, 63109035](63109035/check.txt) and [regression, 63109079](63109079/regression.txt) |
| A positron reached rest while crossing the late limit | [Energy violation, 63109120](63109120/witness.txt) and [one at-rest step with two stack rejections, 63109476](63109476/regression.txt) |

The two regression samples are excluded from subsequent validation.
The projections assume unchanged paired variance and zero true shift.

## Provenance

[Accounting](accounting.csv) gives the final charge per request.
[Chronology](chronology.csv) links each recorded prediction to its
Git revision and Slurm times in UTC. The [earlier schedules](variants.csv)
and [continuous schedules](continuous.csv) record design lineage.
In the continuous table, original precedes the electron range correction,
range includes that correction and rest also preserves the positron
at-rest step. Preflight tests check implementation consistency.
The physics decision comes only from the full gate.

Large artifacts remain under
`/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/`.
Manifest paths are relative to that directory unless absolute or
marked as local to an input bank. See the [driver guide](../../bench/gpu/native/README.md)
for build labels and invocation order.
