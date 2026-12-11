# Two passes: calorimeter showers on GPUs, everything else on CPU nodes

Work package 5, 2026-12-10. Follow-up of [GPU transport: first measurements](gpu_transport.md). Question: what does a
golden event cost if a CPU node transports everything but the electromagnetic showers in the calorimeters, and a GPU
node transports those showers afterwards from a file?

**State: the route fails the physics gate, and the second pass is over the stop rule of 35 node-ms per event. Work on
GPU speed has stopped.**

| | Result |
|---|---|
| Physics gate, 66 quantities, 10,240 paired events | 16 fail, 49 unresolved, 1 pass |
| Second pass in the gate runs, with field | 36.2 node-ms per event, against a limit of 35 |
| Whole route: both passes and the merge, without generation and the stages after Geant4 | 81 node-ms per event as a sum of parts measured in separate jobs, or 71 as a projection to long processes |
| Geant4 alone, same time limit, slab walk and null field | 94.6 node-ms per event with start-up, long run of job 62943469. Readout window and truth cut are not included |
| Geant4 alone in the [official total](../hill_climb.md), measured after this study | 93.8 node-ms per event, with the 25.5 ns limit and the 25 ns readout window. Since 11 December 83.6 with a new compiler profile, single events and the electron drop |
| Target of the project, all stages together | 36 node-ms per event |

## A. The physics gate

The samples are 8 runs of 1,280 events, with even run numbers from 1000 on. Seeds and generated events are those of the Geant4 reference, so events
are paired. Both sides have the 25 ns readout window of [decision 0010](../decisions/0010-readout-window.md). The [gate](physics_gate.md) covers simulated hits, digitised and reconstructed quantities, and the stored particles. The limit is
0.1%. A quantity fails if its interval of 2 standard errors lies outside the limit, and it is unresolved if the interval crosses the limit.

To separate the two changes, the second pass was run twice from the same records (job 62947462): by Geant4 on the CPU, and by Celeritas
on the GPU.

| Comparison | What it isolates | Fail | Unresolved | Pass |
|---|---|---|---|---|
| Geant4 in two passes against Geant4 in one | the split | 7 | 58 | 1 |
| GPU against Geant4, second pass from the same records | the GPU | 24 | 26 | 16 |
| GPU second pass against Geant4 in one pass | both | 16 | 49 | 1 |

Differences in %, with one standard error in brackets. Bold fails the gate. Plain numbers pass or are unresolved.

| Quantity | Split | GPU | Both |
|---|---|---|---|
| ECal barrel cells | -0.07 (0.09) | **-0.55 (0.01)** | **-0.62 (0.09)** |
| ECal endcap cells, detector 9 | +0.03 (0.19) | **-0.64 (0.02)** | **-0.61 (0.19)** |
| ECal endcap cells, detector 11 | -0.15 (0.19) | **-0.65 (0.01)** | **-0.80 (0.19)** |
| HCal barrel cells | +0.40 (0.23) | **-0.36 (0.03)** | +0.04 (0.23) |
| HCal endcap cells, detector 12 | +0.46 (0.19) | **-0.43 (0.03)** | +0.03 (0.19) |
| HCal endcap cells, detector 14 | +0.17 (0.19) | **-0.46 (0.03)** | -0.30 (0.19) |
| calorimeter energy, all | +0.01 (0.06) | **-0.34 (0.01)** | **-0.33 (0.06)** |
| cluster energy | +0.04 (0.05) | **-0.36 (0.01)** | **-0.33 (0.05)** |
| neutral hadrons | -0.25 (0.17) | **-0.36 (0.08)** | **-0.61 (0.17)** |
| neutral hadron energy | -0.17 (0.23) | **-0.88 (0.14)** | **-1.05 (0.23)** |
| simulated short strip endcap hits, detector 3 | +0.08 (0.24) | **+0.22 (0.06)** | +0.30 (0.24) |
| simulated short strip endcap hits, detector 5 | -0.24 (0.24) | **+0.34 (0.05)** | +0.10 (0.25) |
| tracks | -0.08 (0.06) | +0.00 (0.01) | -0.07 (0.06) |
| tracks matched to a particle | **-0.46 (0.06)** | -0.01 (0.01) | **-0.47 (0.06)** |
| q/p residual | **-2.21 (0.44)** | -0.13 (0.13) | **-2.34 (0.44)** |
| stored particles | **-44.8 (0.2)** | 0.00 (0.00) | **-44.8 (0.2)** |

**The HCal is low on the GPU, by 0.36 to 0.46% in cells, although the last column does not show it.** In these events the split lies
high, within 2.4 standard errors of zero. That hides the deficit of the GPU in the barrel and detector 12, and part of it in detector 14.

The split fails only in quantities that use the stored particles. Its hit and calorimeter quantities are mostly unresolved, with errors of
0.1 to 0.3%, so this sample does not show that the split is safe at 0.1%.

### Do the failures have a known cause?

The deficit in the calorimeters and the neutral hadrons has no known cause. Celeritas has no photonuclear or electronuclear processes in this setup, which was our candidate. We repeated
the Geant4 second pass without them (job 62950837, 2,560 events, the same records):

