# Four events in SIMD lanes: a replay of the EM model calls

WP9, design written on 2026-12-12, before any code or job. Idea 1C of the check-in answer of Astra 6.3 (`reviews/checkin/2026-12-12b_answer.txt` in the lab area): compute the calls of `G4UrbanMscModel::ComputeTruePathLengthLimit`, `G4UrbanMscModel::SampleScattering` and the energy-loss fluctuations of `G4UrbanFluctuation` for four independent events at once, one event per lane of a 4 x double vector. Each lane keeps its own MixMax engine, and each event keeps its own order of calls.

This page covers a replay screen only. Calls recorded in the official configuration are replayed by a scalar and a 4-lane version of the same code, and every call must give the same bits as in Geant4. Any integration into the event loop needs a separate decision by the coordinator.

## Gate

The 4-lane replay is at least 1.4 times faster than the scalar replay over the whole recorded set of calls, with every output bit-identical. The scalar replay must not be slower than Geant4's own calls. If it is, the speedup is taken against Geant4's time per call, from the profile and the call counts of the record.

## Where the time is

From the profile with call stacks of [step parts](step_parts.md) (job 63035880, official build and options with frame pointers, 1.93 million samples in the event loop). The event loop is taken as 80 of the 83.6 node-ms. Shares include everything called from the function:

| Function | Share of the event loop | Node-ms per event |
|---|---|---|
| `G4UrbanMscModel::SampleScattering` | 7.43% | 5.9 |
| `G4UrbanMscModel::ComputeTruePathLengthLimit` | 4.28% | 3.4 |
| `G4UrbanFluctuation` (`SampleGlandz`, with `SampleFluctuations` inlined) | 2.96% | 2.4 |
| Sum | 14.7% | 11.7 |

Inside these, some work cannot become vector work with the same bits, or is not part of a replay:

| Part | Share of the event loop | Node-ms per event | In the replay |
|---|---|---|---|
| `libm` (sine and cosine of the azimuth, in `SampleScattering`) | 1.14% | 0.9 | scalar per lane, the same `libm` calls |
| Safety from the navigator, in `ComputeTruePathLengthLimit` | 0.93% | 0.7 | recorded value, no time |
| Table lookups (`GetEnergy`, `G4PhysicsVector::Value` and the like) | 1.10% | 0.9 | in the replay, one gather per lane |
| MixMax engine | 0.08% | 0.1 | scalar per lane, the real engine |

So the replay covers about 11.0 node-ms. A speedup s of the whole set saves at most 11.0 x (1 - 1/s) node-ms. At the gate of 1.4 that is 3.1 node-ms, before the cost of running four events in step in a real worker, which this screen does not measure.

## Committed before the code

Written on 2026-12-12.

- Every replayed call is bit-identical in the scalar and the 4-lane runs. If a call differs, the cause is a step that gives different bits in vector form (a library function or a contracted multiply-add), and it is fixed before any timing counts.
- The scalar replay takes 0.8 to 1.2 times Geant4's time per call.
- Speedup of the 4-lane replay over the scalar replay, whole set: 1.3 (1.1 to 1.6). Below the gate.
  - `SampleScattering`: 1.5 (1.2 to 2.0). The arithmetic of `SampleCosineTheta` and `ComputeTheta0` vectorises, the sine and cosine stay scalar.
  - `ComputeTruePathLengthLimit`: 1.2 (1.0 to 1.5). It is mostly branches and two to three table lookups, so gathers and masks take most of the time.
  - Fluctuations: 1.1 (0.9 to 1.4). The Poisson and Gauss sampling loops run a different number of times per lane, so lanes wait.
- Lanes busy in the scheduler of the replay: 70% to 90%. Lanes reach a call of another type, or no call at all, and then wait.
- Saving before any cost of integration: 2.5 node-ms per event, with a range of 1.0 to 4.1.

## Design

### Recording

