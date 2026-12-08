# The golden unit

One ttbar event at pileup 0, 14 TeV, in the OpenDataDetector, `FTFP_BERT`, 3 T solenoid field.

- Generator input: a fixed, checksummed HepMC3 file of ttbar events, so Geant4 is measured apart from generation.
  It is `ttbar_pu0_1024.hepmc3` (1,024 events, release asset `golden-input-v1`, CC-BY-4.0, SHA-256
  `a38a3e5cf80fc775f837b22826379060157b190761fe3449703dd83198a310bf`); `stack/fetch_golden_input.sh` downloads and
  verifies it.
- Reference build: Geant4 and DD4hep as shipped in the pinned software image, no changes
  ([the software stack](../stack/index.md)).
- Reference configuration: the `ddsim` steering used for ColliderML production, `stack/ddsim_golden.py`.

The suite that measures it is described in [suite.md](suite.md). The measured baseline is in
[baseline.md](baseline.md), and the cost of generating the input in [generation.md](generation.md).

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
