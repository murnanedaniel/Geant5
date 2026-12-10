# Two passes: calorimeter showers on GPUs, everything else on CPU nodes

Work package 5, 2026-12-09. Follow-up of [GPU transport: first measurements](gpu_transport.md). Question: what does a
golden event cost if a CPU node transports everything but the electromagnetic showers in the calorimeters, and a GPU
node transports those showers afterwards from a file?

Short answer: 83.8 node-ms per event as the sum of two screens, 35.3 on the CPU node and 48.5 on the GPU node, with
hits returned to DD4hep. Geant4 alone on the CPU node takes 151.0 under the same time limit
([decision 0010](../decisions/0010-readout-window.md)). Without the limit it takes 192.5. The two routes do not yet
make the same event. The second pass has no photonuclear interactions and no field, and it does not apply the time
limit again. On the same showers the ECal has 1.0% fewer cells than Geant4 and the HCal 6 to 7% fewer. The merge of
the two outputs is not written, and the stages after Geant4 were not run on them. No ledger row: no run has 1,024
events per worker.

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

The steady rate leaves out the first event of each thread and the idle tail. The longest loop includes both. The 8 x 8
row has four events per thread, so its steady figure is uncertain by about the gap between the two columns. The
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

The sum is 1.8 times below Geant4 with the limit (1.7 times with the longest loop of the second pass). It is a ratio of
two screens with different physics in the calorimeters, and sorting, moving and merging the bank are not in it. The GPU pass had to stay under 115.7 node-ms to win. With
generation and the stages after Geant4 (49.6 and 39.4) the chain is projected near 173 node-ms. It would be near 240 with
the limit alone. The target is 36.

Doing both at once on the GPU node gave much higher figures, in runs that also differ in other ways. These runs restrict Celeritas to the calorimeter regions in the 8 x 8
layout, without a time limit and on the image's Geant4:

| Run | node-ms per event | Wall time of the slowest process |
|---|---|---|
| VecGeom 1.2.11 | 258 | 382 s |
| VecGeom 2.2.1 | 253 | 120 s |
| offloaded tracks killed | 220 | 100 s |

Most of that time is host work. VecGeom 2.2.1 mainly shortens start-up. The two versions agree in their hits within
errors, except for the muon barrel count at -11.9 (3.6)%.

## 5. The ECal cell deficit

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
-0.4 (0.1)% in ECal cells under that change on the bank of section 6, which a gate has to judge separately. We varied the step limit and the
lateral displacement on both sides, and the rest of the deficit stays.

## 6. Output of the second pass against Geant4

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

Switching off the photonuclear processes in Geant4 gives 87 to 89% of the HCal cell difference. A difference of 0.3
to 0.9% remains in all calorimeters with no cause found. Against Geant4 with its stock scattering the ECal cells are
1.2 and 1.4% low. The HCal barrel energy is 2.1 (0.6)% low. In the endcap it is 0.8 (0.3)% low.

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

## 7. What breaks, and what is open

| Topic | State |
|---|---|
| Photonuclear interactions | Missing on the device. The gamma-nuclear process of Celeritas 0.7.1 only selects the interaction and leaves the final state to Geant4 ("onload" in its source). A second pass would need that hand-back, and its neutrons need host transport. |
| Tracker and muon hits | Particles that leave the calorimeters meet no field in this pass, which can explain missing energy in the strips. The DD4hep tracker action closes a hit when a step of another track arrives, and steps from the device arrive mixed, which can explain extra hits. Neither was separated by a test. |
| Truth | Track id 1,000,000,000 + k of the second pass is the k-th bank record of that event, and the record keeps the ids of the first pass. The join through the DD4hep truth record was not written or tested. |
| More than one physics event per Geant4 event | The hits of the batch are merged, so those rows are timing only. |
| Seeding | We did not test whether the output of an event depends on the events around it on the device. |
| Time limit | The second pass starts from particles inside the limit and does not stop them when they pass it. The Geant4 control does. |
| Order of hits | Free within a collection ([decision 0008](../decisions/0008-hit-order.md)). |
| Standalone `celer-sim` | It stops with a memory fault on this geometry, on host and device, for our bank and for events that the plugin transports. We did not find the cause and used the plugin instead. |
| Disk | 1 billion events would be 3.4 PB of bank. A CPU node writes about 95 MB/s. A heterogeneous Slurm job that streams the bank from CPU nodes to GPU nodes, about 3 to 4, would avoid the disk. Not tried. |

The next gains are on the host side of the second pass: sum the cells on the device and return one value per cell,
and run the pass on the profile-guided Geant4.

Cost: 1.9 node-hours for the jobs of this page, 3.9 for the GPU track so far.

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