| Difference to the full Geant4 second pass, % | Geant4 without nuclear processes | GPU |
|---|---|---|
| ECal barrel cells | +0.19 (0.02) | -0.57 (0.02) |
| ECal endcap cells, detectors 9 and 11 | +0.21 (0.03), +0.22 (0.03) | -0.62 (0.03), -0.63 (0.03) |
| HCal barrel cells | -0.15 (0.06) | -0.42 (0.06) |
| HCal endcap cells, detectors 12 and 14 | -0.11 (0.05), -0.02 (0.06) | -0.56 (0.05), -0.51 (0.06) |
| calorimeter energy, all | +0.15 (0.01) | -0.36 (0.01) |
| neutral hadron energy | -0.20 (0.29) | -0.99 (0.28) |

In the ECal the missing processes shift Geant4 the other way, so they cannot be the only cause there. Against Geant4 without them the GPU is lower still, by 0.76 to 0.85% in ECal cells. In the HCal
they give about a third of the barrel cell deficit and less in the endcaps, with large errors.

The failures in matching and q/p have a likely cause, but a test of it does not reproduce their size. Particles born in the calorimeters can scatter back into the tracker and leave
hits there. The second pass does not store them, and their hits go to the particle that entered the calorimeter. We took such particles out of
the truth of stock Geant4 in 2,560 events, with all hits unchanged. The outputs are in `results/gpu-two-pass-2026-12-09/isolate`:

| Taken out of the truth, difference in % | Tracks matched | q/p residual | Stored particles |
|---|---|---|---|
| born in a calorimeter, without tracker hits | 0.00 (0.00) | 0.00 (0.00) | -74.7 (0.2) |
| born in a calorimeter, all | -1.91 (0.04) | -3.91 (0.24) | -76.8 (0.2) |
| e-, e+ and gamma born in a calorimeter, with their products | -0.83 (0.02) | -3.09 (0.23) | -57.4 (0.2) |
| the split, same events | -0.42 (0.12) | -1.11 (0.88) | -44.8 (0.3) |

The loss of these particles alone makes matching quantities fail, so the link between hits and stored particles is a way to these failures. The last test was
meant to copy the split. It removes more particles than the split does and gives twice the shift in matched tracks. We did not find the reason. The q/p
shift of the split is unresolved in these events, and fails in the full sample. A fix would be to store such particles in the second pass and keep the
links of their hits. It was not written or tested.

The same gate with the calorimeter contributions of every cell sorted by time in both samples, as a test: 7, 24 and 18 fail. The two new failures in the last column are the cells and the energy of detector 14. Sorting stock Geant4 alone makes 8 quantities fail. The digitiser
counts the first stored contribution of a cell without its time cut (section C), so the stored order matters.

Without magnetic field on the GPU, the GPU column fails in 38 quantities instead of 24, with the contributions sorted in both cases. The short
strips of the endcaps are then 2.6% low. This chain was run only in the sorted form. The result for "both", without field and with contributions as stored, comes from an
earlier gate run (job 62946269). In that run 25 quantities fail, 40 are unresolved and 1 passes.

## B. Cost

| Item | node-ms per event | Basis |
|---|---|---|
| first pass with start-up and tail | 30.5, 30.9 | 16 x 16, slab walk, 512 events per process (job 62943452). The null field was not used |
| second pass, whole event loop with field | 36.2 | gate runs, 4 processes x 4 threads, 1,280 events per process (job 62947462) |
| second pass, start-up and exit | 9.0 | 46 s per process in the same runs. With 8,192 events per process it would be 1.4 |
| merge, readout window and truth cut | 4.7 | 128 processes on one CPU node (job 62945360). About half of it is the merge. A Geant4-only route has no merge |
| **sum** | **81** | from separate jobs, no run of the whole route was timed. With 1,024 events per process in the first pass and 8,192 in the second we project 71 |

The field is needed for the tracker hits of particles that leave the calorimeters. It costs 6 to 7 node-ms:

| Second pass, node-ms per event | Without field | With field |
|---|---|---|
| steady rate (job 62947111) | 27.0 | 33.2 |
| whole event loop in the gate runs | 29.1 | 36.2 |

The second pass now puts 32 physics events into a batch and sums calorimeter cells on the device. Earlier variants, at 48 to 66 node-ms, are in
sections 3 and 5.

### What a slab walk on the device could save

This is an estimate on paper. No such walk was written. Geant4 uses one on the CPU: photons cross the layers of the ECal without a step
per plane. Steps on the device, in millions per event, and GPU time from the kernel timing of job 62943697 (164 ms of one GPU per event):

| Particle | Steps | Of which end at a boundary | Walk possible |
|---|---|---|---|
| photon | 6.17 | 5.23 | 4.49, planes inside an ECal stack |
| e- | 2.57 | 0.27 | no, scattering and energy loss limit the steps |
| e+ | 0.55 | 0.14 | no |

| Cost per step, one GPU | ns |
|---|---|
| photon step | 5.5 |
| charged step | 12.3 |
| boundary crossing | 5.2 |
| pre-step | 1.1 |