A Geant4 patch for recording only, `stack/patches/geant4-record/msc-fluct-record.patch`. It is never applied to an official build. It adds a hook at the entry and exit of the three functions. When a recorder is set for the thread, the hook writes one record per call:

- the arguments, and the model members that the call reads, at entry;
- what the call takes from outside the model: the fields of the track and the step point, the safety from the navigator, and the material;
- the state of the thread's MixMax engine at entry (17 words, counter, sum), and the number of draws;
- every output at exit: return value, model members written, the direction and displacement of `SampleScattering`, and the loss of the fluctuations.

The record job also writes the physics vectors that the calls read (range, inverse range, transport mean free path and dE/dx of e- and e+ for each couple), so that the replay makes the same lookups.

The record job builds Geant4 with this patch at its own paths. It runs the official options on 8 golden events, one event per process and one thread, and keeps the first 300,000 calls of each type of each event, in the order of the event. The recording build must give events bit-identical to the official build on these 8 events, which shows that the hooks only read.

### Replay

One source, templated on a lane type: `double` for the scalar replay, and a 4 x double type with a lane mask for the vector replay (AVX2, compiled with `-mavx2 -mno-fma -ffp-contract=off`; the official build is `-march=x86-64` and makes no multiply-adds). Within that source:

- additions, multiplications, divisions and square roots are the same IEEE operations in each lane;
- `G4Log` and `G4Exp` are ported to lanes operation by operation, since they are bit manipulation and a polynomial;
- `std::sin`, `std::cos` and any other `libm` call run per lane, on the same `libm`;
- each lane has a real CLHEP `MixMaxRng`, set to the recorded state at the start of each call; a draw is a scalar call per active lane;
- a branch that lanes take differently is computed on both sides with masks, and a loop runs until its last lane is done;
- table lookups read the recorded physics vectors with one gather per lane.

The scheduler holds the four call streams of four events. In each round it takes the call type that is next in most streams, runs it for those lanes, and masks the others. It reads the state of each lane from the records into vector form, and writes it back after the call. These loads, stores, masks and engine switches are part of the measured time.

Checks for every call: the outputs and the engine state at exit equal the record bit for bit, in both replays.

Timing: a regular-queue job on one node. The replay runs on 64 cores at once, one copy per physical core, so that the node is loaded as in production. Scalar and vector runs alternate five times; the median counts. The scalar time per call is compared with Geant4's: the node-ms of the profile divided by the calls per event of the record.

### Budget

About 0.3 node-hours to build the recording Geant4 and record, about 0.1 to replay, of the 1.5 node-hours allowed. No dry runs on a login node: builds in the image only.

## Open points for the review

These were the open points before the review. The answers follow.

- The replay code re-expresses about 500 lines of Geant4 11.3.2 (`G4UrbanMscModel.cc`, `G4UniversalFluctuation.cc`, `G4UrbanFluctuation.cc`, `G4PhysicsVector`) in lane form. The repository does not take copies of Geant4 source. The proposal is to keep that code as a Geant4 patch that adds new files, as the lab keeps all its changes to Geant4, and not as files of this repository.
- Whether four events in step is a fair model of a real worker. The scheduler here assumes that the four events reach these calls at the same rate.

## Astra view

One round with Astra 6.3 on this page (`reviews/simd_events/design_review.txt` in the lab area). The answer was "RUN: yes", for a revised screen. Its points:

- Its prediction is lower than ours. Per call type it expects:

  | Call | Astra | Ours |
  |---|---|---|
  | `SampleScattering` | 1.35 | 1.5 |
  | `ComputeTruePathLengthLimit` | 1.05 | 1.2 |
  | Fluctuations | 0.90 | 1.1 |
  | Whole set | 1.15 (0.95 to 1.4) | 1.3 (1.1 to 1.6) |

  Its saving is about 1.4 node-ms per event.
