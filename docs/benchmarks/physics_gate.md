# The physics gate: reference sample and test

Decision [0005](../decisions/0005-physics-gate-design.md) and its addendum, and decision
[0007](../decisions/0007-generation-acceptance.md). A change that is not bit-identical is accepted only if the
agreed downstream quantities move by less than 0.1%, on a sample that can resolve 0.1%
([handbook](../lab/handbook.md), "Acceptance"). A generation change has its own rule since decision 0007: no gate
quantity may differ from the reference by more than two standard errors. This page fixes the quantities, describes
the reference sample and the tool, and gives what the sample can resolve.

## Design

1. The quantities are fixed here, before any change is tested against them.
2. The reference is 102,400 golden events, simulated once with stock Geant4 and passed through the chain after
   Geant4. They are the Release 1 generator files left on disk.
3. A test sample is made from the same generator events, so every difference is taken event by event. Most of the
   spread of a ttbar sample comes from the generator event, and it cancels in the difference.
4. The reference runs with the DD4hep seeding patch of [issue 10](reproducibility.md). With it the random numbers
   of an event depend on the run seed and the position of the event in its file only. A test with the same seeds
   then shares its random numbers with the reference until the change first acts.
5. Every result states the difference, its standard error and what the sample resolves. A quantity passes only
   if the whole interval of two standard errors around the difference lies within 0.1%.
6. Only the per-event summaries are stored (addendum to decision 0005). The full Geant4 outputs are not kept: any
   run can be produced again from its generator file and its seed.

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
A residual that is not a finite number stops the summary tool: a missing track parameter is invalid input.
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
| `bench/gate/test_gate.py` | tests of these tools on small made-up samples, run in CI |

Naming an event. The chain numbers events by their position in the simulation output, and with threads that order
changes from run to run. In the 16 golden replicas of [chain.md](chain.md) about half of the events of a run have
another position in the next run. `event_summary.py --hepmc` therefore traces every event to its position in the
generator file, `gen_event`. The particles of the truth record are looked up, by PDG code and momentum, among the
particles of every generator event of the file. One generator event must hold at least three of them and at least
twice as many as any other. No generator event may be used twice, and an event without particles stops the tool.
The summary also carries `gen_file`, the start of the SHA-256 of the generator file. An event is named by (`run`,
`gen_file`, `gen_event`). The run number is given by the caller. `gen_file` ties the position to the file that
was read, so two different files under one run number cannot pair. An event with fewer than three particles
stops the tool. In the 80 reference runs and the 16 replicas every generator event was found exactly once per
run. The winning generator event held at least 41 particles of the truth record, and no other generator event
held any.

Coverage. A paired test declares its generator events (`--subset 1000:0-1023`). The test must hold exactly those
events, each once, and the reference must hold all of them, read from the same generator file. A reversed range
is an error. An unpaired test declares the events and the runs of both samples. A repeated event stops the tool,
and so does a run whose rows copy those of another run. The list of quantities is fixed in the tool and does not
follow what the reference holds: a stage that is missing from the reference or from the test is an error. Any
missing value in a summary is an error, before replicas are averaged. A divisor within five standard errors of
zero is an error too. This covers a reference value, a sum of signed weights, a track count and a residual
width. Every column of a summary other than `gen_file` must be a number, so equality and estimation read the same
values. A file may be given once on one side, and the same path on both sides is an error: the reference cannot
be its own test. Runs are compared with their columns in a fixed order, so a copy with reordered columns is
still a copy. An unpaired run that holds the same events and values as another run of either sample is an
error too. `--threshold` must be finite and positive. A misspelled or empty `--only` stops the
tool. Nothing is filled with zero. The summary tool also stops
if the tables of a run do not hold the same events, or if the run has another number of events than declared.

Estimate. For a quantity with value R in the reference and T in the test, `physics_gate.py` prints the relative
shift d = T / R - 1 and its standard error s. Each event enters through its influence f on the estimate: x - mean
for a mean, (a - Q b) / mean(b) for a ratio Q of two sums. The standard error includes the reference:

- paired: s = sd(f_t / R - (T / R) f_r / R) / sqrt(N) over the common events;
- unpaired: s^2 = var(f_t) / (N_t R^2) + (T / R)^2 var(f_r) / (N_r R^2).