By the average cost per step, the 4.49 million photon steps hold 32% of the kernel time. How much of that is saved depends on the cost of launching the step
iterations, which is 7.2 of the 27.0 node-ms of the steady rate without field:

| Assumption | Saving, node-ms |
|---|---|
| launches stay as they are, the share applies to the rest | 5.3 |
| the share applies to everything | 8.7 |
| the number of iterations also halves, a guess | 11.1 |

The arithmetic of the walk, 0.1 to 1.1, is taken off in each row. The saving is then subtracted from the 36.2 of the gate runs.

Every row of the next table is a projection to long processes. The last column compares with a CPU route at 85 to 90 node-ms, itself a projection.

| Route, node-ms per event | First pass | Second pass | Its start-up | Merge | Sum | Below the CPU route |
|---|---|---|---|---|---|---|
| today | 28.4 | 36.2 | 1.4 | 4.7 | 71 | 1.20 to 1.27 times |
| with the walk, unfavourable | 27.1 | 30.9 | 1.4 | 4.7 | 64 | 1.33 to 1.40 times |
| with the walk, central | 26.1 | 29.2 | 1.4 | 4.7 | **61** | 1.38 to 1.47 times |
| with the walk, every assumption favourable | 25.0 | 25.1 | 1.4 | 4.7 | 56 | 1.51 to 1.60 times |

No row contains the cost of a fix for the physics.

The first pass in the last three rows includes the changes of the CPU route that also apply to it:

| Change of the CPU route | In the first pass |
|---|---|
| time limit and slab walk | already in the measured 30.5 and 30.9 |
| null field in the calorimeters | applies to charged hadrons and muons only, 0.7 to 1.8 node-ms. Most of its gain in Geant4 alone comes from e- and e+, which the first pass stops there |
| truth arrays | applies to the tracks that are still followed, 0.3 to 1.3 |
| lean e- and e+ step | only in the tracker, about 0.3 |

These three gains are scaled from shares of steps and stepping time. None was measured in a first pass.

The route would be taken up again if this estimate put it at least 1.5 times below the CPU route, and both groups of failures had a cause with a
fix. Against the projected CPU route the central estimate stays below 1.5 times, so the first condition is
not met. Only the row with every assumption favourable reaches it. The second condition is not met either: the calorimeter deficit has no known
cause (section A).

**Update, 10 December.** Geant4 alone with the time limit and the readout window has since been [timed](window_timing.md) at 93.8 node-ms per event, above the
projected 85 to 90.

| Route | Below the measured CPU route |
|---|---|
| today | 1.33 times |
| with the walk, unfavourable | 1.46 times |
| with the walk, central | 1.53 times |
| with the walk, every assumption favourable | 1.67 times |

The central estimate is then just above the first condition. It remains a projection without the cost of a physics fix, set against a measurement.
The second condition is not met, so the route stays stopped.

## C. What was found on the way

| Finding | Effect | State |
|---|---|---|
| Tracker and muon hits depended on the number of events in a batch | strip hits +4 to +41% in section 8 | fixed in the plugin. 1 and 32 events per batch now agree within 2.3 standard errors (job 62945722), with errors of up to 1.2% |
| No magnetic field in the second pass | short strips of the endcaps -2.6%, long strips +1.0 to +1.3% | field switched on, 6 to 7 node-ms. The simulated short strip hits of the endcaps are then +0.22 and +0.34% against Geant4, which still fails |
| Celeritas 0.7.1 can pair the cross sections of a compound with the wrong elements | wrong bremsstrahlung spectrum in the readout board of the ECal | fixed in our patch. It moves the ECal barrel cells by -0.01 (0.01)%, so it does not explain the deficit |
| The digitiser counts the first stored contribution of a cell without its time cut | see below | not changed. This is a property of the production chain |

The digitiser is `DDCaloDigi.cc` of k4GaudiPandora, commit `1f04be1`. The HCal rule starts at line 682, the ECal rule at line 378. We sorted the
contributions of 256 stock events by time, with the random smearing of the digitiser off:

| Collection | Share of all cells with a late first contribution | Share of digitised cells that count one | Digitised energy, sorted against stored |
|---|---|---|---|
| ECal barrel | 22.7% | 0.08% | -0.007% |
| ECal endcap | 15.3% | 0.11% | -0.009% |
| HCal barrel | 87.8% | 17.4% | -0.42% |
| HCal endcap | 80.7% | 23.6% | -0.48% |

The cut of the digitiser is -1 to 10 ns after the time of flight, shorter than the readout window of 25 ns. The second pass therefore returns separate sums
for contributions inside and after the 10 ns cut. The merge tool puts those inside the cut first. This is not the order of Geant4, and a control with
sums alone moved the HCal cells by -0.36 to -0.41% (job 62946389). Cells without any contribution inside the cut are not digitised.

We also checked the ECal deficit without transport. None of these checks shows a cause.

