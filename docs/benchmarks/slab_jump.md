# Jumping through the ECal slabs

WP9, measured on 2026-12-11 (job 63036784). Go to a prototype. In the slab walk, the calls of the photon and neutron processes take 5.5% of the event loop. Two thirds of them can be replaced by their own arithmetic with a mean free path from an earlier slab of the same material, bit for bit, which would save at most 1.6 node-ms per event. Result files are in `results/slab-jump-2026-12-11/`.

Where the code is: the code measured on this page is at the tag `stop/slab-jump` (8f11005). On main `Geant5SlabWalk.cpp` is main's own, without the profile and the jump. `--slab-walk-profile` and `--slab-walk-jump` exit with a message when the plugin lacks them, so the job scripts of this page stop at their first pool with those options. The fence measurement `bench/micro/tsc_fence.cpp` is not part of the plugin and stays. To repeat a measurement of the walk, check out the tag.

With both STOP records taken out of the build, the plugin of main (7400c9a) and of main with PRs 123 and 124 merged (4a87fd8, merged locally) were built from the same source path and build directory, with the official flags and the stored pgo3 profile. The two libraries are equal byte for byte (`results/stop-records-plugin-2026-12-12/`). The object files differ only because each compile with link-time optimisation names its sections with a new random hash.

Idea 9 of the moonshot list of Astra 6.3: extend the [slab walk](integrate_out.md#the-slab-walk) so that a photon or a neutron finds the slab of its next interaction without asking its processes in every slab on the way.

## What the walk does today

In every slab that a photon or neutron crosses, the walk calls the step length of each of its processes. That is 2 processes for a photon and 6 for a neutron. Each call lowers the number of interaction lengths left by the previous path over the mean free path, then computes the mean free path of the new material.
The energy doesn't change during a walk, and an ECal stave has only a few materials. So after the first slab of each material, the mean free path could come from a small cache, and the count could be lowered with the same arithmetic. The processes would only be called in the first slab of each material, when a random number is drawn, and in the last slab.

## Committed before the measurement

Written on 2026-12-11, before the job of this page ran. The counts per event come from the logs of job 63023788: about 5.1 million photon slabs and 1.1 million neutron slabs per event.

Prediction:

- The calls of the processes inside the walks take 2% to 4% of the CPU time of the event loop.
- A cache reproduces more than 99% of the calls bit for bit, and the rest are draws of a random number or the first slab of a material.
- The arithmetic that replaces a call costs less than a fifth of the call. So the most a jump could save is 1.5% to 3% of the event loop. That is 1.3 to 2.5 node-ms per event.

Rule:

1. The bound is the time of the replaceable calls minus the time of the arithmetic that replaces them, in node-ms per event of the official configuration.
2. Go, which means a design for review, if the bound is at least 1 node-ms and the cache reproduces at least 99% of the replaceable calls bit for bit. Otherwise stop.
3. The bound includes no saving in the geometry of the walk, which stays as it is.

## How it is measured

`--slab-walk-profile time` times every call of a process in one walk out of eight, with the time-stamp counter of the core. The cost of reading the counter is measured and subtracted. `--slab-walk-profile exact` predicts every call from a cache per walk and compares the counters, the mean free path and the step length bit for bit. Neither mode changes what the walk does.

The job ran 1,024 ttbar events of run 1187 on one node with the official build and options, in three pools of the same events: official, `time` and `exact`. Both profile pools are bit-identical to the official one.

## Result

| | Node-ms per event |
|---|---|
| Calls of the processes in walks | 4.48 |
| Most a jump could save, cache per walk | 1.61 |
| the same, with a cache per track | 1.64 |

The calls are 5.5% of the CPU time of the event loop of the timed pool (5.8% of the CPU time of the official pool). The bound is 1.61 node-ms, above the 1 node-ms of the rule, and every call that the cache predicts is bit-identical. Go.

The node-ms are thread time divided by the 256 threads of a node. The time-stamp counter is read with a fence on each side, which keeps the pipeline from overlapping a call with the code around it. So the time of a call is probably too long, and the bound too high: Astra 6.3 calls it an optimistic estimate.

Per process, per call, in ticks of the time-stamp counter (2.45 GHz) without the cost of a read:

| Particle | Process | Calls per event | Predicted by the cache per walk | Call | Predicted call | Arithmetic | Bound, node-ms |
|---|---|---|---|---|---|---|---|
| photon | UserSpecialCut | 5,431,098 | 64.0% | 89 | 85 | 26 | 0.33 |
| photon | GammaGeneralProc | 5,431,098 | 64.0% | 230 | 173 | 35 | 0.77 |
| neutron | UserSpecialCut | 1,097,230 | 78.0% | 120 | 113 | 26 | 0.12 |
| neutron | nKiller | 1,097,230 | 78.0% | 46 | 41 | 22 | 0.02 |
| neutron | nCapture | 1,097,230 | 78.0% | 250 | 125 | 37 | 0.12 |
| neutron | neutronInelastic | 1,097,230 | 73.3% | 242 | 103 | 39 | 0.08 |
| neutron | hadElastic | 1,097,230 | 78.0% | 211 | 106 | 39 | 0.09 |
| neutron | Decay | 1,097,230 | 78.0% | 106 | 94 | 39 | 0.07 |

The calls that the cache cannot predict are those in the first slab of each material in a walk, and the 4.7% of neutronInelastic calls that draw a new counter. The cache per track adds 1% of the calls, because a photon or neutron seldom starts a second walk at the same energy. Photons hold 1.10 node-ms of the bound and neutrons 0.51.

Against the prediction:

| | Predicted | Measured |
|---|---|---|
| Calls, share of the event loop | 2% to 4% | 5.5% |
| Bound, node-ms per event | 1.3 to 2.5 | 1.61 |
| Calls the cache reproduces bit for bit | more than 99% | 64% of photon calls, 77% of neutron calls |
| Arithmetic over the call it replaces, fenced timer | less than a fifth | 27% over all calls, 20% to 55% by process |

The cache reproduces every call it predicts. It predicts fewer calls than expected because a photon walk asks its processes in about 10 slabs, and the first slab of each of its three or four materials needs a real call.

## Exactness

In the `exact` pool every predicted call was compared with the real one: counter, mean free path and return value bit for bit, and a hash of the state of the random engine before and after the call.

- Cache per walk: all predicted calls are equal and none changed the hash of the engine state.
- Cache per track: 2 calls of nKiller differ, out of 8,355,171 predicted by that cache, and all other calls are equal. The state of the engine was not recorded for the calls of this cache. nKiller compares the global time with a limit, which can be passed between two walks, so a jump has to evaluate it.
- Draws happen only in calls that are not predicted. Calls of that kind include the first call after the start of a track and a call after a zero cross section; the logs count the draws but do not record the cause of each.

## Review of the design

The design sent to Astra 6.3 before anything beyond this measurement is built: keep a table per walk of the mean free path and return value of each process per material, filled by the real call in the first slab of each material; in later slabs, update the counters with the arithmetic of the process and make no call; call the process for real when a draw follows or the material is new; leave the internal caches of the processes as the last real call set them; and test whole events bit for bit against the walk, with a shadow mode. The prompt and answer are in `reviews/slab_jump/` of the lab directory.

Astra's view, in short:

- Worth a small prototype for photons first. The neutron processes use the cross-section mode without an energy integral, so their cache argument holds, but their share is small.
- The trap is a positive counter that enters a material with zero cross section: the jump has to set the counter to -1 as the process does, so that the next material draws. The predictor of this page does this, and the 1,024 events agree.
- Several members of the processes stay stale in the jump (for example the cross sections per element of a hadronic process, used to choose the target). They are safe only because a real call always comes before the interaction, as the Geant4 step after a walk makes one. The shadow test has to compare the state after that call, and not after each slab.
- Keep the sequential subtraction. A search over sums of optical depths changes the order of the additions, and the counters must stay exact.
- 1.6 node-ms is a plausible optimistic estimate. Paired pools without the fences decide.

The next step is the photon prototype, then paired long pools against the walk of today.

## Photon prototype

`--slab-walk-jump` replaces, for photons in a walk, the call of G4GammaGeneralProcess by the arithmetic of its step length when the couple was met earlier in the same walk and the counter is not new, and the call of G4UserSpecialCuts by its value in that couple. A couple with no cross section gives the counter -1 and no limit, as the process does. The caches inside the process stay as the last real call set them; the next Geant4 step calls the process again before any interaction. The job `bench/jobs/slab_jump_on_node.sh` runs 1024 events with and without the option, checks them bit for bit, and then times three pairs of pools in turn, which write their output and delete it after the run.

### Committed before the run

Written on 2026-12-11, before the job ran. The events are bit-identical. About 63% of photon calls in walks are replaced (a dry run of 2 events gives 63%). The loop gains 0.5 to 1.0 node-ms of the photon bound of 1.10, 0.6% to 1.2% of 83.6. The paired change is the same size as the scatter of the pairs, so three pairs give a sign at best; a gate on the speed would need more pairs.

Job 63039460 runs on 34a6401. The fix of the special-cuts reuse came later (1f4f67f): with it, the call is reused only when the start volume of the walk has no limit on time, length or energy. 34a6401 does not have it, and no identity run exists on the final head. If the timing of that job is good enough to propose adoption, the PR for adoption carries an identity run on 1f4f67f or later.

### Result of the photon prototype

Job 63039460, 1024 events, snapshot 34a6401 (`results/slab-jump-on-2026-12-11/`). The pool with `--slab-walk-jump` is bit-identical to the official one. Of 11.12 billion photon calls in walks, 7.12 billion (64%) were replaced, as predicted.

No change of the time is resolved. Three pairs of timing pools in turn, which write their output and delete it after the run as the official timing pools do:

| Pair | Loop node-ms, official | Loop node-ms, jump | Change of the loop | Change of the CPU per event |
|---|---|---|---|---|
| 1 | 86.93 | 87.18 | +0.29% | 0.00% |
| 2 | 87.17 | 86.81 | -0.41% | -0.10% |
| 3 | 87.51 | 87.23 | -0.32% | -0.22% |

The mean change of the loop is -0.15%, with a scatter of 0.38% between pairs. The prediction was a gain of 0.6% to 1.2%. The pairs measure the net change, the calls removed minus the cost of the replacement, and resolve no gain; they do not measure what the replaced calls cost by themselves. The bound took the time of each call from the timed walks (one walk in eight, with fenced reads of the time stamp counter); a likely reading is that the fences and the timing code added to the measured time of the short calls, but this job does not test that.

Verdict: STOP for photons. The neutron part of the bound (0.51 node-ms) was measured the same way, so the prototype is not extended to neutrons.

Three pairs show no resolved gain. They cannot show that the gain is zero, and they do not show that the fenced timer is its cause.

With both options off, the walk of this branch still sorts the processes by type once per thread, resets one counter per walk and tests two flags per slab. The official arm of job 63039460 ran this code, but no pool compared it with the plugin of main for time or identity.

### What the fenced timer does to short calls

The profile timed each call between two reads of the time stamp counter, each fenced by `lfence` on both sides, and subtracted the mean of an empty pair of reads. `bench/micro/tsc_fence.cpp` times four kinds of virtual call, made not inline, in two ways: 20 million calls in a plain loop, and the same calls one at a time between fenced reads, minus the empty pair. One core of a login node (AMD EPYC 7713, the Zen 3 core of the compute nodes), three repeats, `results/tsc-fence-2026-12-12/`:

| Call | Plain loop, ns per call | Fenced, ns per call | Fenced over plain |
|---|---|---|---|
| Empty | 3.87 to 3.91 | 5.14 to 6.16 | 1.31 to 1.58 |
| GammaGeneral arithmetic and one table read | 7.96 to 7.97 | 14.80 to 15.91 | 1.86 to 2.00 |
| 30 dependent multiply-adds | 60.80 to 62.56 | 62.35 to 65.05 | 1.02 to 1.04 |
| One load that misses the caches | 14.15 to 17.76 | 113.90 to 120.36 | 6.78 to 8.05 |

The subtraction of the empty pair removes the cost of the reads, but not the effect of the fences on the call: a fenced call cannot overlap with the work around it. For a short call this adds 6 to 8 ns. For a call that waits on memory it adds about 100 ns, since in the plain loop the misses of successive calls overlap. A chain of dependent arithmetic is measured as it runs. So a bound built from fenced times of short calls is likely too high. In this microbenchmark the factor is 2 for arithmetic and more for calls that read memory far away; it does not measure the factor inside the simulation. That is consistent with no resolved gain of the photon prototype, without showing that the fences are the cause.
