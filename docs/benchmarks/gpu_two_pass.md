# Two passes: calorimeter showers on GPUs, everything else on CPU nodes

Work package 5, 2026-12-09. Follow-up of [GPU transport: first measurements](gpu_transport.md). Question: what does a
golden event cost if a CPU node transports everything but the electromagnetic showers in the calorimeters, and a GPU
node transports those showers afterwards from a file?

Short answer: about 100 node-ms per event is our estimate with start-up and the merge of the outputs included. The event
loops alone sum to 84.3.

| Route | node-ms per event | |
|---|---|---|
| two passes, event loops only | 84.3 | 35.3 on the CPU node, 49.0 on the GPU node |
| two passes with start-up, idle tails and merge | 100 | estimate from separate jobs (section 5) |
| Geant4 alone, time limit, 8 threads per process | 141.6 | long run |
| Geant4 alone, time limit, 16 threads per process | 131.5 | steady part, work package 10 |
| the same with the slab walk | 116.2 | steady part, work package 10 |

The slab walk of work package 10 leaves the Geant4 output bit-identical. Against it the two passes save about 14%, or
somewhat more because 116.2 leaves out start-up. The first pass does not use the walk yet. The first version of this page gave a gain of 1.8 times. It compared event
loops alone with a slower Geant4.

The merge of the two outputs works. Geant4 split in two agrees with unsplit Geant4 on 256 events, within errors of
0.6 to 3% for most hit quantities (section 8). With Celeritas in the second pass, whole events have 0.4 to 0.6% fewer
calorimeter cells than with Geant4 in the second pass. The stages after Geant4 and the physics gate were not run. There
is no ledger row, because the second pass has no run with 1,024 events per process.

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

- The largest batches ran with few host threads. The GPUs then wait, and the sampled utilisation drops to 20 to 30%.
  Batch size and layout changed together, so their effects are not separated.
- Returning no hits cuts the host time from 1.3 to 0.5 CPU-s per event, measured in one layout.
- Without hits the sampled utilisation is near 100% and the rate is 32 node-ms per event. That is 128 ms of
  allocated GPU per event, and it still includes the replay of the bank on the host.
- The charged-particle step takes 23% of the kernel time and the photon step 21%. Boundary crossing adds 18%.

The Geant4 twin of this pass, the same particles on a CPU node with the image's build, takes 16.7 CPU-s per event.

## 4. Total, both node types counted

| | CPU node | GPU node | Sum, node-ms per event |
|---|---|---|---|
| Geant4 alone, 25 ns limit | 151.0 | | 151.0 |
| two passes, measured (8 x 8) | 35.3 | 48.5 | **83.8** |
| two passes, with the run that returns no hits | 35.3 | 32.0 | 67.3 |

The two figures of a row are steady event-loop rates from screens with different physics in the calorimeters. The next
section adds what they leave out.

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
| first pass, event loop, with the bank written | 35.3 | measured. Writing is about 0.8 of it |
| first pass, start and exit | 1.6 | 33 s per process, spread over 1,024 events per process |
| second pass, event loop to the last event | 54.5 | measured on 1,024 events. Includes reading the bank, returning hits, writing EDM4hep |
| second pass, start-up | 6.4 | 52 s per process, spread over 1,024 events per process. The run itself had 128 |
| sorting the bank | below 0.1 | 2 CPU-s per 1,024 events, if packed on a node. 5.5 if the node does nothing else |
| merge of the two outputs | 2.0 | 0.26 CPU-s per event, if packed on 128 cores. The window and the truth cut that follow apply to both routes |
| **sum** | **100** | estimate from separate jobs |
| device time limit | 0 | 48.1 with it and 49.0 without, in separate jobs |
| photonuclear hand-back, optional | 11 | 58.7 and 59.8 with it. The interaction rate was twice too high in those runs |

| Topic | What was measured |
|---|---|
| GPU utilisation | 94 to 95% in the samples above zero, 51 to 56% over the whole run. The difference is mostly start-up |
| Events per bank | one physics event per Geant4 event, because a batch mixes the hits of its events. The 32.0 without hits does not count as an output |
| Time limit | the first pass used 25.0 ns, the second none. Later runs use 25.5 ns in both, as the CPU-only reference does |
| Waiting for the bank | not included. The two passes ran in separate jobs |

The comparison figure of 141.6 node-ms is Geant4 alone on the full build stack with the time limit (job 62936784). The
two figures with 16 threads are from work package 10 and not yet on its page.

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
takes the CHIPS parametrisation. Celeritas 0.7.1 reads the file. A correction is built and its test is queued.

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
hits and keeps the truth record of the first pass. Each bank record carries the index of its truth owner, and hits of the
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

The strip and muon hit counts are the largest difference. Their energies differ much less, which points to hits that are
split in pieces. The gate tests 0.1%, so this output would not pass.

## 9. What breaks, and what is open

| Topic | State |
|---|---|
| Photonuclear interactions | Without the hand-back they are missing. Inside the window the effect is below the errors of 128 events, see section 7. Electronuclear interactions are not handed back. |
| Tracker and muon hits | Particles that leave the calorimeters meet no field in this pass, which can explain missing energy in the strips. The DD4hep tracker action closes a hit when a step of another track arrives, and steps from the device arrive mixed, which can explain extra hits. Neither was separated by a test. |
| Truth | Joined, with the difference of section 8. |
| More than one physics event per Geant4 event | The hits of the batch are merged, so those rows are timing only. |
| Seeding | We did not test whether the output of an event depends on the events around it on the device. |
| Time limit | The second pass starts from particles inside the limit and does not stop them when they pass it. The Geant4 control does. |
| Order of hits | Free within a collection ([decision 0008](../decisions/0008-hit-order.md)). |
| Standalone `celer-sim` | It stops with a memory fault on this geometry, on host and device, for our bank and for events that the plugin transports. We did not find the cause and used the plugin instead. |
| Disk | 1 billion events would be 3.4 PB of bank. A CPU node writes about 95 MB/s. A heterogeneous Slurm job that streams the bank from CPU nodes to GPU nodes, about 3 to 4, would avoid the disk. Not tried. |

The next gains are on the host side of the second pass: sum the cells on the device and return one value per cell,
and run the pass on the profile-guided Geant4.

Cost: 5.4 node-hours for the GPU track so far.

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