| Check | Result |
|---|---|
| bremsstrahlung below 1 GeV, formulas and data of Celeritas against 4 million Geant4 samples per energy, in W, Cu and Si | agree within errors from 0.3 to 999 MeV |
| the same for the relativistic model, at 1.5 and 10 GeV | agree within errors |
| photons of 0.5 to 1 MeV in tungsten, from recorded steps | -1.5 (0.7)% and -0.7 (1.1)% in two samples |
| production cuts | one cut of 0.7 mm for all 17 materials. The lowest photon and electron energies agree in the ECal layers |

These checks cover the formulas and tables. They do not test the compiled device code.

Sections 1 to 8 below describe the earlier stages of the work, up to 2026-12-09. Their second pass ran without magnetic field, and the tables of sections 3 and 5
do not include the changes above.

## 1. First pass: the host floor

One job on two CPU nodes, with the full stack of the [build-level page](build_level.md): profile-guided Geant4 with
`initial-exec` storage, name order and the TBB allocator. Each variant ran all 1,024 golden events once, in 16
processes x 8 threads.

| Variant | node-ms per event | CPU-s per event |
|---|---|---|
| control (one on each node) | 192.5, 192.3 | 22.6, 22.2 |
| 25 ns retarded-time limit | 151.0 | 17.3 |
| calorimeter EM stopped, written to the bank | 65.5 | 8.0 |
| calorimeter EM stopped, written, 25 ns limit | **35.3** | 4.6 |
| the same without writing | 34.5 | 4.5 |
| all EM stopped | 57.0 | 6.9 |
| all EM stopped, 25 ns limit | 28.1 | 3.7 |

The long run of the same stack gives 185.5. The control here is 4% above it, with 64 events per process. Rates are
steady event-loop rates without start-up. The variant in bold runs its loop in about 35 s, so its rate is less
certain than that of a long run.

Later runs used a limit of 25.5 ns and wrote the bank. Job 62943452 ran pools of 8,192 events:

| First pass | node-ms per event, steady |
|---|---|
| 16 x 16 | 29.35 |
| 16 x 16, slab walk for neutrons | **26.04**, 26.18 |
| 16 x 8, slab walk for neutrons | 30.28 |

"Calorimeter EM" means e-, e+ and gamma that enter one of the four calorimeter regions, or are born in one
(`--em-stop=calo`, actions `G5EmBankStackAction` and `G5EmBankStepAction` of `bench/plugin`). EM transport in the
tracker stays on the host. The limit is `G5TimeCutAction` of the neutron study (main now has `G5WindowStepAction` for it):
tracks with t - r/c above 25 ns stop, and such particles are left out of the bank.

## 2. What is in the bank

Per event, with the limit, from a sample of 192 events (41,140 particles per event):

| | Particles | Energy |
|---|---|---|
| entering a calorimeter region | 2,032 (5%) | 442 GeV (54%) |
| born inside | 39,108 (95%) | 374 GeV (46%) |
| of which from decays | 1.7% of all | 38% of all |
| of which from hadronic inelastic scattering and capture | 77% of all | 5% of all |

A bank of entering particles alone would miss 46% of the energy. More than half of the particles are below 1 MeV and
carry 1% of the energy. The mean over the whole bank of 1,024 events is 42,157 particles, or 3.4 MB.
Without the limit the bank holds 75,659 particles per event.

## 3. Second pass on one GPU node

`G5EmBankSourceAction` puts the bank particles of one or more physics events into a Geant4 event. Celeritas 0.7.1 on
VecGeom 2.2.1 transports them without magnetic field (the ODD calorimeters lie outside the field volume). One node
has 4 A100 and 64 cores. Hits are returned to the DD4hep sensitive detectors unless stated. Geant4 on this node is the
image's build. The profile-guided one was not tried here.

| Processes x threads | Physics events per Geant4 event | Events | node-ms, steady | node-ms, longest loop | Host CPU-s per event |
|---|---|---|---|---|---|
| 4 x 8 | 1 | 256 | 56.1 | 65.5 | 1.6 |
| 8 x 8 | 1 | 256 | **48.5** | 54.9 | 2.8 |
| 16 x 8 | 1 | 256 | 40.3 | 56.1 | 4.6 |
| 8 x 4 | 8 | 1,024 | 49.0 | 52.9 | 1.4 |
| 4 x 4 | 8 | 1,024 | 86.8 | 94.1 | 1.3 |
| 4 x 2 | 32 | 1,024 | 167.1 | 168.5 | 1.3 |
| 4 x 4, no hits returned | 8 | 1,024 | 32.0 | 33.1 | 0.5 |
| 8 x 8, all events (job 62939174) | 1 | 1,024 | **49.0** | 54.5 | 3.0 |
| the same with the device time limit and the photonuclear hand-back | 1 | 1,024 | 59.8 | 64.8 | 3.7 |

The steady rate leaves out the first event of each thread and the idle tail. The longest loop includes both. The 8 x 8
row with 256 events has four events per thread. The run of all 1,024 events confirms it. The
16 x 8 row has two events per thread and we do not use it.

### Where the time goes

Job 62943697 ran the second pass again with a clock on every step iteration, on 64 to 512 events per layout. The layout
with one event per batch, 8 x 8, gives:

