# Field and navigation

WP9. **Status: a measurement. Not accepted, and not in the total of the hill climb.**

The magnetic field of the ODD is zero in the calorimeters and the muon system, but Geant4 still calls the field
integration there. We give these volumes a field manager without a field, so that charged particles move in straight
steps. We call this the null field.

- It saves 13.1% of the node time in a long run.
- No quantity fails in the physics gate at 0.1%, but 45 of 66 are unresolved.
- Three particle-flow energies are more than two standard errors low. This gate cannot exclude a shift of 0.1% to 0.2%
  in them.
- A change with identical output gives more than half of the saving (see [below](#against-the-zero-field-driver)).

The decision is open. A first comparison with that change is below, from short runs. There is no comparison in long runs yet.

## Where the field is called

DD4hep gives the ODD one solenoid field, for \|z\| below 3,000 mm. Everywhere else it is zero.

| Radius (mm) | Field (T) |
|---|---|
| 0 to 1,160 | 3 |
| 1,160 to 1,200 | 0.5 |
| above 1,200 | 0 |

The barrel part of the ECal starts at a radius of 1,250 mm, and its endcaps at \|z\| = 3,200 mm.

| 16 golden events, job 62932882 | Share |
|---|---|
| field calls that return zero | 75.6% |
| steps of charged particles that start where the field is zero | 95.9% |

## The change

`--null-field` of `stack/ddsim_golden.py` takes the names of the volumes (`bench/plugin/src/Geant5NullField.cpp`). We
use the ECal and HCal, barrel and endcaps, and the muon system. The action first reads the field at sampled points on the
surface of each envelope. If one of them has a field, the volume stays as it was. This is a sample and not a proof.

The output is not identical to stock: the simulated hits differ in almost every event. We posit that a straight step and an integrated
step in zero field differ by rounding, and that the random numbers of the shower differ after that.

With the option off, the output is that of main. We compared 256 golden events of this branch with main at `1e24ac2` (job 62952741), and all are bit-identical.
This holds for the full stack, with the limit, the slab walk, the lean electron step and the zero-field driver, and also without any of these options.

## Time

Short runs: 32 pairs of one-thread processes with 8 golden events each, on one node. The ratio is the CPU time of the event loop
with the null field against the same build without it. The last column is the standard error of the mean log ratio.

| Build | Ratio | Standard error | Job |
|---|---|---|---|
| image, as shipped | 0.905 | 0.004 | 62933021 |
| profile-guided | 0.902 | 0.005 | 62934587 |
| profile-guided, repeat | 0.902 | 0.004 | 62936337 |
| full stack with the 25.5 ns limit | 0.872 | 0.003 | 62943520 |

The long run (job 62946725) uses the full stack with the slab walk and without a time limit. It has the layout of the ledger, 16 x 16 threads
with 1,024 events per process. Start-up is included in the first row.

| Per event | Without | With the null field | Change |
|---|---|---|---|
| node-ms | 140.0 | 121.6 | -13.1% |
| node-ms without start-up | 136.3 | 117.7 | -13.6% |
| CPU-s of the event loop | 33.56 | 29.01 | -13.6% |

This is one run per build, one after the other on one node, so we have no measured spread for it.

### Against the zero-field driver

The [zero-field driver](zero_field_steps.md) shortens the integration in zero field and keeps every bit of the output. Both changes were timed in one job, 62949489, with
three runs per build on one node. All builds have the slab walk and the lean electron step, and no time limit. Each process had only 64
events, and start-up is left out.

| Change | Node time | CPU time |
|---|---|---|
| zero-field driver | -9.4 ± 0.7% | -7.6 ± 0.9% |
| null field | -13.4 ± 0.5% | -14.1 ± 1.2% |
| both | -14.5 ± 0.7% | -13.3 ± 0.8% |
| null field on top of the driver | -5.6 ± 0.7% | -6.1 ± 0.3% |

So on top of a change that needs no physics gate, the null field saves another 5.6% of the node time in these short runs. The size in a long run is not
measured.

## Gate

The test sample has the events and seeds of the stock reference: 80 runs, 102,400 paired events. It runs on the full
stack with the 25.5 ns limit and the null field. The slab walk is off. Both samples pass the
[25 ns window](readout_window.md) and then the same chain. The reference summaries are those of the gate of the limit (job 62936784).

| Verdict at 0.1% | Quantities |
|---|---|
| pass | 21 |
| fail | 0 |
| unresolved | 45 |

Unresolved means that the interval of two standard errors reaches beyond 0.1%. For 24 of the 66 quantities the
interval is narrow enough to fit inside the threshold at all. Only 12 would pass with a probability of 0.9 if the true shift were zero.

| Quantity | Shift (%) | Two standard errors (%) | Verdict |
|---|---|---|---|
| tracker simhits | -0.024 | 0.071 | pass |
| tracker measurements | -0.021 | 0.070 | pass |
| tracks | -0.002 | 0.036 | pass |
| hits on truth tracks | +0.005 | 0.033 | pass |
| truth particles | -0.039 | 0.090 | unresolved |
| calorimeter cells | -0.001 | 0.045 | pass |
| calorimeter energy | +0.002 | 0.037 | pass |
| cluster energy | -0.015 | 0.029 | pass |
| particle-flow objects | +0.010 | 0.058 | pass |
| particle-flow energy | -0.105 | 0.093 | unresolved |
| energy of neutral hadrons | -0.192 | 0.149 | unresolved |
| energy per particle-flow object | -0.115 | 0.105 | unresolved |
| energy of charged objects | -0.163 | 0.203 | unresolved |
| energy of photons | +0.097 | 0.132 | unresolved |

The test sample changes the limit and the null field together, so this gate does not separate them.

### The truth rule is not that of decision 0010

Both samples use `--keep-rule`: particles that stock Geant4 records only for a hit past the window are removed from the reference as
well. [Decision 0010](../decisions/0010-readout-window.md) as written removes only particles born past the window.

Under decision 0010 as written, the number of truth particles fails from the limit alone. The
[gate of the limit](readout_window.md#result-on-80-runs) has 0.71% fewer, with a standard error of 0.04%. These are 49 particles per event. The
limit is part of the test sample here, so the same failure is expected. We did not evaluate this sample under that
rule.

### Three particle-flow energies

| Quantity | Shift (%) | Standard error (%) | Shift in standard errors |
|---|---|---|---|
| particle-flow energy | -0.105 | 0.046 | 2.3 |
| energy of neutral hadrons | -0.192 | 0.074 | 2.6 |
| energy per particle-flow object | -0.115 | 0.053 | 2.2 |

If all 66 quantities were independent, with no true shift and normal errors, about three would lie beyond two standard errors by chance. These three are the only ones. They are
related, because the first contains the second and the third is the first divided by the number of objects. The correlation of their differences per event is
not the same for each pair:

| Pair | Correlation |
|---|---|
| particle-flow energy, energy per object | 0.84 |
| particle-flow energy, energy of neutral hadrons | 0.15 |
| energy of neutral hadrons, energy per object | 0.04 |

So the first and third move together, and the neutral hadrons move mostly on their own. The calorimeter
energy and the cluster energy pass with shifts below 0.02%. That does not settle the question. **This gate cannot exclude a shift of about 0.1% to 0.2% in these three
quantities.**

### Where the three shifts come from

This part was made after the result, as a diagnostic only. The verdicts above stay as they are.

In batch 2 of the gate, 20 of 7,680 events held most of the variance of the particle-flow energy. In these events a charged particle
has a badly measured momentum, and the particle flow takes its energy from the track. We fixed the same share for all 80
runs before we looked at the shifts (`bench/pflow_outliers.py`). These are the 267 event pairs with the largest difference in particle-flow energy, in
either direction.

| Shift (%) | All events | Part from the 267 pairs | Part from the others |
|---|---|---|---|
| particle-flow energy | -0.105 | -0.079 | -0.026 |
| energy per particle-flow object | -0.115 | -0.078 | -0.037 |
| energy of neutral hadrons | -0.192 | +0.009 | -0.202 |

| Without the 267 pairs | Shift (%) | Standard error (%) |
|---|---|---|
| particle-flow energy | -0.026 | 0.016 |
| energy per particle-flow object | -0.037 | 0.030 |
| energy of neutral hadrons | -0.202 | 0.074 |

About three quarters of the shift in the particle-flow energy comes from these few events, and two thirds of the shift in the energy
per object. The shift of the neutral hadrons does not come from them at all. It stays at 2.7 standard errors.

The pairs are chosen by the size of the same difference that is then averaged. That pulls the first two shifts towards zero, so the
second table does not show that they are zero.

### The same shifts without badly measured tracks

This is also a diagnostic made after the result, and it changes no verdict. We chose the cut from one stock run (1026), before the script was first applied to a null-field table: a charged object is left out of
both samples when its track has a relative momentum uncertainty above 0.10. The uncertainty is that of the ACTS fit, `err_eQOP_fit / |eQOP_fit|`
in `tracksummary_ambi.root`.

The tables of the 80 runs were not kept, so this uses the earlier gate on 8 runs (job 62938086). That sample has no time limit and no window, and it
does not show the shifts of the 80 runs.

| 8 runs | Stock | Null field |
|---|---|---|
| charged objects | 632,889 | 632,698 |
| left out by the cut | 688 | 705 |
| their share of the charged energy | 1.9% | 2.4% |

| Shift (%) | All objects | Without those above the cut |
|---|---|---|
| particle-flow energy | +0.195 ± 0.156 | -0.017 ± 0.063 |
| energy per particle-flow object | +0.225 ± 0.174 | +0.013 ± 0.102 |
| energy of neutral hadrons | -0.006 ± 0.234 | -0.006 ± 0.234 |

The errors treat the mean of the reference as fixed, so they are approximate.

The cut removes one object in a thousand and makes the error of the particle-flow energy 2.5 times smaller. With these errors the 8 runs cannot test a shift of 0.1%.
The neutral hadrons are not affected, because only charged objects are left out.

Leaving objects out of a sum is not a cut in the reconstruction. If Pandora refuses such a track, most of its energy comes back as neutral objects (Release 2 study,
`testbed/v23_plan/r10/trackcut/REPORT.md` of colliderml-release-2). So these numbers do not predict a gate with that cut switched on.

### Which stored quantities mark these objects

This is a study of the stock sample alone, also made after the result. It is no criterion of the gate. In run 1026 every charged object has one track, and its energy is within 2% of
the fitted momentum of that track. In the 80 stock runs we counted the charged objects whose energy is
above the true momentum of the matched particle by more than a given amount (job 62951512, `flags_80_runs.json`). The sample has 6.29 million charged objects. The 1% without a matched particle are in neither count.

| Too high by more than | 100 GeV | 300 GeV | 1 TeV | Good objects marked |
|---|---|---|---|---|
| objects | 710 | 227 | 83 | |
| relative momentum uncertainty above 0.10 | 596 | 225 | 83 | 0.066% |
| relative momentum uncertainty above 0.15 | 473 | 210 | 83 | 0.018% |
| fewer than 10 measurements | 452 | 173 | 72 | 6.7% |
| chi2 per degree of freedom above 3 | 14 | 7 | 7 | 0.062% |
| at least one hole | 123 | 40 | 15 | 6.9% |
| clusters hold less than 0.3 of the energy | 335 | 166 | 80 | 7.7% |

A good object is above 1 GeV and within 20% of the true momentum (5.94 million objects). The momentum uncertainty is the only one of these quantities that marks most of the objects and few good ones. Chi2 and holes do not.

| Too high by more than | 100 GeV | 300 GeV | 1 TeV |
|---|---|---|---|
| missed by a cut at 0.15 | 237 | 17 | 0 |
| of these, true 1/p more than five fitted standard deviations above the fitted one | 116 | 13 | 0 |

For these the fitted uncertainty is far too small. The comparison needs the truth, so it is no test that a user could apply. The summed excess of the 710 objects is 4.3 GeV per event of the sample. The mean particle-flow energy is 1,371 GeV.

The Release 2 study has the rate of such events and the effect of the cut in Pandora on 10,240 events. It counts 33 events with a bad charged object above 300 GeV. A cut at 0.15 leaves 2 of them.
Its cost is 0.018% of good tracks above 1 GeV of transverse momentum. The last column here has the same value with another definition of good. The packaged v23 track tables are reported to hold the covariance, chi2 and hole counts, so a
user can apply this cut. We did not open a packaged file ourselves. The tables of a single run used here do not hold them.

### Were the options on?

A test sample whose option never reaches Geant4 is stock, and the gate would pass it. This happened to our first attempt at the gate (job
62934587), which is therefore not a test of the null field. Since then `bench/gate/options_active.py` runs in each job.

| Check, all 80 runs | Result |
|---|---|
| null field stated in the log for all nine envelopes | by every thread, none skipped |
| events that differ from stock, per run and simulated quantity | at least 1,276 of 1,280 |
| tracker and muon hits later than 26 ns, test sample | 2 of 30,886,030 |
| the same, stock | 2,930,745 of 35,935,632 |

The job itself only looked for the line of the barrel ECal. We checked the other envelopes afterwards in the stored logs of all 80 runs
(`null_field_lines_80_runs.json`), and the check now covers every one. That events differ from stock does not show that the null field was on, since the limit changes them as well.
The log lines do.

Hit times in this section and the next are retarded times, the global time minus the time of flight of light from the origin. The hit counts are from the first 64 events of each run. `limit_check.py` and `check_outputs.py` also pass for every batch.

### One check was loosened during the gate

The check on late hits became less strict after the first runs. It counts the hits with a retarded time past the limit plus 0.5 ns.

| | Required of the test sample |
|---|---|
| before | no such hit |
| after | their share is below a thousandth of the share in the stock file of the same run |

Batch 2 was rejected under the old rule, because of a single hit:

| Run 1028, first 64 events | Test sample | Stock |
|---|---|---|
| hits | 363,943 | 413,443 |
| later than 26 ns | 1 | 34,089 |
| share | 0.0003% | 8.2% |
| largest share that the new rule allows | 0.008% | |

That hit is at 26.9 ns. The limit acts between steps, so a slow particle can end a step late. If the limit were off, we
would expect a share close to that of stock. We have no sample with the null field alone and the same check.

We changed the rule two minutes after the rejection, on 9 December at 21:59 (commit `6f068d3`). This is what we had seen of the results by then:

| Sample | Seen before the change? |
|---|---|
| earlier gate on 8 runs, without the window (job 62938086) | yes: 0 fail, 2 pass, 64 unresolved |
| batch 0, 6 of the 80 runs (job 62943494) | yes: 0 fail, 2 pass, 64 unresolved |
| the other 74 runs | no |
| all 80 runs together | no, evaluated once after the last run had finished |

Between the change and the final evaluation we also ran the gate tool on batch 2 alone, for a study of its statistical power.

Two of the 80 runs need the new rule. They are 1028 and 1146, with one late hit each. The other 78 pass the old one as well.

For batch 2 the gate uses the repeat. The first attempt has equal simulated quantities in every one of its 7,680 events
(`b02_against_b02r.json`). Most events differ in some quantity after digitisation, because the two attempts store the events in a different order.

## Exact helix in the tracker

In the tracker the field is uniform, so a helix is an exact solution. We tried a helix stepper there on top of the null field
(`--uniform-field`), again with 32 pairs of processes.

| Build | Ratio | Standard error | Job |
|---|---|---|---|
| profile-guided | 0.983 | 0.004 | 62940065 |
| full stack with the 25.5 ns limit | 0.990 | 0.004 | 62943520 |

It saves 1% to 2% and changes the tracker hits, so it would need a gate of its own. No gate has been run.

Both timings were made with a fault in the code. Of the 114 parts of the tracker that got the uniform field, 20 contain volumes that are also
placed where the field is not uniform, and those placements got it too. The code now leaves these 20 out (job 62952741), and we have not timed it again.
The saving of the corrected version is therefore not known. We recommend leaving the helix out for now.

## Fewer volume levels in the calorimeters

The slices of all four calorimeters are at depth 5 of the volume tree. We estimated the most that a flatter tree could
save from the profile of the full stack (`bench/census_depth_bound.py`).

| Share of the CPU time of the event loop | % |
|---|---|
| all work that touches the levels | 4.6 |
| saving if all of this work fell with the number of levels | at most 1.9 |
| saving if locating a point falls only at the end of a layer | about 1.1 |

We did not build a flatter geometry for this.

## What was not checked

- The null field and the slab walk together have no physics gate. The long run above is a timing only.
- The null field and the zero-field driver together have no physics gate either. They run together on 32 events.
- The field was not sampled inside the envelopes, only on their surface. The action now also refuses a volume that is placed elsewhere too. The gate ran before that test was added. On the ODD no volume is
  refused: all nine envelopes are set in every thread (job 62952741).
- The tables of muon hits are not part of the gate.

Result files: `results/field-navigation-2026-12-09/`. Its README lists each job.
