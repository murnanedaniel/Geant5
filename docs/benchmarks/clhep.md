# CLHEP with the build flags of the stack

WP8, measured on 2026-12-09. CLHEP takes 5.6% of the event-loop CPU of the production stack
([profile](next_targets.md)) and comes prebuilt from the image. This page tests the same CLHEP source with the flags and
the profile guidance that Geant4 has ([build level](build_level.md)), and a small patch for the lookup of the random
engine (X30 in the [idea register](../ideas.md)).

## Result

- The rebuilt CLHEP with the patch saves 0.97% of the event-loop CPU (standard error 0.15%) in the one-thread screen.
- The limit set before the test was 1%, so the test stops here. The error does not exclude a saving just above the limit. There was no run at 16 x 16, neither for identity nor for
  timing, and the stack and the ledger stay as they are.
- The output of every arm is bit-identical to the stack on 256 golden events and all collections, with one thread.

| Arm | Log ratio to the stack (s.e.) | Identity, one thread, 256 events |
|---|---|---|
| CLHEP with the flags of the stack and its own profile | -0.0054 (0.0015) | bit-identical |
| the same with the engine pointer per thread | -0.0098 (0.0015) | bit-identical |
| the CLHEP of the image a second time | -0.0011 (0.0015) | bit-identical |

The ratio is the CPU time of the event loop, mean over 32 pairs of workers. Negative is faster. The last row is the
same build on both sides. Every arm kept its own set of cores, so the last row is one check of that placement and no
measure of its spread. The patch alone, second row against first, gives -0.0044 (0.0013). Job 62945241, one node, 11 minutes.

## Bound, stated before the test

Self time in the CLHEP library, from the call stacks of job 62944075:

| Part | % of event-loop CPU |
|---|---|
| random engine: `flat`, `iterate`, `flatArray`, `getTheEngine` | 3.3 |
| Gaussian transform | 0.7 |
| vectors and Lorentz boosts | 1.5 |
| library in total | 5.6 |

The thread-local lookup in the system loader adds at most 0.3. If the rest of the code
costs the same as before, the saving cannot exceed about 6%. The expectation was 1 to 2%.

## How the random numbers are drawn

| Per event, mean of 256 golden events | Million |
|---|---|
| `HepRandom::getTheEngine()` | 24.7 |
| `MixMaxRng::flat()` calls | 32.8 |
| `MixMaxRng::flatArray()` calls | 7.7 |
| numbers drawn in these arrays | 28.7 |
| numbers drawn in total | 61.5 |

- The engine is MixMax, the default of CLHEP 2.4.7.2. Our steering sets no engine type. Geant4 gives every worker
  thread its own engine, and DD4hep sets the seed at the start of each event.
- The image's `flatArray` has `flat()` inlined behind one comparison per number, so it makes no call per number.
- We did not try a buffer filled with `flatArray`. The engine already holds a block of 16 new numbers in its own state, so
  we expect little from a second one. A block outside the engine would have to be saved, restored and dropped at every new seed, or the sequence would change.

The counts come from a library that replaces these functions and passes the call on
(`bench/telemetry/count_engine.cpp`). They cover the whole process, start-up included. The numbers of the arrays are not
among the `flat()` calls: the machine code of the image's `flatArray` draws them inline. The count of Gaussian calls agrees, since
each of its 5.7 million calls needs one direct `flat()`, more than the 4.1 million that would be left otherwise.

## The two changes

- Flags: link-time optimisation, the link options of the stack, `initial-exec` thread-local storage and `-fprofile-use`. The
  profile is from 64 golden events that the screen does not use, the same ones that trained the Geant4 build. The target stays
  `-march=x86-64` and CLHEP keeps its own math flags, so there is no fast-math and no fused multiply-add.
- Patch `stack/patches/clhep/engine-pointer-per-thread.patch`: each thread keeps the pointer to its engine. In the image,
  `getTheEngine()` goes through a guarded static object and a thread-local lookup in the system loader on every call. The
  engine, its state and the sequence are unchanged. The measured build set the pointer after the old engine was released. The
  patch in the repository sets it before, so that an engine that asks for the current one while it is destroyed gets the
  new one, as in the image. This touches only the change of an engine, not the lookup. On this version we ran the ten checks
  of `bench/telemetry/test_engine_pointer.cpp`, with the same output as the image's CLHEP, and two golden events, bit-identical
  with one thread and with two. The screen was not repeated.

Geant4 and DD4hep are the same files in all arms. The rebuilt library has the same name and is preloaded, and the job checks
in the memory map of a worker that the CLHEP of the arm is the one in use.

## What was not checked

- Identity and timing with threads at 16 x 16.
- `flat()` inlined into Geant4. It would need a rebuild of Geant4 and a new training run, because the profile no longer
  fits the functions that draw numbers. We did not estimate its gain separately.
- The saving on a build whose other parts have become faster. CLHEP would then have a larger share.

If the sw recipe is rebuilt for other reasons, the flags and the patch are candidates to go in with it. They would first need
the identity gate and the timing at 16 x 16.

## Reproduce

```bash
# G5_PROD_DIR, G5_PROD_TAR, G5_PLUGIN_PATH: checkout, build and plugin of the stack; C_CLHEP_SRC: CLHEP 2.4.7.2
bench/jobs/clhep_node.sh <result dir> count build screen
```

Result files: `results/clhep-2026-12-09/`. The cost was 0.18 node-hours.