| 8 x 8, one event per batch | node-ms per event, steady |
|---|---|
| with hits | 46.3, 46.3 |
| hits copied to the host and dropped there | 43.6 |
| no hits | 39.6, 39.7 |

So the hits cost 6.7 in this layout: 4.0 to select and copy them, 2.7 to process them on the host. The rest is transport, the start
of the batches and other work of the event loop.

Much of the transport time goes to iterations that carry few tracks. Iterations with fewer than 10,000 tracks take 38% of
the time for 6% of the steps (`fac_62943697/fac.txt`). With one stream per GPU and large batches an iteration costs
about 1 ms plus 9 ns per track. Larger batches help when no hits return:

| Events per batch, 4 processes x 1 thread, no hits | Event loop, steady | Step iterations only |
|---|---|---|
| 1 | 151.9 | 142 |
| 8 | 49.4 | 40.3 |
| 32 | 38.9 | 28.4 |
| very large, from the cost per track | | about 21 |

The loop also holds the start of the batch, 7.7 to 9.4 node-ms on one host thread. With hits the cost grows with the batch. The 4 x 4 rows of the first
table differ by 54.8 for that reason: few host threads process the hits of many events.

An event takes 9.3 million steps on the device. 6.2 million are photon steps, and 5.2 million of those only cross a boundary. With
8 events per batch the kernels take 164 ms of one GPU per event:

| Kernel | ms of one GPU per event |
|---|---|
| charged-particle step | 38.6 |
| photon step | 34.2 |
| boundary crossing | 29.3 |
| start of tracks | 16.5 |
| pre-step | 10.6 |
| secondaries | 10.2 |
| interactions and cuts | 24.7 |

| Other changes, 8 events per batch, no hits | node-ms per event, steady |
|---|---|
| reference | 49.4 |
| tracks sorted by particle type | 58.2 |
| tracks sorted by action | 56.3 |
| no multiple scattering, a bound and not an option | 41.4 |

Several processes per GPU under MPS gave no result. All processes ran into the time limit of 240 s without an event loop.

A slab walk for photons on the device would replace 4.5 of the 9.3 million steps. By share of steps, 53 ms of one GPU belong to them, or
13 node-ms in this layout. That figure leaves out the cost of the walk and any change in the number of iterations. No such walk exists yet.

The Geant4 twin of this pass, the same particles on a CPU node with the image's build, takes 16.7 CPU-s per event.

## 4. Total, both node types counted

| | CPU node | GPU node | Sum, node-ms per event |
|---|---|---|---|
| Geant4 alone, 25 ns limit | 151.0 | | 151.0 |
| two passes, first pass at 16 x 8 | 35.3 | 48.5 | 83.8 |
| two passes, limit of 25.5 ns in both, first pass at 16 x 16 with the slab walk | 26.0 | 48.1 | **74.1** |

The figures are steady event-loop rates. The next section adds what they leave out.

Doing both at once on the GPU node gave much higher figures, in runs that also differ in other ways. These runs restrict Celeritas to the calorimeter regions in the 8 x 8
layout, without a time limit and on the image's Geant4:

| Run | node-ms per event | Wall time of the slowest process |
|---|---|---|
| VecGeom 1.2.11 | 258 | 382 s |
| VecGeom 2.2.1 | 253 | 120 s |
| offloaded tracks killed | 220 | 100 s |

Most of that time is host work. VecGeom 2.2.1 mainly shortens start-up. The two versions agree in their hits within
errors, except for the muon barrel count at -11.9 (3.6)%.

## 5. What the sum leaves out

This table is the state of 2026-12-09, before cells were summed on the device. Section B replaces it.

| Item | node-ms per event | Basis |
|---|---|---|
| first pass, event loop, with the bank written | 26.0 | measured at 16 x 16 with the slab walk |
| first pass, start and exit | 2.0 | 33 s per process, spread over 1,024 events per process |
| second pass, event loop to the last event | 55.1 | measured on 256 events with the device limit. Includes reading the bank, returning hits, writing EDM4hep. 1,024 events without the limit gave 54.5 |
| second pass, start-up | 6.4 | 52 s per process, spread over 1,024 events per process. The run itself had 128 |
| sorting the bank | below 0.1 | 2 CPU-s per 1,024 events, if packed on a node. 5.5 if the node does nothing else |
| merge of the two outputs | 2.0 | 0.26 CPU-s per event, if packed on 128 cores. The window and the truth cut that follow apply to both routes |
| **sum** | **92** | projection from separate jobs |
| tracker and muon steps track by track, optional | 18 | 66.5 against 48.0 in separate jobs, both with splines. Cause open |
| photonuclear hand-back, optional | 11 | 58.7 and 59.8 with it. Its signals at 15 MeV were twice those of Geant4 (section 7) |