A mean residual is near zero, so its shift is given in units of the mean absolute residual of the reference, whose
own uncertainty enters in the same way. A standard error that is not finite stops the tool.

Verdict at the limit L = 0.1% (`--mode equivalence`, the default):

- identical: every paired value of the test equals the reference (see below);
- pass: the interval d ± 2 s lies inside (-L, +L);
- fail: the interval d ± 2 s lies wholly above +L or wholly below -L;
- unresolved: everything else.

Bit identity. The first clause of the gate is bit identity, and an exact speedup gives a test whose summary
equals the reference in every value. The tool then gives the verdict "identical" for all quantities and ends
with code 0. Equality is decided on the rows as given, replica by replica, before any averaging. A quantity is
identical only if its computed shift and standard error are also zero. Equal summaries are written as equal bytes, so the content cannot tell such a test from a copy of
the reference. The caller therefore states where the test was produced with `--test-produced-by`, and the tool
records it in the result file with the hashes of the input files. Without that statement the test is refused.
Equal summaries do not prove equal outputs: identity at the level of the files is established by
`bench/gate/bitwise.py`.

Many quantities: "all pass" needs no correction, because every quantity has to pass on its own. A fail is one
test out of K. A fail stands only if it holds with the interval widened to a family-wise level of 5% over the
full list of quantities (Bonferroni), also when `--only` selects fewer. For 66 quantities the widened interval is
3.4 standard errors.

Power. A quantity can pass only if 2 s is below L. With no true shift it passes with probability
2 Phi(L / s - 2) - 1. The target is a probability of 90% at zero true shift, which needs s below L / 3.64, or
0.027%. The tool gives this probability per quantity, apart from the verdict. With a true shift of half the
limit the same target needs s below 0.015%.

| Exit code | Meaning |
|---|---|
| 0 | all quantities pass or all are identical, or the generation change is accepted |
| 1 | a fail that stands at the family-wise level, or a generation quantity beyond two standard errors |
| 2 | no fail and some quantities unresolved, or an incomplete generation comparison |
| 3 | invalid input |
| 4 | fails, none of which stands at the family-wise level |

Verdict for generation (`--mode generation`, decision 0007): a quantity is within if \|d\| <= 2 s. The verdict
needs the full list of 17 generation quantities: the 15 of the generator summaries and the two per-run ones,
given with `--extra`. The change is accepted if all 17 are within. It is not accepted if one is beyond. With a
per-run quantity missing and none beyond, the comparison is incomplete, which is no acceptance. `--only` is
refused in this mode, and so are downstream summaries. With K quantities and no real shift, about K / 22 fall
beyond two standard errors by chance. Decision 0007 sets no correction for this, and the tool applies none.

Checks of the tool. A copy of a summary with the calorimeter energy scaled by 1.003 fails on that quantity and
passes on the others. Each of these stops with an error and no verdict:

- a test with 24 events removed, with a column removed or with one missing value;
- a reversed subset range, or a misspelled quantity in `--only`;
- a test read from another generator file under the same run number;
- a reference and a test that both lack the calorimeter and particle-flow columns;
- an unpaired reference in which one run is a copy of another;
- a reference with one generator bin whose weighted mean is near zero;
- `--mode generation` with `--only`, or on downstream summaries;
- the reference file given as the test, a test equal to the reference without a stated origin, a replica file
  given twice, a run copied under another number;
- a threshold that is infinite, negative or zero.

`bench/gate/test_gate.py` holds these cases and runs in CI. It also checks that a generator file in MeV gives the
same summary as the same file in GeV, and that a residual that is not a number stops the summary tool. A generator event without its own `U` record
stops the generator summary.

A generation test without the per-run quantities gives "incomplete". The Geant4 script was tried on a login node
without starting ddsim. A stale marker with a missing input file gave a failed run. A valid marker with 1,280
events counted in the file gave a skipped run. The four job scripts have not run in a new job since these
changes. 

