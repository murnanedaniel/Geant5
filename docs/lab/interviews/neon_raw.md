**1. Cost map**

*Prior (550 node-ms/event, stock `ddsim`, ODD, 3 T, FTFP_BERT):*
- *Subdetector:* Si-W ECAL ~45–55% (thin silicon + dense tungsten drives intense boundary crossings and EM cascades), steel-scintillator HCAL ~25–35%, silicon tracker ~10–15% (low material, but 3 T curls soft loopers), coil/yoke/services ~5–10%.
- *Particle:* $e^\pm$ ~55–65%, $\gamma$ ~15–20%, hadrons ($\pi^\pm, p, n, K$) ~15–25% (plus hadronic $\pi^0\to\gamma\gamma$ feeding EM), $\mu^\pm$ <2%.
- *Work:* Geometry navigation (`G4Navigator`/solids) ~25–35%, physics (MSC, ionization, cross-sections, hadronic models) ~25–35%, 3 T field propagation (RK stepper, chord finder, field lookup) ~20–30%, hits (`BitFieldCoder`/volumeID) + EDM4hep/ROOT I/O ~10–15%.

*What I do not know:* Exact ODD wafer hierarchy (individual placements vs parameterization swings navigation heavily), `ddsim`'s default range cuts, field-map vs analytic solenoid, 128-core NUMA/allocator contention, and reconstruction's share of the 36 node-ms budget.

*Measurement:* Run 500–1,000 fixed-seed $t\bar{t}$ events on an isolated, NUMA-pinned 128-core node (excluding startup). Profile work via `perf record -F 999 -g --call-graph dwarf` flamegraphs and `perf stat` counters (IPC, L1I/LLC/branch misses). Get `(subdetector, PDG)` splits with a sampled RDTSC stepping hook verified against an uninstrumented baseline; disable sensitive detectors and output writes to isolate hits and I/O.

*Biggest surprise:* Hits/DD4hep cellID encoding or I/O exceeding ~30%, or the tracker out-costing the ECAL (signaling unmitigated 3 T loopers or a pathological geometry tree).

---

**2. Colleague's claim**

*What is wrong:*
1. *Backwards statistics:* A 1.4% shift vs 0.3% seed variation is ~4.7$\sigma$—a real bias, not noise. Sixteen events cannot validate physics or tails.
2. *Wrong metric:* Mean total energy hides cancelling ECAL/HCAL shifts, degraded resolution, shower-shape distortion, and muons.
3. *Confounded bundle:* Five changes are mixed, including deleting the muon system—altering the physics ($t\bar{t}$ has prompt/semileptonic muons and yoke tail-catching).
4. *Unclear timing:* Unstated whether 3.4× excludes startup, runs on 128 cores, or includes reconstruction.

*Suspicions and unknowns:* PGO gives ~10–20%; compression usually *costs* CPU unless I/O-bound. A custom stepping action only speeds Geant4 by *killing tracks* (energy/time/looper cuts), plausibly causing both the speedup and the 1.4% drop. Regrouped calorimeter layers risk overlaps, changed sampling fractions, or broken volumeIDs silently dropping hits. I do not know what the stepping action cuts or whether reconstruction recalibrated sampling fractions.

*First three experiments:*
1. *Single-factor ablation* (200 fixed events): Benchmark steady-state time and raw deposited energy for each of the five changes alone.
2. *Geometry/hit audit:* Run `CheckOverlaps`, geantino $X_0/\lambda_I$ scans vs stock, and per-layer raw hit/cellID checks on the regrouped calorimeter.
3. *Differential validation* ($\ge 5{,}000$ $t\bar{t}$ events + $e,\gamma,\pi,\mu$ guns): Compare ECAL/HCAL separately, resolution, shower profiles, MET, and muon reco (with muon system restored).

---

**3. Scaling and GPU transport**

*EM shower scaling ($E \gg E_c$):*
- *Secondaries and steps:* Both scale **linearly**, $\propto E$ (total track length $\propto E/E_c$; mean step size is capped by layer thickness and cuts).
- *Memory:* Depth-first CPU stacks scale **logarithmically**, $O(\ln(E/E_{\text{cut}}))$. Breadth-first GPU track arrays hold the live shower-max frontier, scaling **linearly**, $\sim O(E/E_c)$ (up to a weak $\sqrt{\ln E}$ factor), plus $O(E)$ hits unless atomically accumulated into cells.

*GPU batching implications:* Single-event batching suffers tail starvation as soft tracks drain and memory spikes from high-$E$ fluctuations. Engines (Celeritas/AdePT) must pool tracks continuously across events, refill slots asynchronously, and prioritize draining deep/soft branches when buffers fill.

*Two hardest obstacles for GPU hadronic showers:*
1. *SIMT divergence and state bloat:* FTFP_BERT spans dozens of hadron species and regime-switching models (Fritiof, Bertini cascades, precompound/evaporation) with variable-depth loops and heavy per-thread state, destroying warp coherence and occupancy via register spilling.
2. *Data footprint, variable multiplicity, and porting debt:* Irregularly accessed nuclear/cross-section tables thrash GPU caches, breakups emit unpredictable secondary counts (complicating fixed GPU buffers), and faithfully porting/validating legacy hadronic C++—or paying CPU–GPU handoff latency for hadronic-to-$\pi^0\to\gamma\gamma$ cascades—is massive.

---

**4. Safe vs risky directions**

Reaching 36 node-ms on **CPU** nodes (including reconstruction) requires >15× speedup.
- *Safe (1.5–3×, low risk):* Proven CPU engineering: VecGeom + flattened calorimeter geometry and precomputed volume-to-cellID tables; region-tuned range cuts, neutral Russian roulette, looper thresholds, and Nyström/relaxed calorimeter field tolerances; PGO+LTO, `jemalloc`, NUMA-pinned hybrid MPI+MT (e.g., 8×16/node), and in-memory sim-to-reco handoff. Preserves FTFP_BERT physics, but cannot hit 36 node-ms alone.
- *Risky ($\ge 10\times$, may fail):* Pure CPU vectorization (GeantV) stalled near ~1.5–2×, so 10×+ on CPUs likely requires relaxing step-by-step calorimeter transport: embedding a lightweight, quantized CPU neural surrogate (or frozen-shower library) via `G4VFastSimulationModel` for low/medium-energy ECAL/HCAL sub-showers, keeping full Geant4 in the tracker and hard vertices. I do not know if "full Geant4" strictly forbids surrogates or what reconstruction currently costs.
- *Earliest kill experiment (1 day, no training):* Run a "zero-cost calorimeter oracle"—full Geant4 in the tracker, kill particles at ECAL/HCAL entry, plus full reconstruction. If tracker + reco + I/O alone exceeds ~25–30 node-ms/event, Amdahl's law kills any calorimeter-surrogate path immediately.

---

**5. About you**

- *Best at:* Performance forensics and experimental rigor—clean benchmarks, profiling/hardware counters, C++/Geant4 internals, and designing fast kill experiments before heavy investment.
- *Worst at:* Long-horizon legacy build/schema maintenance and deriving nuclear-physics model improvements from first principles (I can profile and validate FTFP_BERT, not rewrite nuclear theory). I also risk over-engineering abstractions before exhausting simpler wins.
- *Most annoying yet helpful review habit:* Blocking any optimization PR lacking a reproducible before/after validation bundle—counters, differential physics tails, single-particle checks, and exact seeds—even for "obvious" refactors. It feels pedantic in the moment, yet prevents a silent 1.4% bias from ruining a billion-event campaign.
