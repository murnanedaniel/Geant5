# Two passes: calorimeter showers on GPUs, everything else on CPU nodes

Work package 5, 2026-12-09. Follow-up of [GPU transport: first measurements](gpu_transport.md). Question: what does a
golden event cost if a CPU node transports everything but the electromagnetic showers in the calorimeters, and a GPU
node transports those showers afterwards from a file?

Short answer: about 92 node-ms per event is our projection with start-up and the merge of the outputs included, against
about 111 for Geant4 alone. All rows of the table stop tracks at a retarded time of 25.5 ns, except where stated. The output of
the second pass is not qualified.

| Route | node-ms per event | |
|---|---|---|
| two passes, event loops only | 74.1 | 26.0 on the CPU node, 48.1 on the GPU node |
| the same, tracker and muon steps delivered track by track | 92.5 | 26.0 and 66.5. The physics of section 8 comes from this GPU run |
| two passes with start-up and merge, first variant | 92 | projection from separate jobs to 1,024 events per process (section 5) |
| Geant4 alone, slab walk, 16 threads per process | 108.8 | steady part, job 62943452. Pools of work package 10 gave 116.2 |
| the same with start-up | 111 | the same projection |
| Geant4 alone, 8 threads per process, no walk | 141.6 | long run |

The slab walk leaves the Geant4 output bit-identical. Both routes use it here. The first version of this page gave a gain
of 1.8 times. It compared event loops alone with a slower Geant4.

State of the physics: the gate of the project (0.1% after the later stages) was not run. On merged whole events, with the first pass
in common, the ECal endcap energy is 0.41 (0.09)% below that of Geant4 in both passes. The cells are low in all calorimeters (section 8).
Shifts of this size before the later stages are the reason for concern.

The merge of the two outputs works. For Geant4 split in two, the hit quantities agree with unsplit Geant4 within 2.3 standard errors on
256 events. The truth record has 9.8 (0.8)% fewer particles. There is no ledger row, because the second pass has no run with 1,024
events per process.

A correction: earlier text here let the hits look like the difference between 48.5 and 32.0 node-ms. Those two runs also
differ in the size of the batch. In the 8 x 8 layout with one event per batch the hits cost 6.7 node-ms (section 3).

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
tracker stays on the host. The limit is `G5TimeCutAction` of the neutron study (branch `wp6/neutrons`, not merged):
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
particles for these events). Both passes of one sample therefore have to use the same bank file.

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
still differ, with no cause found. This run took 66.5 node-ms per event. The run with splines and mixed steps took 48.0 in the same
layout (job 62941406). Whether the order of delivery costs the difference was not tested.

## 9. What breaks, and what is open

| Topic | State |
|---|---|
| Photonuclear interactions | Without the hand-back they are missing. In the cell counts inside the window no change was resolved with 128 events, see section 7. Electronuclear interactions are not handed back. |
| Tracker and muon hits | Particles that leave the calorimeters meet no field in this pass, which can explain missing energy in the strips. Not separated by a test. Delivery track by track removes most of the extra hits (section 8). |
| Truth | Joined, with the difference of section 8. |
| More than one physics event per Geant4 event | The hits of the batch are merged, so those rows are timing only. |
| Seeding | We did not test whether the output of an event depends on the events around it on the device. |
| Time limit | The second pass stops late particles only in runs marked with the device limit or with 25.5 ns in both passes. |
| Order of hits | Free within a collection ([decision 0008](../decisions/0008-hit-order.md)). |
| Standalone `celer-sim` | It stops with a memory fault on this geometry, on host and device, for our bank and for events that the plugin transports. We did not find the cause and used the plugin instead. |
| Disk | 1 billion events would be 3.4 PB of bank. At 26.0 node-ms per event a CPU node produces about 130 MB/s of bank on average. A heterogeneous Slurm job that streams the bank from CPU nodes to GPU nodes, about 1 to 2, would avoid the disk. Not tried. |

Next step: sum the calorimeter cells on the device and return finished cells, with 32 events per batch. We continue
with the GPU route only if that runs at 35 node-ms per event or less with hits, on 256 events or more, and with the cells of the host path.
The target is open: step iterations and batch starts of the run without hits already sum to 36.1, so the start of the batches has to overlap
with the transport.

Cost: 7.3 node-hours for the GPU track, up to job 62943697.

## Reproduce

```bash
git -C <work folder>/src/celeritas apply stack/patches/celeritas-0.7.1-ddg4-truth.patch
stack/run_in_image.sh env G5_WP5=<work folder> stack/build_celeritas_vecgeom2.sh   # VecGeom v2.2.1 in src/VecGeom2
stack/run_in_image.sh bench/plugin/build.sh <plugin dir>
# first pass, bench.py throughput with these steering arguments:
#   --retarded-time=25 --em-stop=calo --em-bank --em-retarded-time=25
python3 bench/gpu/sort_bank.py <pool dir> all.bank 64      # 64 events per worker
# second pass, with G5_RUN_ENV="G5_CELER_NO_FIELD=1 G5_CELER_GDML=0":
#   ddsim_golden.py --em-source all.bank --gun geantino --celeritas --celer-field-map <map>
#                   --ui '/process/msc/EnergyLimit 10 TeV'
python3 bench/gpu/two_rate.py 1 <layout dir> 8 32          # 8 processes, 32 Geant4 events each
python3 bench/celeritas/compare_sums.py <Geant4 pool> <Celeritas pool> --by-worker
```

The job scripts as run, with the paths of our work folder, are in `results/gpu-two-pass-2026-12-09/jobs`, next to the
results, one directory per job. The limit of section 1 needs
`G5TimeCutAction` from `wp6/neutrons`.