- Stop early. Time `SampleScattering` with full lanes first, and work out the best case for the whole set before building the rest.
- The denominator must count every call of whole events. A cap of 300,000 calls per event gives too few. The recorded calls should be windows spread through each event, and calls of other particles must be excluded or covered.
- `G4Exp` takes a truncation minus the sign bit of the argument rounded to float. A vector floor gives other bits. AVX2 has no general conversion between doubles and 64-bit integers.
- `G4RandGauss` is `RandGaussQ`: one uniform and a table in float. Call it per lane with the lane's engine.
- The record needs the outputs that an early return leaves as they were, such as the proposed direction, and the engine state after the call.
- Time the restore of the engine states and the check of the outputs apart from the timed calls.
- A patch with new files that hold re-expressed Geant4 code still puts that code in the repository. Keep the notices of Geant4 and of the maths library.

## Revised design

Written on 2026-12-12, after the review and before the job.

### First step: SampleScattering only

The job first times `SampleScattering`. It is half of the replayable time (5.9 of 11.7 node-ms). Astra and we both expect it to give the largest speedup of the three. What it must reach for the whole set to reach 1.4 depends on the other two:

| Other two calls at | `SampleScattering` must reach |
|---|---|
| our central predictions (1.2 and 1.1) | 1.77 |
| the upper ends of our ranges (1.5 and 1.4) | 1.35 |

The rule, fixed now:

| `SampleScattering`, 4 lanes against scalar | Next |
|---|---|
| below 1.35 | stop: the gate cannot be met; write it up |
| 1.35 to 1.77 | stop and write it up; the gate needs the other two above our central predictions, and the coordinator decides |
| 1.77 or more | report; the other two calls only with the coordinator's OK |

Our prediction for this step is still 1.5, with a range of 1.2 to 2.0. Astra's is 1.35. Both fall in the first two rows.

### Recording without a Geant4 build

The official build links with `-Bsymbolic-functions`, but these calls go through virtual functions of the model. A capture library (`bench/msc`, like the Bertini capture) swaps, at the start of each worker run, the pointer to the virtual table of every `G4UrbanMscModel` and `G4UrbanFluctuation` for that of a derived class without data members. The derived class counts the calls of each event (`ComputeTruePathLengthLimit`, `SampleScattering`, `SampleFluctuations`, `SampleGlandz`, e- and e+ apart from other particles) and forwards each call once to the original. It draws no random number. The official build is used as it is.

With `record=`, `SampleScattering` of e- and e+ also writes whole windows of 2048 consecutive calls, chosen by a hash of run seed, event and window, so the windows are spread through each event. A record holds:

- the model members that the call reads, the direction before the step, and the flags (positron correction, lateral displacement, displacement algorithm);
- the energy at the end of the step and the transport mean free path there. The capture computes them before the call with the same model functions and arguments, so the caches of the energy-loss process end in the same state;
- the members the call may write, and the proposed direction, at entry;
- the state of the engine before and after the call (the 38 words of `MixMaxRng::put()`);
- every output: the displacement, the proposed direction and the five members written.

The members are private; the capture reads them by including `G4UrbanMscModel.hh` with `private` defined as `public`, after the headers it depends on. Sixteen golden events run with one thread each, without and with the recording, and must be bit-identical.

The table lookups enter the replay as values, in both versions. They stay out of the speedup and count as 1.0 in the conversion to node-ms.

### Replay

The code is a Geant4 patch, `stack/patches/geant4/screen/urban-msc-lanes.patch`. It adds `G4UrbanMscLanes.hh` with the notices of Geant4 and of the maths library. It sits in a subdirectory so that the official build, which applies `stack/patches/geant4/*.patch`, does not take it. The header has two versions of the code after the lookups:

- a scalar version with the branches of Geant4, built with the official target flags (`-O3 -march=x86-64 -mtune=generic`);
- a 4-lane version, built with `-mavx2 -mno-fma`. `G4Log` and `G4Exp` are ported operation by operation, including the truncation of `G4Exp`. Both sides of a branch are computed with masks. Draws, `sin`, `cos` and `RandGaussQ` run per lane, in the order of the scalar code.