| Topic | What was measured |
|---|---|
| GPU utilisation | 94 to 95% in the samples above zero, 51 to 56% over the whole run. The difference is mostly start-up |
| Events per bank | one physics event per Geant4 event, because a batch mixes the hits of its events |
| Time limit | 25.5 ns in all rows of the sum. The runs of sections 1 to 3 used 25.0 ns in the first pass and, unless stated, no limit in the second |
| Idle tail | the first-pass figure is its steady rate. Including start and tail, the pools of 512 events per process gave 30.5 and 30.9 for the first pass and 115.1 for Geant4 alone |
| Waiting for the bank | not included. The two passes ran in separate jobs |

Geant4 alone with the slab walk ran at 108.8 node-ms steady on 8,192 events in job 62943452. The 141.6 is the long run without
the walk and with 8 threads per process (job 62936784).

## 6. The ECal cell deficit

The first page found 3 to 4% fewer ECal cells than Geant4. The table compares single photons and electrons of 10 GeV
in the ECal barrel with the Geant4 run named in the row. Each setting has 800 showers, the first and last rows 400.

| Setting, cells above zero energy | Photons | Electrons |
|---|---|---|
| as on the first page, against stock Geant4 | -7.9% | -8.9% |
| Urban multiple scattering at all energies, both sides | -2.1% | -2.1% |
| the same, against Geant4 without photonuclear processes | -1.3% | -1.5% |
| two Geant4 seeds, for scale | +0.5% | -0.4% |

Errors are 0.4 to 0.6%. The main cause is our configuration. Geant4 scatters e- and e+ above 100 MeV with
WentzelVI and single Coulomb scattering. In this setup Celeritas 0.7.1 builds only the Urban model, which Geant4 hands
it up to 100 MeV, and we told the plugin to ignore Coulomb scattering. That leaves charged particles above 100 MeV
without any scattering. The shower core is then too narrow, with 11 to 13% more energy close to the axis (5 mm). With
`/process/msc/EnergyLimit 10 TeV` the Urban model covers all energies on both sides. Geant4 itself moves by -0.3 to
-0.4 (0.1)% in ECal cells under that change on the bank of section 7, which a gate has to judge separately. We varied the step limit and the
lateral displacement on both sides, and the rest of the deficit stays.

What is left was tested with photons of 10 GeV, one process switched off on both sides (job 62939801, 4,800 showers,
Urban at all energies, no photonuclear processes):

| Both sides without | Energy | Cells above zero energy | Energy deposits |
|---|---|---|---|
| nothing | -0.79 (0.10)% | -1.02 (0.17)% | -1.23 (0.13)% |
| Rayleigh scattering | -0.52 (0.10)% | -0.94 (0.17)% | -1.11 (0.13)% |
| positron annihilation | -0.80 (0.10)% | -0.89 (0.18)% | -0.90 (0.14)% |
| multiple scattering | +0.12 (0.07)% | -1.63 (0.26)% | +0.04 (0.21)% |

Two effects remain. The energy difference needs multiple scattering. The cell difference also exists without it, and then depends on the photon energy (job 62940104):

| Photon energy, no multiple scattering | Cells |
|---|---|
| 30 MeV | +0.56 (0.12)% |
| 300 MeV | -0.19 (0.21)% |
| 1 GeV | -0.51 (0.22)% |
| 3 GeV | -1.59 (0.29)% |

The cause is open. We tested one candidate, the interpolation of the physics tables. Geant4 reads its tables of 7 points
per decade with splines, and Celeritas reads the same points linearly by default. With splines in Celeritas the cells
hardly move (job 62941406):

| Photons of 10 GeV | Cells, linear | Cells, spline |
|---|---|---|
| all processes | -1.02 (0.17)% | -0.99 (0.17)% |
| no multiple scattering | -1.63 (0.26)% | -1.44 (0.26)% |

With photons of 3 GeV, splines and no multiple scattering, two more processes were changed on both sides (job 62943489):

| Both sides without | Cells |
|---|---|
| LPM suppression | -0.86 (0.29)% |
| Compton scattering | -0.31 (0.31)% |

These errors are too large to name a cause. The run without the photoelectric effect gave no output.

## 7. Output of the second pass against Geant4

Same 256 bank events, Urban at all energies on both sides, differences to one Geant4 run, paired bootstrap errors. The
last column takes Geant4 without photonuclear processes as the reference.

| Quantity | Second Geant4 seed | Geant4 without photonuclear | Celeritas | Celeritas, other reference |
|---|---|---|---|---|
| ECal barrel energy | -0.22 (0.10)% | +0.07 (0.10)% | -0.27 (0.10)% | -0.33 (0.09)% |
| ECal barrel cells | -0.19 (0.08)% | -0.40 (0.09)% | -0.97 (0.09)% | -0.57 (0.09)% |
| ECal endcap energy | +0.13 (0.10)% | +0.26 (0.11)% | -0.58 (0.11)% | -0.83 (0.10)% |
| ECal endcap cells | +0.07 (0.09)% | -0.36 (0.09)% | -1.06 (0.09)% | -0.70 (0.09)% |
| HCal barrel cells | -0.19 (0.42)% | -6.56 (0.38)% | -7.36 (0.38)% | -0.86 (0.37)% |
| HCal endcap cells | +0.10 (0.37)% | -5.14 (0.33)% | -5.92 (0.33)% | -0.82 (0.18)% |

