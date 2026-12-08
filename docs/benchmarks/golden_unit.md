# The golden unit

One ttbar event at pileup 0, 14 TeV, in the OpenDataDetector, `FTFP_BERT`, 3 T solenoid field.

- Generator input: a fixed, checksummed HepMC3 file of ttbar events, so Geant4 is measured apart from generation.
- Reference build: Geant4 and DD4hep as shipped in the pinned software image, no changes.
- Reference configuration: the `ddsim` steering used for ColliderML production.

## What the benchmark suite reports for every run

1. Throughput: events per node-hour on a full node, and CPU seconds per event on one thread.
2. Memory: peak resident set per worker and per node.
3. Cost map: steps and time by subdetector volume, particle type and physics process.
4. Scaling: time against number of primaries, secondaries, steps and hits; thread scaling from 1 to 256.
5. Output: bytes per event by collection.
6. The physics gate: bit identity against the reference if claimed, else the equivalence report.

## Test battery beyond the golden unit

Single particles (electron, photon, charged pion, neutron, muon at fixed energies) to isolate physics lists and
volumes; pileup 200 ttbar for memory and scaling; a geometry-only navigation benchmark with geantinos.