Both are built without contraction of multiply-add. The windows are dealt to four streams. In the 4-lane driver each lane takes the next call of its stream. A call that returns before `SampleCosineTheta` finishes at once in scalar code, as in Geant4, and the lane takes the next call. The four lanes run together when all hold a call.

The replay works in blocks of 1024 calls. It sets the engines and results, runs the block, and compares every output and engine state with the record. Only the run of the block is timed. A single copy checks the whole corpus in each version first. Then 256 copies, one per logical CPU, and then 128, run scalar and lanes in turn three times. The median ns per call counts. The scalar time is also compared with Geant4's, from the profile and the call counts of the record.

### Budget

One job of at most 0.4 node-hours: build, two pools of 16 events, the corpus, the check and the timing. Expected about 0.25.

## Result: stop

The full code is in tag `stop/simd-events`. Main keeps this page, the results and `bench/msc`. The lane patch (`stack/patches/geant4/screen/urban-msc-lanes.patch`), the job script (`bench/jobs/msc_screen_node.sh`) and the `--msc-capture` option of `stack/ddsim_golden.py` are only in the tag, and `bench/msc/build.sh` stops with a message without them.

Job 63077988 ran the first step on one node in 10 minutes. With the first try (63077823), which stopped at the build, it used 0.24 node-hours. The results are in `results/simd-events-2026-12-12/63077988`. The corpus (129 MB) is kept with its checksum in `$PSCRATCH/geant5_wp9/msc_corpus/63077988`.

`SampleScattering` in 4 lanes is 1.30 times faster than scalar with the node full. That is below 1.35, so by the rule above the gate of 1.4 cannot be met. The other two calls and any integration are not started.

### Checks

- With the recording on, the 16 golden events are bit-identical to those without it.
- The corpus holds 185,037 calls in 91 windows from all 16 events. The replay uses 174,080 of them, the whole blocks of four streams.
- Every replayed call gives the recorded displacement, direction, members and engine state, bit for bit, in both versions. This holds in the single-copy check and in all 2,304 timed copies.
- 0.01% of the calls return before `SampleCosineTheta`, so the lanes were 99.99% full. The rate is not limited by empty lanes.
- All calls use the 1996 displacement algorithm. 24% are positrons with the positron correction.

### Speed

Median ns per call over the copies, median of three runs:

| Copies at once | Scalar | 4 lanes | Speedup |
|---|---|---|---|
| 1 (check run) | 309.7 | 230.1 | 1.35 |
| 128, one per core | 374.2 | 290.7 | 1.29 |
| 256, one per logical CPU | 533.2 | 410.7 | 1.30 |

The three runs of each line differ by up to 10%. Paired run by run, the speedup lies between 1.22 and 1.35.

### Against Geant4

The record counts 2.76 million `SampleScattering` calls of e- and e+ per event, and 3.36 million step limits and 2.84 million fluctuations. In the profile `SampleScattering` takes 5.95 node-ms per event, of which 0.31 are in `GetEnergy`. That gives Geant4 about 520 to 550 ns per call on a full node of 256 threads. The scalar replay takes 533 ns, so it is as fast as Geant4's own calls, and the speedup holds against either.

### What it means

The saving of `SampleScattering` at 1.30 is about 1.3 node-ms per event, before any cost of running four events in step. For the whole set to reach 1.4, the other two calls would need speedups that neither prediction expects. At the upper ends of our ranges the set reaches 1.37. At our central values it reaches 1.22.

Compared with the predictions, `SampleScattering` came in below ours (1.5) and close to Astra's (1.35). Bit identity held as predicted, including `G4Exp`, `G4Log`, the per-lane `libm` calls (`sin`, and `sincos` where the compiler combined them) and `RandGaussQ`. My guess is that the parts that stay scalar limit the gain; this job did not measure it. They are the draws, the `libm` calls and the packing of four records.
