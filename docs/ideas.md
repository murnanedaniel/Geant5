# Idea register (WP7)

Every candidate speedup we know of has one row here: its source, the gain we expect from our own telemetry, the
tier it would have to pass, and the cheapest decisive test. Decision 0009 sets the scope. No fast, parametrised or
learned calorimeter simulation. GPUs are allowed. A truth record that stops at the calorimeter entry was open for
measurement. It was measured and is not adopted ([decision 0009](decisions/0009-scope-of-shortcuts.md#outcome-for-the-truth-record), 2026-12-10). Research runs are not capped.

| Stage | node-ms per event today |
|---|---|
| Generation | 23.5 |
| Geant4, with the limit on late tracks and the electron drop | 83.6 |
| Stages after Geant4 | 13.5 |
| Chain | 120.6 |
| Budget | 36 |

These are the figures of the [hill climb](hill_climb.md) on 2026-12-11. One percent of Geant4 is 0.84 node-ms, 0.70% of the
chain. Many gains below were estimated on the earlier chain of 285.3 node-ms (stage by stage in the table of the section
"Can any combination reach 36?"). We marked the node-ms figures that rest on it.

## How to read the tables

| Column | Values |
|---|---|
| Tier | *bit*: output bit-identical to stock. *content*: the same hits in another order (decision 0008), or identical up to floating-point rounding, which the gate must then confirm. *gate*: a physics change under the 0.1% gate on paired events (decisions 0003 and 0005). *definition*: a change in what the dataset contains, for the PI to rule on. *gen*: the generation rule of decision 0007. |
| Gain | Our estimate with its arithmetic, as a share of the stage. Gains quoted from other experiments were measured on their detectors. |
| Source | *opened*: we opened the page and found the statement. *summary*: seen in a search summary only; the figure is unverified. *own*: from this project. *Astra*, *Neon*, *Carbon*: proposed by that reviewer in an independent run (see "Method"). |
| Status | *new*, *running* (a track has it), *measured*, *parked*, *rejected*. |

Shares of Geant4 CPU on the stock build, from [telemetry](benchmarks/telemetry.md):

| Particle or activity | Share of Geant4 CPU |
|---|---|
| Electrons | 28.7% |
| Positrons | 6.6% |
| Photons | 21.1% |
| Neutrons | 26% |
| Truth and end-of-event work | 11% |
| Other hadrons | 7% |

Shares are rounded and do not sum to 100%.

Photons and neutrons stepping on boundaries in the two ECals are 27% of stepping time and 55% of steps.

## Sources opened for this page

| Key | Source |
|---|---|
| A | ATLAS, Software and computing for Run 3, [arXiv:2404.06335](https://arxiv.org/abs/2404.06335), section 4.2.1 |
| C | Celeritas profiling and performance optimisations, [arXiv:2503.17608](https://arxiv.org/abs/2503.17608) |
| H | G4HepEm, [arXiv:2611.39772](https://arxiv.org/abs/2611.39772) |
| P | CMS, LTO and PGO, [ACAT 2022 proceedings](https://indico.cern.ch/event/1106990/papers/4991214/files/13107-ACAT_2022_Proceedings.pdf) |
| G1, G3, G4 | Geant4 release notes [11.1](https://geant4.org/download/release-notes/notes-v11.1.0.html), [11.3](https://geant4.org/download/release-notes/notes-v11.3.0.html), [11.4](https://geant4.org/download/release-notes/notes-v11.4.0.html) |
| F | Geant4 Application Developers Guide, [electromagnetic field](https://geant4.web.cern.ch/documentation/dev/bfad_html/ForApplicationDevelopers/Detector/electroMagneticField.html) |
| S | Shift, continuous-energy neutron transport on GPUs, [OSTI 1492181](https://www.osti.gov/biblio/1492181) (abstract) |
| K | Celeritas release history, [0.5](https://celeritas-project.github.io/celeritas/user/release-history/v0.5.html) and [0.7](https://celeritas-project.github.io/celeritas/user/release-history/v0.7.html) |
| D | AdePT status, [CERN contribution 6562947](https://indico.cern.ch/event/1488410/contributions/6562947/) (abstract) |
| T | traccc, [arXiv:2505.22822](https://arxiv.org/abs/2505.22822) |
| M | MadGraph CUDACPP plugin, [arXiv:2507.21039](https://arxiv.org/abs/2507.21039) |

ATLAS full-simulation optimisations for Run 3 and the gain ATLAS reports for ttbar events (source A):

| Optimisation at ATLAS | Reported gain |
|---|---|
| Range cuts for the photon processes | 8% |
| Neutron and photon Russian roulette | about 10% |
| `G4GammaGeneralProcess` | 3% |
| Woodcock tracking in the EM endcap | 17.5% |
| VecGeom for some shapes | 2% to 7% |
| Statically linked Geant4 | 5% to 7% |
| Flatter EM endcap geometry ("Slices") | 5% to 6% |
| Field switched off in the LAr calorimeter for all particles but muons | about 3% |

With frozen showers, which are out of scope here, ATLAS reports 48% less CPU per ttbar event against Run 2.

What the other sources say, in the words we rely on:

- C: in the Geant4 integration each GPU stream simulates one event at a time, and "the number of tracks per stream
  dictates overall performance". Run standalone, "events are mixed in a single track array" and fewer tracks in
  total reach the maximum throughput. Both peak near 2 million GPU threads. In a uniform-field problem, a lower
  limit on field substeps per step gave 35%.
- H: G4HepEm cut ttbar simulation time by 14.1% for CMS Run 3 and 16.3% for ATLAS Run 3. Woodcock tracking of
  photons and the combined multiple-scattering and transportation step are optional.
- P: LTO and PGO together gave up to 10% in the CMS Geant4 simulation, and a profile from one process served others.
- G1: `G4NeutronGeneralProcess` is new in 11.1 and enabled in the QBBC list.
- G3: first full implementation of sub-event parallelism; parallel voxel optimisation with per-volume statistics.
- G4: workers can take the next sub-event before finishing the current one.
- S: event-based algorithms beat history-based ones for continuous-energy neutron transport on GPUs.
- K: Celeritas has neutron elastic scattering (0.5) and neutron capture cross sections with their process (0.7
  series) at prototype level. No neutron inelastic cascade is listed.
- D: AdePT's asynchronous CPU and GPU workflow improved scaling to many CPU threads and can copy every GPU step
  back to the CPU.
- T: for traccc, concurrent events did not raise GPU throughput in the configuration shown.
- M: the CUDACPP plugin accelerates leading-order event generation and does not cover NLO.

Pages on epj-conferences.org and cds.cern.ch refused automated fetches, so the ATLAS throughput paper (CHEP 2024)
and the AdePT proceedings were read only through search summaries and are cited nowhere above.

## Method

1. A sweep of the literature and of code bases by web search, with the sources above opened and checked.
2. Three independent runs by the reviewers Astra, Neon and Carbon. Each got the same brief with our telemetry and
   rules and was asked for 25 ideas with mechanism, gain, tier and a decisive test.
3. A second round: each reviewer got the merged list and was asked which three ideas it would bet on, which are
   wrong, and whether any combination reaches 36.

The briefs and the raw answers are in `Geant5_work/reviews/ideas/`. Reviewer statements marked "from memory" by the
reviewer are unverified here unless a source key is given.

## Register

### Geant4: layout, build and system (no physics change)

| Id | Idea | Source | Expected gain | Tier | Cheapest decisive test | Cost | Status |
|---|---|---|---|---|---|---|---|
| S01 | Fill all 256 hardware threads: 16 x 16, 32 x 8 or 64 x 4 in place of 16 x 8 | own ([baseline](benchmarks/baseline.md): at production run length 14,616 against 13,945 events per node-hour, estimates; tail-free 14%) | 5% to 14% of Geant4, 10 to 27 of the earlier 196 node-ms; Astra expects 5 to 12 | bit | one long run of the profile-guided build at 64 x 4 and 32 x 8 next to 16 x 8 | 3 node-h | measured: 16 x 16 gives 13% more events per node-hour, 22 node-ms on the full stack, bit-identical ([build level](benchmarks/build_level.md)) |
| S02 | Sequential Geant4 build (no multithreading, no thread-local storage), one process per hardware thread | own (TLS model was worth 2%) | 2% to 5% | bit | private memory per process after a large event first: 256 copies leave about 2 GiB each (Astra) | 1 debug node | new |
| S03 | Pin each process to one NUMA domain, memory local | own | 1% to 4% | bit | `numactl` on the 16 x 8 long run | 1 debug node | measured (WP2), at 16 x 16 only: each process pinned to its own cores takes 2.0% and 2.6% less node time in short pools on two nodes, and 2.1% and 1.4% in long pools; memory bound to the NUMA domain as well gives no measurable further gain. Cores only, in the official configuration ([page](benchmarks/thread_waits.md)) |
| S04 | Huge pages for library text | own; general evidence only (summary) | 1% to 4%, if instruction TLB misses are high | bit | `perf stat` for iTLB misses first; then a static or remapped binary | 1 debug node | low priority: 0.68 instruction TLB misses per 1,000 instructions, about 0.8% of cycles ([build level](benchmarks/build_level.md)) |
| S05 | One static executable for Geant4, DD4hep and plugins | A (5 to 7% at ATLAS) | 0% to 3%: LTO without interposition already took most of it | bit | static link of the profile-guided build | 2 days | new |
| S06 | Profile trained with every code path in use (G4HepEm, Celeritas host side, name-order patch) | own (4 points lost when G4HepEm ran on a profile without it) | up to 4% for those variants | bit | retrain, one screen | 1 debug node | done for the options of the official configuration (WP2): 3.5% of the node time, bit-identical ([page](benchmarks/retrained_profile.md)). Other variants need their own training |
| S07 | Clang or AOCC with ThinLTO and PGO | summary (older studies had Clang slower) | -5% to 5% | bit expected, check | one build, identity gate, screen | 1 day | new |
| S08 | Faster allocator beyond TBB (jemalloc, tcmalloc, mimalloc) | own (TBB gave 4%) | 0% to 2% more | content | needs the libraries in the sw recipe | recipe | new |
| S09 | AutoFDO or Propeller on top of PGO | P; own (BOLT added under 1%) | under 1% | bit | none planned | - | rejected by BOLT result |
| S10 | `-march=znver3` | own | none measured | - | - | - | rejected (1.008, 1.017) |
| S11 | Data layout and prefetch in the hot cross-section and navigation tables | own | 1% to 3% | bit | cache-miss profile by function on the profile-guided build | 1 debug node | new |
| S12 | End-of-run tail: one shared event queue for all processes on the node | own (tail visible in short runs) | 1% to 3% at production length | bit | measure idle core time in a long run | analysis | new; the idle tail is measured: threads without an event at the end of the loop take 3.0 node-ms per event with batches of 8 and 0.7 with single events ([page](benchmarks/single_events.md)). No shared queue is built |
| S13 | Longer runs per process so that start-up is amortised | own | measured: 2,048 events per process take 1.6 node-ms less than 1,024 with the build of 89.3 and default batching (8 and 11 events per batch), and 1.2 with single events in one longer pool ([page](benchmarks/single_events.md#2048-events-per-process)) | bit | arithmetic from logs | analysis | measured (WP2), not in the official figure: the stages after Geant4 can't read the file of a process that fails ([page](benchmarks/retrained_profile.md)) |
| S14 | Lighter compression for files that only the next stage reads | own | Geant4 output is 0.9%; more in the later stages (see R06) | bit for content | switch ROOT compression, fingerprint | 1 debug node | new |
| S15 | Geant4 built with `GEANT4_BUILD_VERBOSE_CODE=OFF`, and with `GEANT4_BUILD_STORE_TRAJECTORY=OFF` if DD4hep truth does not use trajectories | Astra (installation guide, unopened by us) | 0.5% to 2%: the verbose build keeps a counter increment and checks in the transportation of 15.3 million steps per event | bit | two builds, paired timing and the identity gate | 1 debug node | new |
| S16 | Pair different stages on the two hardware threads of a core (a Geant4 worker with a generation or table worker) | Astra | unknown; complements S01 | bit | fixed inventory of completed events for the pair against two Geant4 workers | 1 debug node | new |
| S17 | One process per group of eight cores that share a cache (CCD), with the memory of static geometry and cross-section tables on huge pages | Carbon (its TLB figures are from memory, unverified) | 2% to 8%; overlaps S03 and S04 | bit | `perf stat` for data and instruction TLB misses, then one layout run | 1 debug node | new |
| S18 | Hand out single events to the threads (`/run/eventModulo 1`) in place of batches of 8, so that threads end together | own (WP2) | about 2 node-ms at most, from a calculation of the schedule with measured times per event | bit (target) | identity on 1,024 events, then long pools on two nodes | 3 node-h | done, in the official configuration: 1.4 node-ms less on the mean of two nodes, 0 of 2,048 events differ ([page](benchmarks/single_events.md)) |

### Geant4: transport and navigation with the same physics

| Id | Idea | Source | Expected gain | Tier | Cheapest decisive test | Cost | Status |
|---|---|---|---|---|---|---|---|
| X01 | Lean tracking manager for neutrons: same processes, same random-number order, no generic stepping-manager overhead | own; H shows the mechanism for e-, e+ and photons | neutrons are 26%; if a fifth to a third of it is stepping overhead, 5% to 8% | bit (target) | call-graph share of `G4SteppingManager` and touchable handling inside neutron steps; then a prototype on 256 events | 1 debug node, then 1 to 2 weeks | new; walk covers the ECals; the rest is X28 ([page](benchmarks/next_targets.md)) |
| X02 | The same for photons with the stock photon processes | own; H | photons 21%; 4% to 6% | bit (target) | as X01 | with X01 | new; walk covers the ECals; the rest is X28 and X29 ([page](benchmarks/next_targets.md)) |
| X03 | No safety computation for neutral particles at boundaries | own | none at the end point: Astra reads the 11.3.2 transportation source as already skipping that call for neutral particles (source not opened by us). Safety work inside the navigator remains, see X23 | bit | read the source in the image | analysis | likely void |
| X04 | Zero-field manager on volumes that lie wholly outside the field, endcaps checked (field is zero beyond r = 1200 mm) | own, Astra, Carbon; A (3% at ATLAS); F | charged steps in the calorimeters skip the field propagator; 2% to 5% | gate until identical content is shown | attach a null field manager to the calorimeter and muon volumes, screen and gate on 256 events | 1 debug node | measured and not accepted: 13% in a long run, 45 of 66 gate quantities unresolved ([page](benchmarks/field_navigation.md)) |
| X05 | Voxel density (smartless) per ECal volume | own; G3 gives per-volume voxel statistics | 1% to 4% | bit expected | sweep three values on the two ECal envelopes | 1 debug node | new |
| X06 | Flatter ECal volume tree, the same boundaries | A (5 to 6% for the ATLAS endcap) | 2% to 6% | content | count tree depth and relocation cost per step; prototype one module | 1 week | new; bound from the profile: at most 1.9% ([page](benchmarks/field_navigation.md#fewer-volume-levels-in-the-calorimeters)) |
| X07 | Replica or parameterised placement of repeating ECal layers; the slices inside a layer differ and keep their boundaries (Astra) | own | 1% to 3% | content, only if touchables and readout ids are unchanged | one stave as replicas, navigation benchmark | 1 week | new |
| X08 | Simpler solids for the ECal slices where the shape allows | own | 1% to 4% | content | list solid types by step cost from telemetry | analysis | new |
| X09 | VecGeom solids inside Geant4 | A (2 to 7%, CPU dependent) | 1% to 4% | gate (rounding) | Geant4 built with VecGeom solids, screen | 2 days | new |
| X10 | Track stack ordered by particle type | Carbon; summary (an older talk reports 4 to 5% on a CMS test) | 2% to 4% | gate (random-number order changes) | check that the option still exists in 11.3.2, screen | 1 debug node | new |
| X11 | End-of-event and truth bookkeeping: profile the 11% that has no track | own | 2% to 5% | bit | call graph of the non-track time on the profile-guided build | analysis | profiled, no change built: the truth handler at the end of the event takes 1.99% of the event-loop CPU in a profile of 9 December with the null field, which is not in the official configuration ([page](benchmarks/next_targets.md)) |
| X12 | Kill tracks that leave the detector envelope | own | under 2%; Neon expects about zero (one step to the world boundary) | content if no hit can follow | stepping share in the world volume from telemetry | analysis | new; the world volume holds 2.1% of the stepping time in the baseline cost map ([page](benchmarks/baseline_tables.md#cost-by-subdetector)) |
| X13 | Field stepper and accuracy settings in the tracker | F | under 2%: the tracker was 13.6 of the earlier 196 node-ms | gate | screen of two settings | 1 debug node | screened and parked: a helix stepper in the tracker gave CPU ratios of 0.983 and 0.990 and changes the tracker hits. Both timings had a fault in which volumes got the uniform field, and the corrected version is not timed ([page](benchmarks/field_navigation.md#exact-helix-in-the-tracker)) |
| X14 | User step limits: confirm none are set in ECal or tracker volumes | own | unknown, likely none | bit or gate | read the geometry and the run log | analysis | in part: the silicon and scintillator volumes set a maximum step of 5 mm, applied by the step limiter ([page](benchmarks/em_settings.md#what-is-set-today)). The other volumes are not audited |
| X15 | Faster math library for log and exp | own | 1% to 2% | gate (rounding) | function share first | analysis | new; bound 2.6% ([page](benchmarks/next_targets.md)) |
| X16 | Sub-event parallelism to keep cores busy on long events | G3, G4 | small on a packed node | content | none planned | - | parked |
| X17 | Predict the next ECal daughter from the current slice and the ray direction; the stock solid still computes the crossing; Carbon expects under 1.5%, since the voxels along the slice axis already give the next slice by index | Astra | boundary steps of neutrals are 27% of stepping time; a third of that, 3% to 8% | bit (target) | shadow the predictor on stock tracks: hit rate, solid calls avoided, any disagreement | 1 debug node | new |
| X18 | Exact laminate stepping for photons and neutrons: integrate each process's interaction depth through the known slice stack of a module and take one step to the interaction or the module exit. Neutrals lose no energy in flight, so this is the same sampling law with the same random draws and no null collisions | Neon, Astra; own check: Geant4 keeps the remaining interaction lengths across boundary steps | photons and neutrons on ECal boundaries are 27% of stepping time and 55% of steps; removing 60% to 80% of that would give 27 to 36 of the earlier 196 node-ms; Astra budgets 8 to 18 for both species until a replay is done | gate: a hadronic process redraws its interaction depth when its cross section passes through zero, and DD4hep stores the midpoint and length of the depositing step (Astra, sources not opened by us) | shadow mode on recorded neutral tracks in one barrel module: predicted against stock interaction point, process and layer; then a prototype tracking manager on 256 events | 1 debug node, then 2 to 3 weeks | done, in the official configuration: bit-identical on 256 events, 12% less Geant4 CPU on the full stack with the time limit ([page](benchmarks/integrate_out.md)) |
| X19 | Truth reduction as dense arrays indexed by track id, ancestors resolved once per event | Astra | 40% of the 11% truth and end-of-event share, 4.4% | bit (target) | log keep, parent and mark operations of a few events, replay old and new reducers | 1 week | done (WP2), bit-identical: the event loop takes 4.7% to 5.8% less CPU time on the production stack ([page](benchmarks/truth_track_arrays.md)); in two long runs the CPU time is 3.4% and 4.4% lower; in the total since the [stacked run](benchmarks/stacked_total.md); before: three truth functions have 3.4% self time in the loop of the profile-guided build ([page](benchmarks/calo_truth.md)); bound 7.3%, expected 3% to 5%; recommended first ([page](benchmarks/next_targets.md)) |
| X20 | Separate immutable track-start work from per-track state for EM tracks | Astra | conditional: we posit that the 10 points between 56% and 66% come from first-step attribution; they do not isolate reusable set-up; a third of it, 3% | bit (target) | instruction count from track creation to the end of the first step | 1 debug node | new; conditional estimate about 3%, reusable share unmeasured ([page](benchmarks/next_targets.md)) |
| X21 | Dense cell index for calorimeter hit lookup, same insertion order | Astra | about 2%, if lookups are near a million per event | bit (target) | replay the (cell, contribution) stream | 3 days | new; bound 2.4%, all of hit making ([page](benchmarks/next_targets.md)) |
| X22 | Cache deterministic Bertini target set-up across collisions | Astra | a quarter of Bertini's 7%, 1.75% | bit (target) | replay captured Bertini calls, compare final states and random-number state | 1 week | new; bound 0.3% ([page](benchmarks/next_targets.md)) |
| X23 | One-dimensional slab navigator for the slice stacks, plugged into Geant4 navigation: exact distances and safeties for every particle from the layer table, the stock navigator at edges | Carbon | Carbon: 18%, counting neutral Transportation in the calorimeters and the safety calls of electron multiple scattering (11.7% of stepping time is electron scattering in the ECals); we take 8% to 15% | bit (target), else content | compare its distance and safety with the stock navigator on recorded steps of one module, to the last bit | 1 debug node, then 2 weeks | target of about 3.25% (estimate from the samples with outer frames) for e- and e+ in the ECals with X34, the lean loop and the truth arrays (job 62953993, [page](benchmarks/electron_step.md)); shadow test of 10 December failed four of six criteria (job 62957674): stopped in this form; saving guessed at about 1% |
| X24 | No DDG4 stepping-action dispatch on steps in passive volumes, where no action has work to do | Carbon | Carbon: 5.5%, from 14 million passive steps per event at an assumed 200 cycles each; we take 1% to 3% until the share is measured | bit | call-graph share of the stepping-action sequence on the profile-guided build | analysis | new; bound 1.4% ([page](benchmarks/next_targets.md)) |
| X25 | Lean tracking manager for e- and e+ with the stock models and tables, one shared energy-bin lookup per step | Neon | Neon: 5% to 9%; e- and e+ are 35% of stepping time | bit (target) | call-graph share of the generic stepping manager for charged tracks | analysis | measured, stage one (WP10): about 2% of the CPU time in the official configuration; node time unresolved at full length (-0.4% in one pair of long pools, -2.8 ± 0.6% in short pools), 0 of 4,096 events differ ([page](benchmarks/electron_step.md)); in the official configuration since the [stacked run](benchmarks/stacked_total.md) |
| X26 | Dense index from each sensitive placement to its static volume id at run start, and in-window cell sums inside ddsim | Carbon | Carbon: 6 to 9 node-ms over Geant4 and digitisation | bit on digitised cells (target) | call-graph share of the DD4hep volume-manager walk and segmentation per hit | analysis | new; volume id bound 0.5% ([page](benchmarks/next_targets.md)) |
| X27 | Photon cross section kept per material inside one walk; the photoelectric part restored with it | own (WP10) | bound 1.2%; 0.5% to 0.7% | bit (target) | compare every cached value with a fresh one on 16 events | 2 days | new ([page](benchmarks/next_targets.md)) |
| X28 | Slab walk extended to the HCal stacks, and to the muon layers if they are slab stacks | own (WP10) | the HCal walk saved 0.2% of the event-loop CPU time. The muon chambers are drift tubes, so not there | bit, measured | the geometry check of the walk on the HCal stacks, then 256 golden events | 3 days | stopped, below the 1% criterion, option not in main ([page](benchmarks/hcal_walk.md)) |
| X29 | Same result from a faster candidate search in voxel navigation for neutral particles in the tracker | own (WP10) | bound 2.7%; 0.7% to 1.5% ([ranking](benchmarks/what_is_left.md)) | bit (target) | count voxels crossed and solids tested per call, by mother volume | 1 day, then 1 to 2 weeks | open: 0.7% to 1.5% of the event loop in the latest estimate ([page](benchmarks/what_is_left.md)) |
| X30 | CLHEP built with the profile-guided flags of Geant4, engine pointer kept per thread | own (WP10) | bound 5.6% (engine 4.0%, vectors 1.5%); 1% to 2% | bit (target) | rebuild, 256 golden events, paired timing | 2 days | closed: 0.97% (0.15%) in the one-thread screen, under the 1% limit; bit-identical on 256 events ([page](benchmarks/clhep.md)) |
| X31 | Skip hadronic cross sections of e- and e+ where they are zero, with the same random draws | own (WP10) | bound 1.1%; 0.5% to 1% | bit (target) | count calls that return zero | 3 days | part of X25: the lean loop leaves out the nuclear calls of e- and e+ when the track starts below 100 MeV, or once the process itself has returned no interaction below 100 MeV; an unconditional version changed 4 of 256 events and was corrected. No separately measured saving ([page](benchmarks/electron_step.md#the-nuclear-process)) |
| X32 | Bertini particle type from a pointer table instead of a chain of `Definition()` calls | own (WP10) | bound 0.7%; 0.5% | bit (target) | patch, 256 golden events | 1 day | new ([page](benchmarks/next_targets.md)) |
| X33 | Safety computed once per point and shared by Transportation and multiple scattering | own (WP10) | bound 2.3%; under 1% | bit (target) | count calls at an unchanged point | 1 day | new ([page](benchmarks/next_targets.md)) |
| X34 | Field integration in exactly zero field: the Runge-Kutta stepper evaluates the direction once instead of 11 times and makes the same floating-point operations on the position | own (WP10) | bound 12.0% (propagator in the calorimeters and the muon system); field value and stepper are 6.5%; 4% to 5% | bit | stepper against stock on the steps of 16 events, then whole events | 1 debug node | measured (WP10): 8.4 ± 0.4% of the CPU time in the official configuration (short pools, earlier version), 6.6% in one long run on top of X25 (final version), 0 of 4,096 events differ without X25 and 0 of 256 with it ([page](benchmarks/zero_field_steps.md)); in the official configuration since the [stacked run](benchmarks/stacked_total.md) |
| X35 | Constant field in the solenoid: the integration uses the known field value inside the solenoid, with the operations of the stepper unchanged | own (WP10) | measured 1.2% (two nodes: 1.5% and 0.9%) | bit, measured | the comparison of X34 for steps inside the solenoid, 16 events, then whole events | 1 debug node, then 1 week | done, in the official configuration: 1.4% of the node time in two long pools ([page](benchmarks/retrained_profile.md)), 0 of 4,352 events differ ([page](benchmarks/constant_field.md)) |
| X36 | Propagator and intersection locator in zero field without copies of the track state | own (WP10) | bound 3.3%; 1% to 1.5%. The part that an interface reaches is 0.42% and was dropped | bit (target) | source patch in our own build, every result compared with the stock function on 16 events | 1 week | proposed ([page](benchmarks/what_is_left.md)) |
| X37 | Exponentials and logarithms of the scattering angle, and the divisions of the fluctuation loop, two values per instruction with the same operations | own (WP10) | at most 0.6% for the angle, nothing for the loop | bit (target) | replay of recorded calls, every result bit by bit | 1 day, then 1 to 2 weeks | stopped, replay below its 1.0% criterion ([page](benchmarks/short_tests.md)) |

### Geant4: physics-equivalent or physics-changing transport on the CPU

| Id | Idea | Source | Expected gain | Tier | Cheapest decisive test | Cost | Status |
|---|---|---|---|---|---|---|---|
| P01 | Neutron time limit with a readout window for the tracker | own; ATLAS 150 ns precedent ([neutrons](benchmarks/neutrons.md)) | measured on the combined build: 15% at 100 ns, 19% at 50 ns, 21.5% at 35 ns | definition, then gate inside the window | 8-run gates: each limit fails on late tracker hits without a window | done | replaced by P17 (decision 0010) |
| P02 | Native Geant4 Woodcock tracking for photons on `G4GammaGeneralProcess`, stock photon models | Carbon; A (17.5% at ATLAS, command `/process/em/useWoodcockTracking`; not in stock 11.3.2) | photon Transportation in the two ECals is 14.9% of stepping time; 8% to 12% | gate | one screen, then the 8-run gate | 1 debug node | not possible in Geant4 11.3.2: no such code or command; it exists in the ATLAS fork only ([page](benchmarks/calo_steps.md#not-accepted)). The general process alone was 1.002 |
| P03 | G4HepEm for photons only, Woodcock in the ECals | H | measured 0.912 on the profile-guided build | gate | 8-, 24- and 80-run gates | done | not accepted (WP4): at 80 runs (job 62931561) 2 of 66 quantities fail, the simulated hits of two long-strip tracker detectors at about +0.25% ([page](benchmarks/calo_steps.md#hepem_g_wdt-at-80-runs), [lab log](lab/log.md)) |
| P04 | G4HepEm for all EM particles, combined step off, Woodcock | H | measured 0.838 on the profile-guided build | gate | 24-run gate; calo_cells measured at -0.13% (0.04) | done | not accepted (WP4): the 24-run gate fails 3 quantities, calo_energy at +0.22% ([page](benchmarks/calo_steps.md#24-runs)) |
| P05 | Woodcock tracking for neutrons in the ECals | own; method as in H | neutron Transportation in the ECal barrel is 7.3% of stepping time, more with the endcap; 5% to 8% | gate | majorant from the absorber; wrapper process on 256 events | 1 week | stopped: a first version ran on two events, and WP10 treats neutron steps at boundaries in another way ([page](benchmarks/neutrons.md#woodcock-tracking-of-neutrons)) |
| P06 | `G4NeutronGeneralProcess` wired by our own constructor on FTFP_BERT | G1; summary (the CMS constructor reads the flag) | elastic and inelastic are 9.6% of stepping time; 2% to 4% | gate | constructor in the bench plugin, screen | 3 days | measured and not adopted: with the general process the event CPU ratio is 1.042 (standard error of the log ratio 0.004) on the stock build and 1.077 (0.004) on the combined exact build, so no gate ran ([page](benchmarks/neutrons.md#neutron-general-process)) |
| P07 | Range cuts applied to the photon processes | A (8% at ATLAS, `/process/em/applyCuts`) | 3% to 8% | gate | one UI command, screen and 8-run gate | 1 debug node | measured: 14.3% of CPU time, fails the screen on energy (-1.4%) and cells (-3.5%) ([page](benchmarks/em_settings.md)) |
| P08 | Larger range cuts in absorber only | summary (CMS and ATLAS practice) | 5% to 10% | gate | two values, screen and 8-run gate | 1 debug node | measured: 0.9% and 2.6%, below the 3% line ([page](benchmarks/em_settings.md)) |
| P09 | Relaxed multiple-scattering step limit in the HCal absorber | H (option used by CMS and LHCb) | 2% to 5% | gate | one setting per region, screen | 1 debug node | measured: no saving, this limit sets 1% of the electron steps; the arms also replaced the model above 100 MeV ([page](benchmarks/em_settings.md)) |
| P10 | Neutron Russian roulette with weighted deposits | A (about 10% with the photon version) | 5% to 10% | definition: hits carry weights and fluctuations change | not planned without a PI ruling | - | parked |
| P11 | Photon Russian roulette | A | with P10 | definition | as P10 | - | parked |
| P12 | Calorimeter time window for all tracks: stop any track in a calorimeter after the digitisation window | own (window is 10 ns after time of flight, last cell at about 32 ns) | measured: neutrons alone at 35 ns 0.787, neutrons in the calorimeters only at 100 ns 0.856; the first timings of a limit on all tracks are withdrawn, because that action also deleted earlier secondaries | definition (truth contributions), then gate | in the WP6 grid | done | replaced by P17 (decisions 0010 and 0011). A limit of 10.5 ns inside the calorimeters was not built: it loses 0.3% of the tracker and muon deposits inside 25 ns ([page](benchmarks/neutrons.md#one-limit-for-all-tracks)) |
| P13 | Neutron energy threshold | own | measured 0.894 at 10 keV, 0.847 at 100 keV; overlaps P01 | definition, then gate | 8-run gate at 10 keV: fails on late tracker hits without a window | done | replaced by P17 |
| P14 | Truth record that stops at the calorimeter entry, CPU route | decision 0009; own, Carbon (`Geant4FullTruthParticleHandler` keeps every particle above 0.1 GeV) | truth and end-of-event work is 11% of Geant4; and the serial particle writer in tracking writes 7.3 million particles per 1,024 events (see R01) | definition | project stock truth to the new definition offline and run every consumer (Astra); then ddsim with an entrance-ancestor id on calorimeter hits, time Geant4 and the tracking stage | 1 debug node | measured and not adopted: no resolved CPU gain in Geant4, 73% fewer particles and 10% less output. The offline projection and the stages after Geant4 ran on 256 events without a failure. The PI decided on 2026-12-10 not to adopt it for the dataset ([page](benchmarks/calo_truth.md), [decision 0009](decisions/0009-scope-of-shortcuts.md#outcome-for-the-truth-record)) |
| P15 | Celeritas EM on the CPU cores | summary (1.2 times at the ATLAS tile calorimeter) | 0% to 15% | gate | CPU-only Celeritas build, screen | 1 debug node | new |
| P16 | Higher electron tracking cut in absorber | own | 1% to 3% | gate | one value, screen | 1 debug node | measured: no gain with the limit of Geant4; 5.1% when secondary electrons below 0.3 MeV are dropped at creation, 80-run gate: 16 pass, 0 fail, 50 unresolved; fails the rules of the screen on HCal endcap cells, mostly through 0.6% fewer cells below the digitisation threshold; at pileup 200 no quantity above the threshold fails ([page](benchmarks/em_settings.md#result-of-the-gate-run)). The PI accepted this loss and asked to reduce it. Replaced by P19 |
| P17 | Causal pruning in retarded time: tau = t - r/c never decreases along a track or to its descendants, so a track can be stopped once no descendant can reach any readout inside its window | Neon and Carbon, independently; this is the exact form of P01 and P12 | 21% to 27% of Geant4 with windows of 10 ns (calorimeter, as today) and about 25 ns (tracker), 41 to 53 of the earlier 196 node-ms; measured with one limit at 25.5 ns: 22.8% of node time on the full build stack ([readout window](benchmarks/readout_window.md)); the earlier anchor of 0.787 is withdrawn | definition (tracker window), then gate: a stopped branch changes the random-number sequence of its siblings, and, when the idea was written, the muon system had no window (Astra); decision 0010 gives it the 25 ns window | stepping action with the bound, 10,240 paired events, compare hits inside the windows with `window_compare.py` | done | accepted in another form under decision [0011](decisions/0011-late-track-limit.md), in the official configuration: a track stops at the first step past 25.5 ns after which its protected tracker and muon hits are closed, and the readout window is 25 ns. The 80-run gate of the limit alone: 18 pass, 1 fail (truth particles -0.71%, those recorded only for a late hit) and 47 unresolved; with those particles removed from both samples, 19 pass, 0 fail and 47 unresolved. Decision 0011 carries the second outcome over to the rule that finishes open hits and accepts the loss |
| P18 | Merge contiguous passive ECal sub-slices (glue, PCB, air) into one volume of an averaged material; absorber and silicon unchanged | Neon, Carbon | Neon: 10% to 16% by removing a third to a half of ECal boundary crossings; we expect the gate to be the obstacle | gate | slice list per layer from the geometry; one merged variant, 8-run gate | 3 days | new |
| P19 | Stop an electron deep inside an absorber plate once neither it nor any photon it can emit can reach the plate surface | Neon, Carbon | Neon: 4% to 7%; the photon condition makes the safe energy low in tungsten, so expect less | gate | energy and depth spectrum of electron steps in absorber from telemetry | analysis | measured in a simpler form: an electron below 0.3 MeV is dropped at creation if its range is shorter than the distance to the surface of its plate. It saves 3.6% of CPU time and loses at most 0.029% in cells or energy of any calorimeter, mostly from photons that get out, as we think. The final gate of 80 runs has no failure: 18 pass, 48 unresolved, and the layers don't fail either. In force for new productions from 2026-12-11 ([page](benchmarks/em_settings.md#result-of-the-tuning), [decision 0012](decisions/0012-dropped-electrons.md)) |
| P20 | G4HepEm for e- and e+ in the calorimeter regions only, with the multiple-scattering parameters of the stock list, and photons on P02 | Carbon | reviewer estimate, Carbon: 9.5% on top of P02. Our P03 and P04 differ by 7.4 points of baseline time, and neither measures the increment over P02 | gate | after P02 and the G4HepEm gate: one screen | 1 debug node | untested, and blocked as written: it builds on P02, which stock 11.3.2 lacks, and the hand-over to G4HepEm by region did not work in WP4 ([page](benchmarks/calo_steps.md)) |
| P21 | G4HepEm only for e- and e+ above a few MeV in the calorimeters, stock tracking below and in the tracker, photons on P02; aims to remove the electron part of the shift of P04 (-0.20% in Carbon's estimate; -0.13% (0.04) measured in calo_cells at 24 runs) | Carbon | Carbon: 14% to 16% with P02; it attributes -0.09% of the shift to photons and the rest to low-energy electrons at W-Si boundaries, a hypothesis that is not measured | gate | after P02: one screen at two energy thresholds | 1 debug node | untested, and blocked as written: it builds on P02, which stock 11.3.2 lacks ([page](benchmarks/calo_steps.md#not-accepted)) |

### Geant4 with GPUs

| Id | Idea | Source | Expected gain | Tier | Cheapest decisive test | Cost | Status |
|---|---|---|---|---|---|---|---|
| U01 | Deferred EM offload in two passes (all three reviewers arrived at the same split of CPU and GPU nodes): CPU nodes stop and record e-, e+ and photons born in or entering the calorimeters; GPU nodes run Celeritas standalone on the records of thousands of events in one track array; hits merged afterwards | own; C (standalone mixes events and saturates with fewer tracks) | All at the earlier 196 node-ms: CPU pass about 43% of the CPU, about 85 node-ms; EM 110 to 130 node-ms; GPU pass unknown; Geant4 at 95 to 150; Astra's break-even 107 GPU node-ms per event. Then the Geant4 figure was 93.8; the CPU pass was timed on an earlier stack only | gate and definition (truth) | 256 events: record with a stacking action on one CPU debug node, `celer-sim` on one GPU debug node, compare cell sums with the in-process run, time both | 3 days | measured (WP5), stopped: the CPU pass took 30.5 and 30.9 node-ms per event with start-up and tail on an earlier stack, and the GPU event loop 36.2 with field, over its stop rule of 35. The physics gate fails (16 of 66 quantities) ([page](benchmarks/gpu_two_pass.md)) |
| U02 | More tracks per GPU stream in the in-process route: several events in flight per stream, or sub-events | C; G3, G4 | from 266 toward the 132 to 171 bound | gate | occupancy against tracks per stream on ttbar | stopped | stopped with the GPU route (WP5, 10 December); not tested as such ([page](benchmarks/gpu_two_pass.md)) |
| U03 | Celeritas settings: field substep limit, track slots, auto-flush, one process per GPU, MPS; no field on the GPU when only the calorimeters are offloaded (Neon); hits summed per cell on the device (Carbon) | C (35% from the substep limit in one problem) | 10% to 40% of the GPU side | gate | tuning screen | stopped | stopped with the GPU route (WP5, 10 December). Several processes per GPU under MPS gave no result, all ran into the time limit; the two-pass route returns sums per cell from the device ([page](benchmarks/gpu_two_pass.md)) |
| U04 | Offload inside the calorimeter regions only | own | may remove the tracker hit fault; small cost | gate | region mode | stopped | measured in the in-process route: 258 and 253 node-ms per event with two VecGeom versions, most of it host work; stopped with the GPU route ([page](benchmarks/gpu_two_pass.md)) |
| U05 | AdePT with asynchronous scheduling | D; DD4hep integration exists in a fork (summary) | unknown; G4HepEm physics, so the combined step must be off | gate | build, one probe node | 1 week | new |
| U06 | Tracker action that accumulates per track id, so that interleaved GPU steps make one hit | own (cause located in WP5) | correctness, no gain | - | unit test on gun events | 2 days | new; a related fix exists in the plugin of the two-pass route, which corrected the mixed delivery of tracker and muon steps. The two tested batch sizes, 1 and 32, agree within 2.3 standard errors ([page](benchmarks/gpu_two_pass.md)) |
| U07 | Neutron transport on the GPU | K (elastic and capture at prototype level); S | neutrons are 26%; no inelastic cascade on the GPU yet | gate | read the Celeritas neutron code and ask upstream for status | analysis | new |
| U08 | Deferred pass for neutrons below 20 MeV with EM for their secondaries | own; K | up to 15% beyond U01, if U07 exists | gate | after U01 and U07 | - | parked |
| U09 | Host side of a GPU node built with every exact speedup, plus P01 | own | host is 43% of CPU on 64 cores; 20% to 35% of the host share | as its parts | long run after WP5 tuning | 1 GPU node | new; depends on reopening the GPU work of WP5 |
| U10 | VecGeom surface model on the GPU | summary (similar or slightly slower than solids in full runs so far) | none expected yet | - | none | - | parked |
| U11 | Reconstruction on the same GPU node (traccc) | T | at pileup 0 the CPU is expected to win (the crossover depends on GPU and precision; T uses pileup 140 for its thread-scaling test) | - | none | - | rejected for PU0 |
| U12 | Neutron flights on the GPU, hadronic collisions on the CPU | Astra; S | neutron Transportation was 16.5% of stepping time, about 27 of the earlier 196 node-ms, before the slab walk; a device cost of 11 would have saved 16 | gate | replay recorded neutron states to the next collision or exit, price the service | 2 weeks | new |
| U13 | Nested ORANGE description of the calorimeters (staves, layers, slab universes) in place of thousands of sibling volumes | Neon (the cause of the 50-fold slowness is Neon's guess, unverified) | faster GPU geometry than VecGeom solids, if the guess holds | content | ask upstream; convert one stave | 1 week | new |
| U14 | Score calorimeter contributions on the GPU: compact records of event, cell, ancestor, time and deposit, summed in the stock order on the host | Astra | removes the rebuilding of host step objects; also separates a scoring fault from a transport fault for the 3% to 4% cell deficit | gate | replay the same device steps through both scorers | 1 week | new; the two-pass route returns sums per cell from the device, which is related ([page](benchmarks/gpu_two_pass.md)) |

### Generation

| Id | Idea | Source | Expected gain | Tier | Cheapest decisive test | Cost | Status |
|---|---|---|---|---|---|---|---|
| N01 | Loop amplitudes with Ninja | own ([generation](benchmarks/generation.md)) | about a third of generation, 16 node-ms, at the earlier 49.6 | gen | grid build | done | measured: 30.9 against 47.8 node-ms in the same job, accepted under decision 0007 ([page](benchmarks/generation_packed.md)) |
| N02 | POWHEG hvq for ttbar in place of aMC@NLO | summary (few negative weights; no cost figure found) | most of the matrix-element cost; shower and merging measured at 0.8 of the earlier 30.9 node-ms | definition (another generator) | split of the 30.9 into matrix elements and shower first; then a 10,000-event POWHEG run | 1 day | new; the split of the earlier 30.9 node-ms asked for first is done ([page](benchmarks/generation_packed.md#cost)) |
| N03 | LTO and PGO for the generated process code, the loop libraries and Pythia | own; P | 10% to 20% of generation, 3 to 6 node-ms | bit expected, check | rebuild, compare LHE files | 2 days | new |
| N04 | Fewer negative weights (MC@NLO-Delta) | [arXiv:2002.12716](https://arxiv.org/abs/2002.12716) (abstract) | more effective events for the same count; no node-ms gain under the present metric | definition | none until the metric counts effective events | - | parked |
| N05 | CUDACPP on GPU or vector CPU | M | none: leading order only | - | - | - | rejected for NLO |
| N06 | Chunk size and per-chunk overhead | own | measure the overhead share at 50 events per chunk | gen | arithmetic from logs | analysis | measured in part (WP3), on the process before Ninja: `nevt_job` of 25, 50 and 200 events in runs of 6,000; the fixed cost is 1.2 ± 3.5 s per extra job, consistent with zero ([page](benchmarks/generation_packed.md#chunk-size-and-the-fixed-cost-of-a-channel-job)) |
| N07 | Binary or compressed event files between generation and Geant4 | own | small | bit for content | size and parse time of the HepMC files | analysis | new |
| N08 | Shower one hard event several times | own | large on paper | definition: correlated events | not proposed | - | rejected |
| N09 | Amortise fixed work: one gridpack, larger channel jobs than `nevt_job` 50, or workers that stay alive | Astra, Neon, Carbon | Astra: 18% of generation if fixed work is 20% of a 50-event run, 5.6 of the earlier 30.9 node-ms with Ninja if that share holds. Carbon: 65%, with the Pythia initialisation saved and reused. Both shares were estimated at 49.6, before Ninja. Neon claims far more (6.35 core-s per event against 0.2 to 0.6 elsewhere, from memory, unverified) | gen | 50, 200 and 500 events per worker on one node; fit time against events | 1 debug node | measured in part (WP3), on the process before Ninja: at `nevt_job` 200 the CPU is 10% lower than at 50, for a reason we don't know, and in the one seed compared about half the events change, so it needs the gate ([page](benchmarks/generation_packed.md#chunk-size-and-the-fixed-cost-of-a-channel-job)). Runs had 4,375 to 17,500 requested events; much larger channel jobs and workers that stay alive are not tested |
| N10 | Check that scale and PDF reweighting on the fly is off, or computed on accepted events only | Neon | unknown; zero cost to check | gen | read the run card and time one run with it off | analysis | checked: scale reweighting is on with nine variations and PDF reweighting is off; it takes about 30 s of a run of more than an hour ([page](benchmarks/generation_packed.md#chunk-size-and-the-fixed-cost-of-a-channel-job)) |
| N11 | Another reduction library in MadLoop (COLLIER) or reduction chosen per subprocess | Neon, Astra, Carbon (unverified that it beats Ninja here) | within N01 | gen | replay saved loop points through each library | with N01 | measured, no gain: COLLIER as the first library gives the same 7,000 parton events as printed, at the same CPU of 3.01 s per event ([page](benchmarks/generation_packed.md)) |
| N12 | Keep the 16 generation slots fed: hand each LHE block to a shower worker and refill the slot at once | Astra | 9% of generation if occupancy rises from 88% to 97% | bit (target) | occupancy timeline from one node's logs | analysis | new; the occupancy split is done: at `-O3` the end of the run with idle cores and the empty slots take 2.4 node-ms per event, an upper limit for better packing ([page](benchmarks/generation_profile.md#node-time)) |
| N13 | Vectorise Born and real-emission evaluations on the CPU | Astra; M covers tree level only | 15% of generation at a 40% chance | gen | share of those kernels in a profile first | analysis | new |
| N14 | Skip matrix-element evaluations that a proven upper bound shows the unweighting would reject | Astra | 13% of generation at a 15% chance | bit (target) | rejection fraction and bound cost on recorded trials | 1 week | parked |
| N15 | Two-stage unweighting: reject trials against a cheap exact bound or surrogate first, evaluate the loop amplitude only for survivors, correct with a second unweighting | Neon, Carbon; Astra cites [arXiv:2109.11964](https://arxiv.org/abs/2109.11964) (not opened) | Neon: 40% to 60% of generation; depends on how many loop evaluations aMC@NLO already skips | gen | count loop evaluations per accepted event in one run | analysis | new |
| N16 | Vary the packing of generation at fixed chunk length: count busy cores inside the 16 runs during integration, unweighting and showering | Astra | up to 12 node-ms, at the earlier 49.6, if half the cores idle for half the time | bit | sweep runs and inner workers at fixed events and seeds | 1 debug node | measured (WP3): 24 runs per node in place of 16 cost 2.6% less, mean of two nodes ([page](benchmarks/generation_profile.md#24-concurrent-runs)), and are in the official generation figure. Busy cores per phase are not counted at that packing |
| N17 | Fewer quadruple-precision stability rescues in MadLoop (a double-precision retry first), and PDF values shared across counterterms with the same x1, x2 and Q2 | Carbon (rescue costs from memory, unverified) | Carbon: 20% to 35% of matrix-element time after Ninja | gen | count rescues and their time in one chunk | analysis | new; with Ninja no loop point of a 7,000-event run needed quadruple precision (0 of 16,831). Shared PDF values are not tested ([page](benchmarks/generation_packed.md)) |

### Stages after Geant4

| Id | Idea | Source | Expected gain | Tier | Cheapest decisive test | Cost | Status |
|---|---|---|---|---|---|---|---|
| R01 | Remove or replace the serial ROOT particle writer in tracking | own ([chain](benchmarks/chain.md): 89% of thread time, 6.1 of 6.8 thread-s per event) | tracking is packed at 64 runs to hide it; a parallel or absent writer frees most of the earlier 16 node-ms of tracking | bit for the published tables | Astra's version: the current writer, a null sink and a minimal Arrow sink on the same files, timed to the final flush | 1 debug node | measured: the time goes into the perigee propagation under the lock; with that moved outside, tracking goes from 40.0 to 23.1 node-ms at the production layout, same content; the packed gain needs a repeat ([page](benchmarks/particle_writer.md)). A cheaper perigee with Arrow on the system allocator: 4.35 node-ms against 8.21 on a packed node, same content ([page](benchmarks/perigee.md)); both in the official chain ([hill climb](hill_climb.md)) |
| R02 | With P14, far fewer truth particles to write and convert | decision 0009 | tracking, tables and storage all scale with the particle count | definition | with P14 | with P14 | closed with P14 (decision 0009) |
| R03 | LTO and PGO for ACTS, Pandora and the k4 stack | own; P | 0.6 to 1.2 node-ms if the gain is 10% to 20% of the 5.9 node-ms of CPU in this code ([profile](benchmarks/after_geant4_targets.md)); the gain is not measured | bit expected | rebuild is in the sw recipe; estimate from function shares first | recipe | tried for Pandora, inconclusive: 74.8 s against 75.9 s of user time, two runs each on a login node. ACTS is not rebuilt ([page](benchmarks/after_geant4.md#tried-without-a-gain)) |
| R04 | One process from digitisation to tables, no intermediate files | own | I/O share of the 25.1 | bit for content | measure read and write time per stage | analysis | new; estimated at about 5 node-ms of start-ups and idle tails after packing on the stages of the chain page ([chain](benchmarks/chain.md#step-3-what-a-single-process-chain-would-save)), and an upper bound of 2.1 on the earlier chain of 14.4 node-ms ([targets](benchmarks/after_geant4_targets.md)) |
| R05 | Skip outputs nobody reads | own | small | definition (light) | list files and their readers | analysis | new; the files and their readers are listed ([chain](benchmarks/chain.md#step-3-what-a-single-process-chain-would-save)) |
| R06 | Lighter compression for intermediate files | own | 5% to 10% of the after stage | bit for content | one setting, fingerprint | 1 debug node | done in part: the per-run tables are written with LZ4 and without dictionaries; together with a stable sort this saves about 0.16 node-ms in the tables ([page](benchmarks/tables_waiting.md#the-two-changes)) |
| R07 | Vectorised table conversion | own | tables are 36 of the imported 48.7 before packing | bit | profile the converter | analysis | done: the tables build their columns with array operations ([page](benchmarks/after_geant4.md#what-changed)) |
| R08 | Precomputed neighbour lists for Pandora from the ODD cell geometry | Astra | 10% of the after stage | content | shadow one hot query, compare ordered neighbour lists | 1 week | new |
| R09 | ACTS seeding or fitting on the GPU, batched across events | Astra | 13% of the after stage at a 45% chance; see U11 for the case against at pileup 0 | gate | replay saved measurements at 1, 16 and 128 events per batch | 1 week | parked |
| R10 | Parquet row groups, encodings and compression chosen per column | Astra | 6% of the after stage | bit for content | write the same batches with three row-group sizes and two codecs | 1 debug node | in part, with R06 (codec and dictionaries). Row-group sizes are not tested |
| R11 | Pandora: arena allocation per event and flat grids in place of tree containers | Carbon (profile shares from memory, unverified) | Carbon: 14% of the after stage; we take 3% to 10% | bit, if the hit ordering is kept | profile Pandora by function on 256 events | analysis | new; profiled: cone clustering is 0.8 node-ms per event and the other Pandora algorithms 1.3 ([targets](benchmarks/after_geant4_targets.md)) |
| R12 | Tracking on a GPU with about a hundred events joined into one frame per launch | Carbon; T | Carbon: 22% of the after stage; the frame must keep events separable in seeding | gate | traccc on joined ODD events against per-event CPU time | 1 GPU debug node | new |
| R13 | Geant4, digitisation, tracking, Pandora and tables in one process, with a calorimeter sensitive detector that writes into a flat cell array | Neon | Neon: 12 to 20 node-ms over both stages | bit for content, if cell ids and order of contributions are kept | price the serialisation and the DDG4 hit path first (with R04 and X21) | analysis | new |

## Ranking

The ranking, the top 15, the second round and the test briefs below are as written when the register was set up, before the tests. The outcome of each idea is in its row of the register above, and the entries of the top 15 end with a line on it.

We rank by expected saving in node-ms per event, times our chance that the idea passes its tier, divided by the
cost of its decisive test. The chances are judgments, ours and the reviewers', written down so that they can be
argued with. The ranking is ordinal: the costs in the last column are not in one
unit, so the score is not reproducible to a number. Savings overlap and must not be added. The overlap is largest among the ideas that act on boundary
steps in the calorimeters: P02, X01 to X03, X17, X18 and X23.

| Rank | Id | Saving if it works (node-ms) | Chance | First decisive step, and the cost to reach the tier decision |
|---|---|---|---|---|
| 1 | S01 fill 256 threads | 9 to 24 | 0.6 | one long run per layout, 3 node-hours; nothing more |
| 2 | P17 causal pruning with a window for every readout | 41 to 53 (Neon, Carbon) | 0.4, including the PI ruling | mark-and-follow on stock transport, one debug node; a week to the gate |
| 3 | P14 with R02, truth to the calorimeter entry | 9 to 17 in Geant4, 5 to 12 after it | 0.5, including the PI ruling | one debug node |
| 4 | R01 serial particle writer | 5 to 10 | 0.9 | one debug node |
| 5 | P02 native Woodcock for photons | 12 to 16 | 0.5 | check the command in the image; a port of the ATLAS patch if it is missing, weeks |
| 6 | X18 and X23, exact stepping through the slice stacks | 8 to 36 | 0.35 | shadow trace on one debug node; a prototype is weeks |
| 7 | N09 with N10 and N12, fixed work in generation | 5 to 13, more if the reviewers are right | 0.75 | one debug node |
| 8 | U01 deferred EM offload | 45 to 100 | 0.2 | one CPU and one GPU debug node |
| 9 | X19 with X11, dense truth reduction | 9 | 0.8 | call graph, then replay |
| 10 | X17 next-daughter predictor | 6 to 16 | 0.6 | the shadow trace of X18 |
| 11 | X01, X02 lean stepping for neutrals | 18 to 27 before overlap with X18 and P17 | 0.6 | call-graph share first; a prototype is weeks |
| 12 | N02 POWHEG | 20 to 35 | 0.3, including the PI ruling | split of generation cost |
| 13 | X04 zero-field manager | 4 to 10 | 0.6 | count field calls by volume |
| 14 | X20 track-start work | up to 6, conditional on the reusable share | 0.5 | instruction counts of the reusable set-up |
| 15 | S15 Geant4 build switches | 1 to 4 | 0.8 | one debug node |

Ideas that a track was running when the ranking was made are left out of it: N01 (Ninja), P03 and P04 (G4HepEm), P12 and
P13 (WP6 grid), U02 to U04 (WP5 tuning).

## The top 15

Second-round comments by the reviewers are folded into each entry and attributed.

### S01: fill 256 threads

Every ledger row is at 16 processes of 8 threads, so half of the hardware threads are idle. The
[baseline](benchmarks/baseline.md) layout table has estimates for layouts on all 256 threads from short runs.
Without the end-of-run tail they give 14% more events. At production run length the estimate for the layout of 64 processes with 4 threads
is 14,616 events per node-hour. The ledger layout gives 13,945 on the stock build. Only 16 x 8 has a long run.
The two figures save about 9 and 24 node-ms of Geant4. The output is unchanged, since events are seeded one by one. Memory is the limit to watch: 64 x 4 used 171 GiB in
the short runs. No other test in the register costs less.

Outcome: 16 x 16 measured, 13% more events per node-hour, bit-identical, in the official configuration.

### P17: causal pruning in retarded time

The retarded time tau = t - r/c cannot decrease along a track, and a descendant cannot have a smaller one. Suppose
each readout accepts hits up to a window in tau. A track whose tau is past every window that it or a descendant
could still reach cannot change any digitised hit, and can be stopped. The calorimeters have such a window today,
10 ns after time of flight. The tracker has none, which is why the plain time limit of WP6 fails by construction:
5.8% of tracker sim hits are later than 100 ns. With a tracker window, the bound itself loses no hit inside the windows. Neon and Carbon proposed this independently and estimate 21% to 27% of Geant4 for a tracker window near
25 ns. Our measured anchor is the all-track limit at 50 ns, a ratio of 0.787. The idea needs the PI to define the
window. It removes late truth particles and late calorimeter truth contributions.

Neon's second-round example shows why every readout counts: a neutron at the ECal inner face at 15 ns is past
the calorimeter window, but a capture photon can reach the outer tracker 0.5 ns later. Neon puts the earliest
safe stop at the ECal face near 25 ns when the tracker window is also 25 ns. Neon expects 21% to 25% only if the muon system
also gets a window of 50 ns or less. Astra's second-round objections stand until tested. Each readout must be closed under its own timestamp
convention, including the cell-centre correction of the calorimeter digitisation. The muon system has no window
today, and a calorimeter track can send a daughter back to the tracker. A stopped branch also shifts the random
numbers of its siblings, so the tier is definition plus gate. Astra's test comes before any timing claim: mark
the proposed stops in unmodified transport, follow the full descendant trees, and count the accepted
contributions and the CPU below each mark. Astra would bet first on the plain 100 ns neutron limit (P01), which
is measured at 15%, once a window is defined.

Outcome: accepted in another form under decision 0011, with a 25.5 ns limit and the 25 ns readout window. The 0.787 above came from a withdrawn action.

### P14 with R02: truth to the calorimeter entry

Stock ddsim here uses the full-truth particle handler with a 0.1 GeV threshold. Truth and end-of-event work are
11% of Geant4. The tracking stage then writes 7.3 million truth particles per 1,024 events through one serial
writer. With truth that stops at the calorimeter entry, each calorimeter hit carries the id of the entering
particle, and shower particles are never recorded. Decision 0009 asks for the timing on the CPU. Astra's cheaper
first step is to project stock truth to the new definition offline and run every consumer of truth on it.

Outcome: measured, no resolved CPU gain in Geant4; not adopted (decision 0009).

### R01: the serial particle writer

A tracking run spends 89% of its thread time inside `RootParticleWriter`, which lets one thread in at a time.
Packing 64 runs on a node hides this and costs memory. Astra's test prices the writer before any code is written:
the same input with the current writer, a null sink, and a minimal columnar sink. If the published tables can be
fed from the EDM4hep file or from ACTS directly, the output is unchanged. All three reviewers named this writer.

Outcome: the perigee was made cheaper, and with the system allocator for Arrow tracking takes 4.35 node-ms in place of 8.21. Both are in the official chain.

### P02: native Woodcock tracking for photons

ATLAS runs Woodcock tracking on top of `G4GammaGeneralProcess` in its EM endcap and reports 17.5% for ttbar events
(source A). ATLAS used a patched Geant4 for this, so the command
is not by itself evidence of a stock 11.3.2 feature (Astra, from the ATLAS implementation report on CDS, which
we could not open). It keeps the stock photon models. G4HepEm brings its own photoelectric model and has no Rayleigh
scattering, which may be behind the shift of -0.09% in its photon-only variant. Our photon Transportation in the
two ECals is 14.9% of stepping time, and the G4HepEm photon variant with Woodcock tracking gave 10%. WP4 screened
the general process alone, at a ratio of 1.002, and never with Woodcock tracking. Whether the command exists in
11.3.2 must be checked in the image first. Neon states that it does not, from memory, and expects 6% to 8% if it is
written on the stock models.

Outcome: stock Geant4 11.3.2 has no such command or code ([page](benchmarks/calo_steps.md#not-accepted)).

### X18 and X23: exact stepping through the slice stacks

A photon or a neutron loses no energy in flight, so its cross sections are constant between interactions. Geant4
carries each process's remaining interaction depth across boundary steps without a new random draw. Inside a
calorimeter module, the slices along a straight line follow from the module's layer table. X18 subtracts the depth
slice by slice in a small loop, with no navigator call and no stepping-manager pass, and takes a single step to the
interaction point or the module exit. The sampling law and the random draws are those of stock, and there are no
null collisions. Rounding differs in the last bits. With the two effects Astra found (below), the tier is gate.

X23 is Carbon's variant one level lower: a slab navigator that returns the same distances and safeties as the
stock navigator for every particle, electrons included, and leaves the stepping loop alone. It could be
bit-identical, and it also covers the safety calls of electron multiple scattering.

Photons and neutrons on ECal boundaries are 27% of stepping time and 55% of all steps. At the earlier figure of 196.3
stepping was about 167 node-ms, so the bucket was about 45 node-ms. Open points for X18: module
edges and cracks need a fallback to stock stepping; the neutron time limit is checked once per step in stock and
must be applied inside the jump; any user action that counts steps changes. Astra's second-round reading of the sources adds two more: a hadronic process redraws its interaction depth
when its cross section passes through zero, and DD4hep stores the midpoint and length of a depositing step, so
one long step can write another hit. On that reading the tier is gate. All three reviewers proposed a form of
this idea. Neon adds two checks before any prototype: that the ODD ECal modules are laterally uniform stacks, and that the
median neutral flight crosses five or more boundaries. Neon also expects P17 to remove most of the neutron part,
leaving 18 to 22 node-ms, mostly photons. A shadow trace is the first test: for recorded neutral tracks, compare the predicted interaction point,
process and layer with stock.

Outcome: X18 is in the official configuration. It now repeats the floating-point operations of stock and its neutron redraws, and is bit-identical ([page](benchmarks/integrate_out.md)). X23 stopped after its shadow test failed four of six criteria ([page](benchmarks/electron_step.md)).

### N09 with N10 and N12: fixed work in generation

Generation runs in chunks of 50 events. All three reviewers expect a large fixed cost per chunk from grid reads,
PDF set-up and the Pythia start. Astra's test fits elapsed time against events at three chunk sizes; the intercept
is the fixed cost. N10 checks that scale and PDF reweighting is not computed for every trial. N12 reads the node's
occupancy from the logs. Neon states from memory that comparable NLO ttbar production costs 0.2 to 0.6
core-seconds per event, where ours costs 6.35. We have not verified that figure. If it is near the truth,
generation has an order of magnitude in it.

Outcome: the chunk sizes were measured on the process before the Ninja rebuild; the run card and the occupancy split are checked too ([page](benchmarks/generation_packed.md#chunk-size-and-the-fixed-cost-of-a-channel-job)); see the rows of N09, N10 and N12.

### U01: deferred EM offload

The in-process GPU route has two limits that we measured: 64 host cores, and too few tracks in flight per stream.
U01 runs the host part on CPU nodes, where it has 128 cores. Geant4 stops every electron, positron and photon that
is born in or enters a calorimeter and writes it to a file. GPU nodes then run Celeritas standalone on the records
of thousands of events at once. Source C states that standalone runs mix events in one track array and reach peak
throughput with fewer tracks. All three reviewers arrived at the same split.

At the earlier figure of 196.3 the CPU pass was about 43% of the CPU, 85 node-ms. At equal node-hour prices the GPU pass and
its overheads had to cost under 111 node-ms per event to break even. Today the break-even is 83.6 minus the cost of the CPU
pass, which nobody has timed on the current stack. With EM at 110 node-ms, a GPU node ten times as fast as a CPU node would
have saved 99, and the next factor of ten another 10.

What breaks: Celeritas has no photonuclear process, so hadrons and neutrons from EM showers are lost, as in the
in-process route. Hits need the DD4hep cell id computed from position after the fact. Truth stops at the stopped
particle. The ECal cell deficit of 3% to 4% seen in-process must be understood first. The pricing test needs no
integration: record 256 events, replay them. Neon sets a harder target: under 25 GPU node-ms per event, so that
the GPU pass costs less than a CPU node that already has X18 and S01. Astra adds that backscatter, re-entry and hadrons made in EM showers
need an owner and a return path, and that the 43% host share was measured for offload everywhere and is
optimistic for calorimeter-only offload.

Outcome: measured with the plugin, because standalone `celer-sim` stops with a memory fault on this geometry. The gate fails and the GPU pass is over its stop rule ([page](benchmarks/gpu_two_pass.md)).

### X19 with X11: dense truth reduction

After the truth-handler patch, truth and end-of-event work are still 11%. Astra proposes arrays indexed by track id
for parent and retained-ancestor lookups, resolved once per event, with the stock output order kept. X11 comes
first: a call graph of the time with no track in flight, on the profile-guided build.

The result for X19 is on the [track array page](benchmarks/truth_track_arrays.md).

Outcome: X19 is bit-identical and in the official configuration since the [stacked run](benchmarks/stacked_total.md). X11 has a profile and no change.

### X17: next-daughter predictor

In a regular module the current slice and the ray direction usually determine the next volume. A precomputed
adjacency table replaces the voxel search. The stock solid still computes the distance, so the result is
bit-identical when the prediction holds, and the stock search runs when it does not. It is a smaller change than
X18 and shares its shadow trace.

Outcome: not tested.

### X01 and X02: lean stepping for neutrals

A tracking manager for neutrons, and one for photons, would call the same processes in the same order without the
generic stepping manager. Astra's caution is to check first whether the profile-guided build has already promoted
the indirect calls in the hot loop. If it has, the gain is small.

Outcome: not tested.

### N02: POWHEG

POWHEG hvq is the usual alternative for NLO ttbar and has few negative weights. We found no cost figure in a source
we opened. It is another generator, so the events differ in ways decision 0007 was not written for, and it needs a
PI ruling. The first step costs nothing: split the 30.9 node-ms into matrix elements, shower and I/O.

Outcome: not tested; the split of the earlier 30.9 node-ms is done, with 0.8 for shower and merging ([page](benchmarks/generation_packed.md#cost)).

### X04: zero-field manager

The ODD field is zero beyond r = 1200 mm, but a global field manager may send every charged step through the field
propagator. A null field manager on the calorimeter and muon volumes gives straight steps. ATLAS reports about 3%
from switching the field off in its LAr calorimeter. Astra's first check is to count field evaluations and
chord-finder calls by volume. If stock already takes the straight path, the idea ends there. A radial cut does not show that the field is
zero in every endcap volume; the field map must be checked over each selected volume and its daughters.

Outcome: measured, 13% in a long run, and not accepted: 45 of 66 gate quantities are unresolved ([page](benchmarks/field_navigation.md)).

### X20: track-start work

EM is 56% of CPU by call graph and 66% when track set-up is charged to the first step. We posit that the 10 points between are
the set-up of short-lived shower tracks ([telemetry](benchmarks/telemetry.md)). Some of it depends only on particle type and region and could be computed
once.

Outcome: not tested.

### S15: Geant4 build switches

Astra points to two stock build options. With verbose code compiled in, transportation keeps a thread-local
counter and checks on every step, and we take 15.3 million steps per event. Trajectory storage is a second switch,
usable if DD4hep truth does not read trajectories. Both are a rebuild and one paired run. S02, the sequential
build, drops out of the top 15: at 256 processes each has about 2 GiB.

Outcome: not tested.

## Second round: what each reviewer would bet on

| Reviewer | Bets, in order | Floor it gives for the chain (node-ms) |
|---|---|---|
| Astra | P01 with a tracker window, N01, R01 | 146 on the CPU, about 105 with a split GPU route |
| Neon | N02, P17, P14 | 108 on the CPU, 68 with the GPU route, about 46 with its missing ideas |
| Carbon | P17, N09, P14 | 92 to 120 on the CPU, 78 to 95 with its missing ideas |

All three say that no combination on the list reaches 36. Each floor rests on gains that are unmeasured here,
and Neon's and Carbon's generation figures are from memory. The bets agree on time pruning with a tracker window
and on truth at the calorimeter entry, which both need a PI ruling. Carbon and Astra rate N02 as a change of
sample, which Neon does not.

Carbon's second-round tier objections match Astra's: X04, X06, X07, X08 and X18 are gate, since a change in the
transform chain or in the stepping moves grazing intersections and with them the random-number stream. Carbon
also expects X01, X02, X03, X15, X17, X20, X21 and P05 to give under a third of our estimates.

## What we expect to fail

The reviewers' second round marks several more rows as overstated by a factor of two or more: X09, X10, X22,
N03, N13, N14, R03, R08 and R09 (Neon), and X03 and X07 (Astra). The rows keep our estimates and are ranked below
the top 15.

| Idea | Why |
|---|---|
| Larger range cuts, merged slices (P08, P18) | The gate measures cell counts to 0.02%, and G4HepEm failed on a 2% shift in cells from one step setting. |
| Russian roulette (P10, P11) | Weighted deposits change fluctuations and occupancy, and are close to what decision 0009 excludes. |
| Reconstruction on GPUs at pileup 0 (U11, R09) | The events are too small to fill a GPU. |
| More host processes per GPU | In WP5 the layout with 4 processes per GPU was slower, in a comparison that changed three settings at once. |
| More compiler flags on top of PGO (S09, S10) | BOLT added under 1% and `-march=znver3` nothing. |

## Can any combination reach 36?

Nothing measured so far reaches it. The optimistic column takes the high end of each estimate; the ideas overlap, so it
overstates. We made it from the earlier figures in the third column and haven't derived it again. Geant4 has since reached its optimistic value.

| Stage | Today | Earlier figure | Optimistic, from the earlier figure | With | Already in today's figure |
|---|---|---|---|---|---|
| Generation | 23.5 | 49.6 | about 15 | N01, N09 | N01, copied Born evaluations ([page](benchmarks/generation_born.md)) |
| After Geant4 | 13.5 | 39.4 | about 15 | R01, R02, R03 | R01 as a cheaper perigee, faster tables ([page](benchmarks/chain_repeat.md)) |
| Geant4 on CPU nodes | 83.6 | 196.3 | about 95 | P17, P14, S01 and one of the boundary-step ideas | S01, P17, the slab walk (X18), X19, X25, X34, X35, the new profile (S06), single events (S18), pinning and the electron drop of decision 0012 |
| Chain | 120.6 | 285.3 | about 125 | | |

Neon's route below that takes the EM showers off the CPU nodes at a price near 10 GPU node-ms per event (U01). That is far below what WP5 measured
for the GPU pass, 36.2 node-ms with field. Neon's own budget reaches 32 node-ms by assuming that price and a
generation cost of 3. Both assumptions are unverified.

Astra's second-round verdict is that no route on this list reaches 36. Its optimistic CPU case is 146 node-ms, of which transport is 108. Its floor with a working split GPU route is
about 105, or 29,200 node-hours for the full sample.

Neon's second-round floors, from the list alone, are 108 node-ms on the CPU and 68 with the GPU route, both with
POWHEG at about 1.5 node-ms for generation. With its five missing ideas the GPU route reaches about 46. Neon's
generation cost for POWHEG is from memory and unverified.

## Test briefs for the top 8

| Idea | Track | Job |
|---|---|---|
| S01 | WP2, build-level | One interactive job of 3 nodes on the profile-guided build with TLS preload, one layout per node: 16 x 8, 32 x 8, 64 x 4. Scale events per worker so that each layout runs the same wall time and no worker has fewer than 1,024 events in total per process. Report events per node-hour, peak memory, and the bitwise gate at each layout. |
| P17 | WP6, neutrons | First, on unmodified transport of 256 events, mark every track that the rule would stop (tau = t - r/c past the calorimeter window, and no descendant at c could reach the tracker or the muon system inside their windows, with a margin for the vertex spread), and follow every descendant to the hits it makes, using each readout's own timestamp convention. Report accepted contributions below the marks (target zero) and CPU below the marks. Only then add the stepping action; time three tracker windows on one debug node, and run 8 runs with `window_compare.py` and the gate on hits inside the windows, muon hits included. Report the truth particles and calorimeter truth contributions removed. |
| P14, R02 | WP2 | First project the stock truth of 256 events to "stops at the calorimeter entry" offline and run tracking, Pandora and the tables on it; list every consumer that breaks. Then ddsim with a particle handler that keeps ancestry across calorimeter exits and re-entries (a shower particle that leaves the calorimeter and makes a daughter outside it), and puts the id of the particle that entered on every calorimeter hit below it. Compare its truth links and hit ancestor ids with the offline projection before timing it. Time Geant4 and the tracking stage against stock on one debug node. |
| R01 | WP2 (it ran the chain checks) | Tracking on the same 16 input files with the current writer, with the writer removed, and with a minimal columnar writer, in two layouts. Time through to the final tables at the production layout, and fingerprint the published tables; the removed-writer run is a timing bound only. Check which later stage reads `particles.root` and whether the tables can come from the EDM4hep file. |
| P02 | WP4, calorimeter steps | Check in the image that `/process/em/useWoodcockTracking` exists in 11.3.2. Screen `G4GammaGeneralProcess` with Woodcock tracking in the two ECal regions against the profile-guided build on one debug node. If it saves more than 3%, run the 8-run gate. |
| X18, X23, X17 | WP4 | Shadow trace on 64 events. For every photon and neutron inside an ECal module, record entry point, direction, the interaction depth left per process, and the stock interaction point and volume. For electron steps, record the distance and safety the stock navigator returned. Offline, predict the interaction point from the layer table (X18), the distances and safeties (X23) and the next volume from the adjacency (X17). Report the fraction predicted exactly, the errors, and the share of steps inside modules against edges and cracks. |
| N09, N10, N12 | Generation | On the process built with Ninja: three chunk sizes on one node, fit time against events. Read the run card for reweighting switches. Build the occupancy timeline of one production node from its logs. Split the 30.9 node-ms into matrix elements, shower and I/O. |
| U01 | WP5, GPU | On one CPU debug node, a stacking action for EM particles born in the four calorimeter regions and a boundary-crossing hook for those that enter them, which write and stop the track; record particles that leave the calorimeters so that they can return to the CPU, for 256 events; time the CPU pass. On one GPU debug node, `celer-sim` on those records, all events in one run, field off. Report GPU node-ms per event against the break-even, 93.8 minus the timed CPU pass, and per-event, per-cell hits against stock and against the in-process run. |