Chain determinism. The chain was run twice on the same Geant4 file of 1,024 events, once on CFS and once on
scratch. The CFS run is from jobs 62883038 and 62886018, the scratch run from job 62908101. The tool gives
"identical" for all 66 quantities, with the origin of the scratch run stated
(`gate_chain_determinism_golden1024.json`). The two summary files have the same SHA-256.

Job scripts. Each script waits for every child by its process id and counts the failures. A Geant4 run counts only
if the requested number of events is counted in its output file. By default nothing is reused: a fresh
production makes every run and every stage again. `G5_REUSE=1` resumes an interrupted production. A Geant4 run is
then skipped if its marker names the seed, the event count, the thread count, the commit, the SHA-256 of the
input file, the DD4hep build and a hash of the geometry files and build settings. A chain stage is skipped if its
record lists exactly the units of the call, all with code 0, and its key is unchanged. The key covers the Geant4
markers and output files, the commit, the tracked state of the ColliderML repository, the configuration file of
the stage and the key of the stage before it. These keys are not complete: geometry files included from
subdirectories and untracked ColliderML files are not seen
([issue 40](https://github.com/murnanedaniel/Geant5/issues/40)). Summaries are written to a directory of the
job, each checked for its event count. The job ends with code 0 only if every requested run id has its output
from that job.

## The reference sample

| | |
|---|---|
| Generator events | 102,400: Release 1 runs 1000 to 1158 (even numbers), 1,280 events each; checksums in `input_SHA256SUMS` |
| Geant4 | 11.3.2 and `FTFP_BERT` from the pinned image, golden steering, DD4hep with the seeding patch; one process per file, 12 threads, seed = run number |
| Geant4 job | 62908101, 4 nodes, 20 processes per node, 2 h 06 min; all 80 runs ended with code 0 |
| Chain job | 62911058, 8 debug nodes, 10 runs per node, 21 min; the tables of run 1040 again in job 62911514 |
| Summary | 102,400 rows, each (`run`, `gen_file`, `gen_event`) once, 1,280 per run, no missing value; one file of 28 MB |
| Node-hours | 11.3 for these three jobs and one failed start (62910945) |

The first 1,024 events of run 1000 are the golden input of [golden_unit.md](golden_unit.md).

The Geant4 job spent its first 18 minutes copying the Geant4 data from CFS to the nodes. From the first process
start to the last exit the 80 runs took 6,419 s, or 251 node-ms per event. This is not a ledger figure: the layout
and the DD4hep build differ from the baseline. Job 62910945 stopped after a minute, because the v23 digitisation
config names its seeds for runs 0 to 999 only; the chain now numbers its units from 0. In job 62911058 the
container of one tables unit did not start (`pasta failed with exit code 1`), and that unit alone was run again.

The summary is at `Geant5_work/gate/summaries/reference_102400.parquet` on CFS (SHA-256 `37d0fb11...b610da1b`).
It was written again on 2026-12-09 from the same tables, with `gen_file` and `gen_event` in place of the former key. The 63
measured columns are unchanged. The full outputs, 646 GB from Geant4 plus the chain files, are not kept: they are
on scratch and will be purged. Any run can be made again from its input file and its seed. The jobs above ran
with the scripts before the checks of the section "Tools" were added. Result files:
[`results/physics-gate-2026-12-08/`](https://github.com/murnanedaniel/Geant5/tree/main/results/physics-gate-2026-12-08).

## What the sample resolves

Standard error of a relative difference between the reference and a test sample of the same 102,400 events. The
paired column is for a test with its own random numbers. It comes from the 16 golden replicas of
[chain.md](chain.md): 1,024 generator events, each simulated 16 times with other seeds (`gate_power.py`,
`power_replicas.json`). The unpaired column is for an independent sample of the same size.

| Quantity | Reference mean | Unpaired, % | Paired, other seeds, % | Two paired standard errors, % |
|---|---|---|---|---|
| `tracker_simhits` | 4,232.6 | 0.122 | 0.038 | 0.076 |
| `tracker_simhit_de` (GeV) | 0.65 | 0.132 | 0.062 | 0.123 |
| `tracker_hits` | 4,016.2 | 0.122 | 0.037 | 0.075 |
| `tracker_hit_channels` | 19,770 | 0.129 | 0.051 | 0.102 |
| `tracks` | 61.77 | 0.136 | 0.018 | 0.036 |
| `truth_tracks` | 49.83 | 0.143 | 0.016 | 0.031 |
| `particles` | 7,196.9 | 0.237 | 0.048 | 0.096 |
| `calo_cells` | 31,012 | 0.152 | 0.023 | 0.046 |
| `calo_energy` (GeV) | 997.1 | 0.187 | 0.019 | 0.038 |
| `calo_energy_det10` | 356.3 | 0.230 | 0.035 | 0.071 |
| `calo_energy_det13` | 55.36 | 0.328 | 0.091 | 0.182 |
| `calo_clusters` | 265.5 | 0.113 | 0.029 | 0.058 |
| `pfos` | 268.1 | 0.113 | 0.029 | 0.058 |
| `pfo_energy` (GeV) | 1,371.8 | 0.187 | 0.026 | 0.053 |
| `pfo_energy_neutral_hadron` | 371.1 | 0.238 | 0.074 | 0.149 |

Over all 53 counts and sums the paired standard error is 0.015% to 0.091%. The unpaired one is 0.11% to 0.50%. A
quantity can pass only if two standard errors are below 0.1%. With other seeds 21 of the 53 meet this:

- tracking: `tracker_hits`, `tracks`, `truth_tracks`, the hits on both, the two matched counts;
- Geant4: `tracker_simhits` and `particles`;
- calorimeter and particle flow: cells, energy, clusters and cluster energy, `pfos`, `pfo_energy`, charged and
  photon objects;
- per subdetector: tracker code 1 and calorimeter code 10 only.

The 32 others do not. Two of them are stage totals: the summed tracker deposit `tracker_simhit_de` at 0.123% and
`tracker_hit_channels` at 0.102%. The rest are per-subdetector counts and energies and the particle-flow energy by
type, at 0.11% to 0.18%. A pass also needs the difference itself to leave room: with two standard errors at 0.08%
the measured difference must be below 0.02%. The target of the section "Tools", a pass with probability 90% at
zero true shift, is met by 11 of the 53: `tracks`, `truth_tracks`, the hits on both, the two matched counts,
`calo_cells`, `calo_energy`, `calo_cluster_energy`, `pfo_energy` and `pfos_charged`
(`pass_probability_at_zero_shift` in `power_replicas.json`). The between-event spread in `gate_power.py` is corrected for the
share of the simulation spread that the mean of 16 replicas still carries. The residuals are not in this table:
the second use below gives their standard errors on 1,024 events.

So a test with other seeds can settle most totals and leaves the finer quantities unresolved at 0.1%. With common
seeds the paired variance is 2 w^2 (1 - c), with w the simulation spread of the table and c the correlation
between the two simulations of an event. The table is then an upper limit if c is not negative. This is an
assumption. We have not measured c: that needs a first change that is not bit-identical. A test on fewer events
loses as the square root: 10,000 events resolve 3.2 times less.

## First use: generation in the packed layout

The ledger rows of [generation_packed.md](generation_packed.md) are pending this gate. This test cannot be paired.
A MadGraph run draws its events from its seed, its integration grids and the way its channels are cut into jobs.
The build in the image has its own grids, and the packed layout cuts the channels differently. No event of the new
sample is the same event as one in Release 1. The comparison is between two independent samples, and the events
carry signed weights: 34% are negative, which leaves about a tenth of the statistical weight.

The generator summary reads the momentum unit from the `U` record of the file and converts to GeV before any
cut. All 80 reference files and all files of job 62883241 are in GeV, so the summaries did not change.

Reference: the 102,400 Release 1 events. Test: the 259,268 events of the ledger layout (16 runs per node,
`nevt_job = 50`, job 62883241). Weighted means per event, `physics_gate.py --weighted --mode generation`. The
standard error now includes the reference term with its factor T / R.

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
| `pt_50_inf` | 0.878 | 0.887 | +1.07 | 1.65 |
| `eta_0_0.5` | 21.76 | 21.92 | +0.72 | 0.88 |
| `eta_0.5_1` | 20.11 | 19.91 | -0.97 | 0.76 |
| `eta_1_1.5` | 16.84 | 16.83 | -0.09 | 0.82 |
| `eta_1.5_2.5` | 21.90 | 22.03 | +0.61 | 0.84 |
| `eta_2.5_4` | 11.62 | 11.60 | -0.19 | 1.12 |
| `eta_4_inf` | 3.121 | 3.118 | -0.10 | 1.39 |

The two per-run quantities are those of [generation_packed.md](generation_packed.md), given to the tool with
`--extra`. The cross-section differs by +0.90% ± 0.59%. The merging survival differs by -0.01% ± 0.17%.

Verdict under decision 0007 (`gate_gen_*_rule0007.json`):

| Layout of job 62883241 | Test events | Test runs | Quantities | Beyond two standard errors | Largest, in standard errors | Result |
|---|---|---|---|---|---|---|
| 16 runs, `nevt_job = 50` (ledger rows) | 259,268 | 32 | 17 | 0 | 1.5 (cross-section) | accepted |
| 16 runs, unsplit | 211,113 | 26 | 17 | 0 | 1.2 (`pt_20_50`) | accepted |
| 16 runs, 4,375 per run | 192,513 | 95 | 17 | 0 | 1.7 (`pt_20_50`) | accepted |
| Release 1 process, generated in the image | 16,341 | 2 | 15 of 17 | 0 | 1.5 (`pt_20_50`) | incomplete |

The reference has 102,400 events in every row. For the ledger layout the standard errors are 0.17% (merging
survival) to 1.65% (`pt_50_inf`), as in the table above. The last row has no per-run cross-section and no merging survival, so it is incomplete and gives no acceptance.
The per-run quantities compare 199 Release 1 runs with the test runs of the table. This page does
not change the ledger: that is for the PI.

Under the 0.1% rule (`gate_gen_*.json`) every quantity of every layout is unresolved, because
none has two standard errors below 0.1%.

What 0.1% would cost here. The best particle quantity, `stable`, has a standard error of 0.29%. Two standard
errors below 0.1% need about 5 million events on each side. The spectrum above 50 GeV needs about 30 times more.
The Release 1 side cannot be made again in the image, since the image has its own build of the process. Decision
0007 gives generation its own rule for this reason.

## Second use: the seeding patch against stock DD4hep

The reference uses the seeding patch (addendum to decision 0005), and the baseline and the chain benchmarks used
the stock DD4hep of the image. The 16 golden replicas are stock runs of the first 1,024 events of run 1000, so
they pair with the reference. Test: the mean of the 16 replicas per generator event
(`--subset 1000:0-1023 --average-test-replicas`). Result (`gate_stock_dd4hep_golden1024.json`): 0 pass, 0 fail,
66 unresolved. No quantity reaches the 90% target of the section "Tools". One quantity, `matched_fraction`, has
two standard errors below 0.1%. Its difference is
+0.059% ± 0.041%, so its interval reaches beyond 0.1%. The largest difference is 1.4 standard errors, also
`matched_fraction`.

What this test bounds, by group of quantities:

| Group | Quantities | One standard error, % | Widest interval of two standard errors, % |
|---|---|---|---|
| Stage totals (counts and energies) | 17 | 0.12 to 0.45 | -1.13 to +0.67 (`tracker_simhit_de`) |
| Hits per track, matched fraction, energy per object | 3 | 0.04 to 0.31 | -0.93 to +0.29 (`energy_per_pfo`) |
| Per-subdetector counts and energies | 30 | 0.21 to 0.62 | -0.57 to +1.84 (`tracker_hits_det0`) |
| Particle-flow objects and energy by type | 6 | 0.13 to 0.59 | -1.41 to +0.77 (`pfo_energy_charged`) |
| Mean absolute residuals | 5 | 0.50 to 1.07 | -1.80 to +2.46 (`res_abs_qop_rel`) |
| Mean residuals, in units of the mean absolute residual | 5 | 0.61 to 1.20 | -1.42 to +3.39 (`bias_qop_rel`) |

The interval is the bound, and one standard error is not. The widest is on the mean q/p residual. Its shift is
+0.984% of the residual width, with an interval of -1.424% to +3.393%. No group is bounded at 0.1%. The test shows no shift at these sizes. It is not a pass at 0.1%.