This table has no readout window. Switching off the photonuclear processes in Geant4 gives 87 to 89% of the HCal cell difference. A difference of 0.3
to 0.9% remains in all calorimeters with no cause found. Against Geant4 with its stock scattering the ECal cells are
1.2 and 1.4% low. The HCal barrel energy is 2.1 (0.6)% low. In the endcap it is 0.8 (0.3)% low.

Inside the 25 ns window the HCal difference is much smaller. The next table compares
128 events of jobs 62939045 and 62939174. The reference is Geant4 with photonuclear processes and the time limit.

| Cells, within 25 ns | Celeritas | Celeritas with device limit and photonuclear hand-back |
|---|---|---|
| ECal barrel | -0.78 (0.14)% | -0.82 (0.13)% |
| ECal endcap | -0.96 (0.14)% | -1.16 (0.13)% |
| HCal barrel | -0.40 (0.50)% | -0.61 (0.48)% |
| HCal endcap | -0.72 (0.28)% | -0.66 (0.29)% |

Our reading is that most photonuclear hits in the HCal come from neutrons after the window. The hand-back lets the device
sample the interaction and Geant4 make the products. In these runs it lowered the ECal energy by a further
0.5 to 0.6%, which is too much. With photons of 15 MeV its photonuclear signals are twice those of Geant4:

| Photons of 15 MeV, per event | Geant4 | Celeritas with the hand-back |
|---|---|---|
| ECal barrel energy after 25 ns | 1.40 (0.06) MeV | 2.85 (0.10) MeV |
| HCal barrel cells | 0.74 (0.11) | 1.67 (0.17) |

We trace this to the cross section of tungsten. `G4GammaNuclearXS` of Geant4 11.3 does not use its data file for tungsten and
takes the CHIPS parametrisation. Celeritas 0.7.1 reads the file. Our first correction failed in jobs 62943489 and 62943560. The
data file of hydrogen starts at energy zero, and the correction built a logarithmic grid from it. The script has a fix that was not
built or tested. The hand-back is on hold: it costs 11 node-ms, and the cell counts inside the window did not resolve a change.

The bank particles also leave hits outside the calorimeters, and these differ much more:

| Quantity | Celeritas against Geant4 |
|---|---|
| long strip hits, barrel and endcap | +163%, +199% |
| short strip hits, barrel and endcap | +71%, +90% |
| short strip energy, barrel and endcap | -28%, -34% |
| pixel endcap hits | -56% |
| muon endcap hits | +40% |
| particles in the truth record | -82% |

These are hits of the second pass only. The share of them in a full event was not worked out. The physics gate tests
0.1% after the later stages. With these differences the output is not qualified, and that test was not run.

## 8. The merge of the two outputs

`bench/merge/merge_passes` adds the second-pass contributions to the first-pass cells by cell ID, appends the tracker
hits and keeps the truth record of the first pass. The truth cut that follows keeps particles with hits, so later counts depend on the hits of both passes. Each bank record carries the index of its truth owner, and hits of the
second pass point to that owner. The readout window and the truth cut follow as for a normal file.

Test: the same 256 golden events in one Geant4 pass, and split in two Geant4 passes and merged (job 62940067). Three of the
four merges failed in the job because of a wrong event offset in the job script. They were repeated on a login node.

| Quantity | Second seed against reference | Merged against reference |
|---|---|---|
| ECal barrel cells | -0.70 (0.64)% | +0.08 (0.57)% |
| ECal endcap cells | -1.17 (0.88)% | -1.94 (0.85)% |
| HCal barrel cells | +0.47 (1.42)% | -1.58 (1.30)% |
| HCal endcap cells | +0.59 (0.81)% | +1.55 (0.83)% |
| pixel hits, barrel and endcap | -1.25 (0.94), -1.21 (1.19)% | -1.16 (0.85), -2.26 (1.16)% |
| particles in the truth record | +0.17 (0.93)% | -9.81 (0.78)% |

All hit counts and energies agree within 2.3 standard errors. The truth record has 211 fewer particles per
event. The loss is in electrons, mostly below 10 MeV and made inside the tracker. We attribute them to photons that leave the
calorimeters backwards. Their hits are kept and point to the particle that entered the calorimeter. The gate has to
show whether that matters. The sample cannot show shifts below about 1%.

The first pass gives a different bank when it is repeated with the same seed and 8 threads (10,551,245 and 10,565,289
particles for these events). Both passes of one sample therefore have to use the same bank file. With the seeding of every event used since
then, two jobs gave byte-identical banks for runs 1000 and 1002.

### Celeritas in the second pass

The same first pass and the same bank, merged with a second pass by Celeritas (job 62941406, time limit on the device, no
hand-back). The reference is the merged Geant4 output above, so the two samples share the first pass. Errors are paired.

