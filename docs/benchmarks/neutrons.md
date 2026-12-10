# Time and energy limits on neutrons

WP6. Neutrons and what they make take a large part of the step time in the calorimeters, most of it long after the
collision. This page compares limits on time and energy with stock FTFP_BERT, and leads to the 25 ns limit on all
tracks of the [readout window](readout_window.md). The study code is on the branch `wp6/neutrons` of this
repository (commit `ab9263d`); result files are in `results/neutrons-2026-12-09/`.

## Result

No limit on neutrons alone passes the gate without a readout window, since each one removes late tracker hits. With the
25 ns window of decision 0010 a single limit on the retarded time of every track takes the place of a neutron setting.
It reduces Geant4 from 183.5 to 141.6 node-ms per event on the full build stack. On 102,400 events one quantity of
the gate fails: 0.71% of the truth particles are missing, those recorded only for a late hit. 47 of the 66 quantities
stay unresolved at 0.1% ([readout window](readout_window.md)).

## Time saved by limits on neutrons alone

One-thread screens in the layout of the [build-level page](build_level.md), jobs 62926507 and 62930634. The
reference is the combined exact build ([page](exact_combined.md)). Below is the CPU of the event loop as a
ratio of sums over 224 paired events. The standard error of the log ratio is about 0.005 in every row.

| Limit (global time, or kinetic energy) | CPU against the combined build |
|---|---|
| neutrons, 5,000 ns | 0.998 |
| neutrons, 1,000 ns | 0.958 |
| neutrons, 300 ns | 0.905 |
| neutrons, 150 ns | 0.866 |
| neutrons, 100 ns | 0.850 |
| neutrons, 100 ns, in the calorimeters only | 0.856 |
| neutrons, 50 ns | 0.809 |
| neutrons, 35 ns | 0.787 |
| neutrons below 0.01 MeV | 0.895 |
| neutrons below 0.1 MeV | 0.846 |

## Gate without a readout window

Eight runs, 10,240 events paired with the reference, job 62927104. Every limit on neutrons fails on tracker hits,
their channels and the number of truth particles. The 35 ns limit fails on neutral-hadron energy as well. No other
quantity fails, calorimeter cells and energies included; with eight runs most of the rest are unresolved at 0.1%.

The hits that are lost are late ones. Simhits per event with a global time up to the given value, shift against the
reference in %, with a standard error of 0.11 to 0.12:

| Limit | up to 25 ns | 50 ns | 100 ns | 150 ns | all times |
|---|---|---|---|---|---|
| neutrons, 1,000 ns | -0.08 | -0.08 | -0.07 | -0.07 | -1.30 |
| neutrons, 300 ns | -0.23 | -0.24 | -0.24 | -0.23 | -2.59 |
| neutrons, 100 ns | -0.01 | -0.02 | -0.02 | -0.41 | -3.50 |
| neutrons, 50 ns | -0.04 | -0.02 | -0.68 | -1.12 | -4.19 |
| neutrons, 35 ns | -0.18 | -0.45 | -1.23 | -1.67 | -4.73 |

The tracker digitisation of the chain accepts hits at any time, so a limit that removes late hits cannot pass the
gate without a window. Decision 0010 sets that window.

The arms at 50 and 100 ns were also started at full size. We cancelled them after decision 0010 (job 62930924).

## One limit for all tracks

A limit on the retarded time of every track removes late electrons and photons as well. To size it before building
it, we ran 256 golden events with unmodified transport and marked each track, and everything it makes, from the
step that passes the limit (job 62932164). An accepted deposit is one inside the tracker window, or inside the
10 ns window of the calorimeter digitisation.

| Limit (retarded time) | Step CPU past the limit | Accepted deposits lost |
|---|---|---|
| 25 ns | 24.9% | 0 |
| 50 ns | 20.9% | 0 |
| 100 ns | 17.2% | 0 |
| 150 ns | 15.0% | 0 |

A tighter limit of 10.5 ns inside the calorimeters raises the first number to 29.0%. It loses 0.3% of the tracker
and muon deposits inside 25 ns, from particles that come back out of the calorimeters, so we did not build it.

Truth particles born after the limit, from 10,240 reference events, in % of all particles:

| Born after (retarded time) | tracker | ECal | HCal | outside | all |
|---|---|---|---|---|---|
| 25 ns | 2.26 | 0.21 | 0.02 | 1.77 | 4.26 |
| 50 ns | 1.60 | 0.15 | 0.01 | 0.48 | 2.24 |
| 100 ns | 1.29 | 0.11 | 0.01 | 0.26 | 1.67 |
| 150 ns | 1.15 | 0.09 | 0.01 | 0.22 | 1.47 |

The regions are cylinders from the envelope constants of the geometry, so a particle near a boundary can be
counted on the wrong side.

### Withdrawn: the first limit on all tracks

Our first limit on all tracks stopped a track with the Geant4 status `fKillTrackAndSecondaries`. Geant4 then
deletes every secondary the track has made so far (`G4EventManager.cc`, v11.3.2), not only those of the last step.
Early particles were lost with it. For a limit of 50 ns on the global time (`all_t50`) the number of hits falls
before the limit too. The limit on neutrons alone uses `fStopAndKill` and shows no such loss.

| Global time of the hit (ns) | `all_t50`, shift in % | neutrons at 50 ns, shift in % |
|---|---|---|
| 0 to 5 | -0.1 | 0.0 |
| 20 to 25 | -1.7 | -0.2 |
| 35 to 40 | -5.7 | +0.6 |
| 49 to 50 | -27.5 | +1.1 |

The gates of the configurations `all_t50` and `all_t100` and the timings of `all_t1000`, `all_t100`, `all_t50`,
`rt25`, `rt50` and `rt100` (jobs 62926507, 62927104, 62932836) come from that action. We do not use them. The limit on the
[readout window page](readout_window.md) uses `fStopAndKill` and drops late secondaries when they are stacked.

## Not adopted

### Neutron general process

Geant4 can put the processes of a neutron under one combined process, which samples
the step once. With the FTFP_BERT neutron processes and cross-sections it is slower here (job 62932836), so we ran no gate.

| Build | CPU with the general process against the same build without it |
|---|---|
| stock image build | 1.042 (0.004) |
| combined exact build, with our cross-section cache | 1.077 (0.004) |

### Russian roulette

The HEP Software Foundation white paper ([arXiv:1803.04165](https://arxiv.org/abs/1803.04165),
sections 8.2 and 10.1) describes it for CMS: below a few MeV, N-1 of N neutrons and photons are stopped in
calorimeter regions and the survivor has weight N. It saves 25% of the time for minimum bias and 30% for ttbar.
The survivor stands for N particles, so every deposit must be multiplied by the weight. The hits DD4hep writes have
no field for it. Weighted energies would also change the spread of cell energies, and counts of hits, cells and
truth particles would stay biased. We did not time it.

### Woodcock tracking of neutrons

A first version ran on two events. WP10 looks at the cost of neutron steps at
volume boundaries in another way, and we stopped there.

## Other experiments

| Experiment | Neutron time limit | Source |
|---|---|---|
| ATLAS, 2010 | 150 ns, with 10 to 15% less time | [arXiv:1005.4568](https://arxiv.org/abs/1005.4568), section 5.5 |
| ATLAS, nominal | 250 ns | HSF white paper |
| CMS | 500 ns | HSF white paper |
| CLD | no setting in its ddsim steering file | CLD configuration |
