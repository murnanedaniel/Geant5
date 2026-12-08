# Free-calorimeter floor (issue 1)

With the calorimeters killed, Geant4 costs **13.6 node-ms** per golden event (outer, long run; stock is 258), and
this measured bound has a ledger row. With digitisation and tracking measured on the same kind of events and the
imported costs of Pandora and table writing, the derived floor is about 120.5 node-ms of node time after generation,
and about 25 node-ms of CPU work. The budget is 36 node-ms. The derived floor is above 25, so Gate 2 selects its
third branch: no transport work can reach the goal alone, and chain engineering (WP3) leads until the floor is under
10. Measured on 2026-12-08, Slurm job 62879736 (three CPU nodes, interactive). The result files record commits
7acdc91 and 6668bff; after the rebase onto `main` the same changes are 5f42009 and b7a2ff6. Result files: [`results/free-calo-2026-12-08/62879736/`](https://github.com/murnanedaniel/Geant5/tree/main/results/free-calo-2026-12-08/62879736).

This is a bound, outside the physics gate by construction. It gives what the rest of the chain costs if the
calorimeters cost nothing, and it is the floor for every approach that only makes the calorimeter cheaper (GPU
showers, shower libraries, surrogates).

## The two floors

Derived, not measured. This table is a sum of components, two measured here and two imported from another study under another timing
convention. No chain was run end to end, so it has no ledger row. Both columns count the same stages. They are kept apart because they are improved by different work: the first is
what a node is charged today, the second is what is left if every core were busy all the time.

| Stage | Measured node time (node-ms per event) | CPU work (node-ms per event) | Source |
|---|---|---|---|
| Geant4, calorimeters killed | 13.61 | 10.78 | measured: long run, 16 x 8 threads, 1,024 events per worker; CPU is total process CPU, 1.380 core-s per event |
| Digitisation and ACTS tracking (v23), on the same kind of events | 11.24 | 2.98 | measured: 16 runs x 1,024 killed events, all 16 completed, 16 threads each |
| Pandora particle flow | 46.97 | 7.35 | imported: v23 rehearsal, stock events, 481 s per wave of 10,240 events |
| Reco tables and packaging | 48.65 | 3.85 | imported: v23 rehearsal, stock events; tables 36.13, packaging 12.52 |
| **Floor after generation, derived** | **120.5** | **24.96** | |
| Budget | 36 | 36 | |

Generation (411 node-ms, [generation](generation.md)) is not in either floor.

Gate 2 in [the strategy](../plan/strategy.md) reads the derived floor: 120.5 node-ms is above 25, the third branch.
The CPU-work floor is 24.96, on the boundary between the second and third branches. With the
event-loop CPU of Geant4 (1.344 core-s per event, 10.5 node-ms) in place of the total it is 24.7. Even with a node
that is fully used, the rest of the chain would leave about 11 node-ms for the whole calorimeter simulation. Of the
CPU floor, Pandora and the tables (11.2) are imported figures measured on stock events.

## How the calorimeters were killed

A stepping action, `G5KillCaloAction` in `bench/plugin`, attached first in the stepping sequence with
`--kill-calo` (in `stack/ddsim_golden.py` and in every `bench/bench.py` command). Not a region-based kill. At the
end of every step that ends on a geometry boundary, it looks up the daughter of the world that the step enters.
If its name contains `ECal` or `HCal` (in the ODD these are `ECalBarrel`, the two `ECalEndcap`, `HCalBarrel` and the
two `HCalEndcap`), the track is stopped (`fStopAndKill`). The step that reaches the boundary is simulated in full
and belongs to the volume it started in. A track whose first step starts inside an envelope is stopped as well.
Muons are stopped like everything else. Everything outside the envelopes (beam pipe, tracker and its supports,
solenoid, muon system, the world volume between them) is the reference configuration, unchanged.

The action counts the tracks it stopped and the boundary crossings into muon-system volumes, by volume and
particle.

A track born inside an envelope would take one step there before the action stops it. The only way to be born
there is as a secondary of the boundary step itself, placed on the far side. The cost map records every step by volume,
and in its 256 events no step lies in an ECal or HCal volume. The hit collections are a weaker check, because a
step in a passive absorber or with no deposit makes no hit. For the record, the ECal and HCal collections of the
1,024 kept killed events have no cells (`n_cells:ECal` and `n_cells:HCal` at -100% in `equivalence_stock_vs_killcalo.md`).

## Geant4 with the calorimeters killed

| Run | Job | Events | Outer events per node-hour | Outer node-ms | In-loop events per node-hour | In-loop node-ms | CPU-s per event | Start-up and exit (s) | Peak RSS node (GiB) | Output MB per event |
|---|---|---|---|---|---|---|---|---|---|---|
| long run, seed 3001 (ledger row) | 62879736 | 16,384 | 264,605 | 13.6 | 326,620 | 11.0 | 1.344 | 35 | 29.9 | 0.35 |
| long run, seed 4001 | 62879736 | 16,384 | 263,633 | 13.7 | 329,706 | 10.9 | 1.336 | 35 | 30.0 | 0.35 |
| long run, seed 5001, outputs kept | 62879736 | 16,384 | 261,081 | 13.8 | 329,314 | 10.9 | 1.343 | 35 | 30.0 | 0.35 |
| stock long run ([baseline](baseline.md)) | 62876519 | 16,384 | 13,963 | 258 | 14,379 | 250 | 31.0 | 36 | 90.7 | 6.33 |

One thread on an idle node: 1.05 CPU-s per event (32 events), against 23.9 for stock. Killing the calorimeters
makes Geant4 19 times cheaper in outer node time and 23 times cheaper in CPU per event. Start-up and exit are 35 s
per process either way, so they are 16% of the outer time now, against 1% for stock.

## What remains, by volume and particle

Cost map: 256 events, 16 one-thread workers, profiler slow-down 1.033. CPU is stepping time per event on one
thread. The stock column is the cost map of the baseline (128 events, job 62875347). Outside stepping there is
3.6% of the event.

| Subdetector | Share of stepping time | CPU ms per event | Stock CPU ms per event | Steps per event | Stock steps per event |
|---|---|---|---|---|---|
| ShortStrips | 40.7% | 533 | 1,164 | 85,845 | 207,878 |
| Pixels | 22.2% | 290 | 366 | 42,473 | 53,000 |
| LongStrips | 18.2% | 238 | 1,043 | 44,753 | 242,728 |
| World (the gaps between subdetectors) | 14.0% | 183 | 561 | 34,760 | 131,538 |
| Solenoid | 2.8% | 37 | 152 | 10,414 | 51,355 |
| MuonSpectrometerEndCap | 1.0% | 13 | 298 | 4,957 | 174,507 |
| PST | 0.6% | 7 | 11 | 1,733 | 2,946 |
| BeamPipe | 0.5% | 7 | 9 | 1,738 | 2,419 |
| MuonSpectrometerBarrel | 0.0% | 0 | 64 | 186 | 43,480 |
| **All** | | **1,308** | **27,045** | **226,860** | **14,889,305** |

| Particle | Share of stepping time | CPU ms per event | Stock CPU ms per event | Steps per event | Stock steps per event |
|---|---|---|---|---|---|
| e- | 52.0% | 680 | 9,329 | 81,721 | 2,889,984 |
| gamma | 16.4% | 215 | 6,718 | 79,525 | 6,922,808 |
| pi+- | 14.7% | 192 | 743 | 26,280 | 85,015 |
| e+ | 5.5% | 72 | 1,949 | 9,508 | 593,417 |
| proton | 3.4% | 45 | 427 | 7,808 | 73,815 |
| neutron | 2.3% | 30 | 7,125 | 8,593 | 4,046,665 |
| mu+- | 1.8% | 23 | 46 | 2,801 | 7,897 |
| kaon | 1.6% | 21 | 131 | 3,518 | 9,375 |

By process, ionisation of electrons (`eIoni`, 37%) and boundary-limited steps (45%) hold most of the time. In the
strips an electron step costs about 10 µs on average. A step limited by `eIoni` costs 12 to 13 µs. These are delta rays and conversion electrons in silicon.

### Tracks stopped at the envelopes

2,287 tracks and 1,498 GeV of kinetic energy per event are stopped. The largest groups:

| Stopped at | Particle | Tracks per event | Kinetic energy per event (GeV) |
|---|---|---|---|
| ECalBarrel | gamma | 963 | 116 |
| ECalEndcap | gamma | 547 | 151 |
| HCalEndcap | gamma | 157 | 40 |
| ECalBarrel | neutron | 107 | 16 |
| ECalBarrel | e- | 88 | 31 |
| ECalEndcap | pi+- | 56 | 278 |
| ECalBarrel | e+ | 54 | 29 |
| ECalBarrel | pi+- | 54 | 192 |

### What reaches the muon system

The action records 2,525 boundary crossings per event into muon-system volumes, with 524 GeV of kinetic energy.
Each crossing is counted, so a track that crosses an internal boundary of the muon system is counted again. Almost
all of them are into the endcaps.

| Entered | Particle | Boundary crossings per event | Kinetic energy per event (GeV) |
|---|---|---|---|
| MuonSpectrometerEndCap | gamma | 1,690 | 145 |
| MuonSpectrometerEndCap | e- | 301 | 30 |
| MuonSpectrometerEndCap | e+ | 135 | 30 |
| MuonSpectrometerEndCap | pi+- | 109 | 222 |
| MuonSpectrometerEndCap | neutron | 78 | 13 |
| MuonSpectrometerEndCap | mu+- | 20 | 7 |
| MuonSpectrometerBarrel | gamma | 105 | 0.3 |
| MuonSpectrometerBarrel | neutron | 13 | 0.2 |
| MuonSpectrometerBarrel | mu+- | 0.38 | 0.03 |

Our reading, which we have not checked by tracing tracks (issue #18): the endcap entries are forward particles that pass the HCal endcap
through the world volume at small radius, and the barrel entries are low-energy photons and neutrons from the gaps
between the calorimeter envelopes. The muon system holds 1.0% of the stepping time that remains. Nothing reaches
it through a calorimeter.

## The tracker without calorimeter albedo

Killing the calorimeters also removes everything they send back into the tracker. The table covers the tracker
volumes (pixels, both strip systems, PST, beam pipe), from the two cost maps.

| Particle | Stock steps per event | Killed steps per event | Stock CPU ms per event | Killed CPU ms per event |
|---|---|---|---|---|
| e- | 73,654 | 54,237 | 797 | 535 |
| gamma | 228,054 | 69,722 | 791 | 192 |
| neutron | 153,575 | 7,837 | 610 | 25 |
| pi+- | 21,586 | 21,094 | 176 | 166 |
| e+ | 8,411 | 7,237 | 83 | 60 |
| proton | 8,170 | 6,046 | 52 | 38 |
| mu+- | 2,833 | 2,475 | 24 | 21 |
| kaon | 2,899 | 2,943 | 19 | 18 |
| **All** | **508,971** | **176,543** | **2,593** | **1,075** |

About 59% of the stock tracker stepping time is absent when the calorimeters are absent, and most of it is neutrons
and photons. The 59% is a difference between two runs and has no ancestry attribution: we did not record which
tracks descend from a calorimeter. Particles from the vertex change less:

| Particle | Change in tracker steps | Change in tracker CPU |
|---|---|---|
| pi+- | -2.3% | -5.8% |
| kaon | +1.5% | -3.9% |
| mu+- | -12.6% | -11.3% |

The physics gate fails, as expected for a bound run with the calorimeter backscatter removed. This run is
not a physics candidate. Tracker hits fall by 15.1% and the energy deposited in the tracker by 15.7%.
The same golden events were run stock and killed, with one seed, and compared with
`equivalence.py --paired`; the full report is `equivalence_stock_vs_killcalo.md`.

| Collection | Stock hits per event | Change with the calorimeters killed |
|---|---|---|
| all tracker hits | 4,244 | -15.1% |
| long strips, barrel | 635 | -28.3% |
| long strips, endcaps | 606 | -34.5% |
| short strips, barrel | 979 | -9.9% |
| short strips, endcaps | 725 | -19.8% |
| pixels, barrel | 813 | -0.7% |
| pixels, endcaps | 486 | -1.5% |

The bound is optimistic for ACTS too. With the calorimeters killed the truth record has 77.5% fewer MCParticles,
so the particle writing in digitisation is cheaper than in a real event (next section). Tracks also go around the
envelopes into the solenoid (2.8% of the remaining stepping time) and the muon endcaps (1.0%); those are simulated
in full and are in the floor.

So this floor is optimistic in one more way. A calorimeter shortcut whose tracker hits have to match the reference
must also produce the albedo. In stock, the volumes outside the calorimeters take 3,668 ms of stepping per event.
With the calorimeters killed they take 1,308 ms. Scaled by that ratio, Geant4 would be near 30 node-ms in the loop.
This is an estimate from the two cost maps and we did not measure it.

## Digitisation and tracking

`scripts/simulation/digi_and_reco.py` of ColliderML-Production at commit 8e27d4c (the code of the v23 PU0 extension
rehearsal, job 62767125), in its image `localhost/colliderml/sw:pr-8-vtxlinks-20261121b`, with the rehearsal's v23
digitisation configuration (`bench/chain/v23_digitization_config.yaml`: provenance block removed, nothing that
changes the physics). One run per Geant4 worker, 16 runs per node with 16 threads each, as in the rehearsal. There are three pools.
The killed pool for the floor has 16 runs of 1,024 events, and all 16 completed. The killed comparison pool has 16
runs of 64 events, and 15 completed. The stock pool has 16 runs of 64 events, and all 16 completed. Stock tracking
was not run at 1,024 events per run.
`bench/chain/digi_reco_v23.sh` drives it. "Outer" runs from the first container start to the last exit; "in
process" leaves out the start of the containers; CPU is user plus system time of every run.

| Input | Events | Outer node-ms | In process node-ms | CPU node-ms | Thread-s in ACTS per event | Peak RSS per run (GiB) | Output MB per event |
|---|---|---|---|---|---|---|---|
| killed, 16 x 1,024 (the floor) | 16,384 | 11.2 | 5.3 | 3.0 | 0.83 | 5.1 | 1.49 |
| killed, 16 x 64 (15 runs completed) | 960 | 117.5 | 17.6 | 3.95 | 0.74 | 2.3 | 1.68 |
| stock, 16 x 64, the same 15 runs | 960 | | 53.7 | 9.51 | | 6.0 | |
| stock, 16 x 64, all 16 runs | 1,024 | 145.2 | 50.2 | 9.48 | 5.85 | 6.0 | 8.73 |
| stock, v23 rehearsal, 16 x 1,280 (imported) | 20,480 | 69 | | 8.4 | | 11 | |

In every pool the containers take about 90 s to start on a node. In the long pool that is 5.5 of the 11.2 node-ms.
In the 64-event pools it dominates, so those two are compared on the in-process and CPU columns. In the killed
64-event pool, run 8 did not start: its container failed at start-up (`pasta failed with exit code 1`), before
`digi_and_reco.py` ran. On the 15 runs both pools completed, the same events cost 2.4 times more CPU with the
calorimeters simulated. Stock tracking here has 64 events per worker only. In the stock pool most of the ACTS thread time
is `RootParticleWriter`, 4.9 thread-s per event. It writes every truth particle, and with the calorimeters there
are 4.4 times more of them. On the killed events the two largest items
are the Arrow converters of measurements and simulated hits (0.22 thread-s each per event). A calorimeter shortcut
that keeps the full truth record would pay the stock figure; one that does not would pay about the killed figure.

## Pandora and table writing

Imported from the v23 rehearsal (job 62767125, its plan in ColliderML-Production, section 4.1), on stock events.
They are not measured on killed events: without calorimeter hits Pandora would have nothing to do, and a cheaper
calorimeter still has to give it hits.

| Stage | Packing | Wall per wave | Events per wave | node-ms per event | CPU per unit | CPU node-ms per event |
|---|---|---|---|---|---|---|
| Pandora | 8 runs per node | 481 s | 10,240 | 47.0 | 1,205 s per run of 1,280 | 7.4 |
| Reco tables with truth tables | 16 runs per node | 740 s | 20,480 | 36.1 | 400 s per run | 2.4 |
| Packaging | 21 chunks per node | 263 s | 21,000 | 12.5 | 180 s per chunk of 1,000 | 1.4 |

## Commands

```bash
source bench/jobs/env_perlmutter.sh          # with G5_WORK etc. for the site
salloc -A m4958 -C cpu -q interactive -N 3 -t 03:30:00 --exclusive --no-shell
# one role per node: longrun, repeat, costmap, samples, longkeep
srun --jobid=<job> -N1 -n1 -c 256 --cpu-bind=none -w <node> --overlap \
    bash bench/jobs/free_calo_role.sh <role> <result dir>
# digitisation and tracking of a pool (G5_CML_REPO, G5_CML_IMAGE, G5_CML_SETUP, G5_CML_MOUNTS set)
srun ... bash bench/chain/digi_reco_v23.sh <pool dir> <work dir> <events per run> <result json>
python3 bench/free_calo_report.py --costmap costmap_killcalo.json \
    --stock-costmap results/baseline-2026-12-08/62875347/costmap.json --plugins plugin_costmap/prof*.json --out t.json
```

## What was not checked

- Pandora and table writing on these events; both are imported, from stock events and another timing convention.
- Where the muon-system crossings come from, and how many distinct tracks they are (issue #18).
- The albedo share by ancestry. The 59% is a difference between two runs.
- Digitisation and tracking on stock events at production run length; the stock pool has 64 events per run.
- Whether the 90 s container start is paid once per node in production; it was paid once per pool here.
- Two roles record a dirty tree (`repeat`: 7acdc91-dirty, `longkeep`: 6668bff-dirty). The only changes were the
  then-uncommitted `bench/chain/` scripts, `mkdocs.yml` and the CI file; the Geant4 code they ran is that of 7acdc91.