| Quantity, whole events | Energy | Cells or hits |
|---|---|---|
| ECal barrel | -0.06 (0.07)% | -0.45 (0.06)% |
| ECal endcap | -0.38 (0.11)% | -0.60 (0.07)% |
| HCal barrel | -0.10 (0.19)% | -0.36 (0.17)% |
| HCal endcap | -0.13 (0.13)% | -0.38 (0.10)% |
| pixel barrel | +0.03 (0.02)% | +0.10 (0.04)% |
| pixel endcap | -0.30 (0.07)% | -0.33 (0.06)% |
| short strips, barrel and endcap | -0.23 (0.11)%, -2.62 (0.26)% | +4.0 (0.3)%, +11.3 (0.8)% |
| long strips, barrel and endcap | +0.84 (0.26)%, +0.26 (0.36)% | +24.0 (1.0)%, +41.4 (1.6)% |
| muon endcap | +0.79 (1.29)% | +33.5 (2.0)% |

The strip and muon hit counts differ much more than their energies. The DD4hep tracker action closes a hit when a step of
another track arrives, and steps from the device arrive mixed. Job 62943560 kept the steps of the tracker and muon detectors on the
host and delivered them track by track. Same events, splines on the device:

| Quantity, whole events | Energy | Cells or hits |
|---|---|---|
| ECal barrel | -0.16 (0.06)% | -0.33 (0.06)% |
| ECal endcap | -0.41 (0.09)% | -0.52 (0.07)% |
| HCal barrel | -0.02 (0.20)% | -0.37 (0.15)% |
| HCal endcap | -0.34 (0.12)% | -0.45 (0.10)% |
| pixel barrel and endcap | -0.01 (0.02)%, -0.29 (0.07)% | -0.02 (0.03)%, -0.34 (0.06)% |
| short strips, barrel and endcap | -0.23 (0.11)%, -2.51 (0.26)% | -0.22 (0.12)%, -2.47 (0.25)% |
| long strips, barrel and endcap | +0.69 (0.24)%, +0.52 (0.37)% | +0.89 (0.29)%, +0.69 (0.38)% |
| muon barrel and endcap | -1.4 (2.3)%, +0.2 (1.4)% | -13.2 (2.4)%, -1.3 (1.3)% |

The large excesses in the strips and the muon endcap are gone from the mean counts. The short strips of the endcap and the muon barrel
still differ in this run. The cause for the strips is given in section C. This run took 66.5 node-ms per event. The run with splines and mixed steps took 48.0 in the same
layout (job 62941406). Whether the order of delivery costs the difference was not tested.

## 9. What breaks, and what is open

| Topic | State |
|---|---|
| Photonuclear and electronuclear interactions | Missing on the GPU. They do not explain the calorimeter deficit (section A). |
| Tracker and muon hits | The field explains the missing hits in the strips (section C). Short strips of the endcaps stay 0.2 to 0.3% high. |
| Truth | Joined. The split stores 45% fewer particles, see section A. |
| More than one physics event per Geant4 event | Cells and hits now carry their event and owner. Batches of 32 events are the standard. |
| Seeding | We did not test whether the output of an event depends on the events around it on the device. |
| Time limit | The second pass stops late particles only in runs marked with the device limit or with 25.5 ns in both passes. |
| Order of hits | Free within a collection ([decision 0008](../decisions/0008-hit-order.md)). |
| Standalone `celer-sim` | It stops with a memory fault on this geometry, on host and device, for our bank and for events that the plugin transports. We did not find the cause and used the plugin instead. |
| Disk | 1 billion events would be 3.4 PB of bank. At 26.0 node-ms per event a CPU node produces about 130 MB/s of bank on average. A heterogeneous Slurm job that streams the bank from CPU nodes to GPU nodes, about 1 to 2, would avoid the disk. Not tried. |

Cost of the GPU track so far: about 23 node-hours.

## Reproduce

```bash
git -C <work folder>/src/celeritas apply stack/patches/celeritas-0.7.1-two-passes.patch   # contains celeritas-0.7.1-ddg4-truth.patch
stack/run_in_image.sh env G5_WP5=<work folder> stack/build_celeritas_vecgeom2.sh   # VecGeom v2.2.1 in src/VecGeom2
stack/run_in_image.sh bench/plugin/build.sh <plugin dir>
# first pass, bench.py throughput with these steering arguments:
#   --retarded-time=25 --em-stop=calo --em-bank --em-retarded-time=25
python3 bench/gpu/sort_bank.py <pool dir> all.bank 64      # 64 events per worker
# second pass as in the gate: results/gpu-two-pass-2026-12-09/jobs/split_node.sh. Earlier runs, with G5_RUN_ENV="G5_CELER_NO_FIELD=1 G5_CELER_GDML=0":
#   ddsim_golden.py --em-source all.bank --gun geantino --celeritas --celer-field-map <map>
#                   --ui '/process/msc/EnergyLimit 10 TeV'
python3 bench/gpu/two_rate.py 1 <layout dir> 8 32          # 8 processes, 32 Geant4 events each
python3 bench/celeritas/compare_sums.py <Geant4 pool> <Celeritas pool> --by-worker
```

The job scripts as run, with the paths of our work folder, are in `results/gpu-two-pass-2026-12-09/jobs`, next to the
results, one directory per job.
