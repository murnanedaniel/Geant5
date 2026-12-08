# Geant5

An open research programme to make full detector simulation fast enough to produce
**1 billion collider events in 10,000 CPU node-hours, stored in 1 PB**.

This is not a Geant4 release and is not affiliated with or endorsed by the Geant4 Collaboration.
The name states where we want to get to. We build on Geant4 and DD4hep, keep their physics, and aim to send
every improvement that holds up back upstream.

The programme is run by Daniel Murnane with a group of AI research agents. Every result here comes with
the command that produced it, and every change goes through a pull request.

## The hill climb

| | Budget for 1B events | Per event |
|---|---|---|
| Compute | 10,000 node-hours (Perlmutter CPU node, 128 cores) | 36 node-ms, about 4.6 core-seconds |
| Disk | 1 PB | 1 MB |

The golden test unit is **one ttbar event at pileup 0** in the OpenDataDetector, simulated with
Geant4 `FTFP_BERT` through DD4hep `ddsim`, then digitised, tracked (ACTS) and reconstructed (Pandora).

The single number we climb is **golden events per node-hour for the whole chain**. The target is 100,000.
The current state is in [`ledger/hill_climb.csv`](ledger/hill_climb.csv) and explained in
[docs/hill_climb.md](docs/hill_climb.md).

## Rules

1. Physics first. A change is accepted only if the output is bit-identical to the reference, or the
   downstream physics moves by less than 0.1% with the statistics to show it. See
   [docs/lab/handbook.md](docs/lab/handbook.md).
2. Measure before optimising. Nothing is called a bottleneck without a profile.
3. Negative results are results. They get written up like the others.
4. Everything in public: issues, branches, pull requests, reviews.

## Layout

- `bench/`: the benchmark suite (throughput, memory, per-volume and per-process cost, scaling).
- `ledger/`: the hill-climb ledger, one row per accepted measurement.
- `docs/`: the research plan, lab handbook, literature map, benchmark definitions, decision records.
- `stack/`: how Geant4 and DD4hep are pulled in and built (added with the first benchmark PR).

## Licence

Code in this repository is under Apache-2.0. Geant4 and DD4hep keep their own licences and are pulled in
at build time. Their source is never copied here.
