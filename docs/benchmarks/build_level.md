# Build-level speedups of Geant4 and DD4hep

WP2. Measured on 2026-12-09 in the pinned image on Perlmutter CPU nodes. The telemetry page shows about half of
the cycles stalled on instruction fetch, so this page tests changes to how the code is compiled, linked and laid
out, with the source unchanged. Every candidate starts from the combined exact build
([page](exact_combined.md)): Geant4 11.3.2 and DD4hep `a3fdbc43` with the three patches of `stack/patches`. Result
files are in `results/build-level-2026-12-09/`.

## What the image build uses

Read from the Spack records in the image (`.spack/spack-configure-args.txt`, `spack-build-env.txt`) and from the
libraries.

| Setting | Image build |
|---|---|
| Compiler | GCC 13.3.0, GNU ld 2.42 |
| Build type | Release (Geant4 adds `-O3 -fno-trapping-math -ftree-vectorize -fno-math-errno`) |
| Target | `-march=x86-64 -mtune=generic` |
| Link-time optimisation, profile guidance | none |
| Calls between functions of one library | through the PLT (`libG4processes.so` has 10,046 PLT slots) |
| Thread-local storage of Geant4 | `GEANT4_BUILD_TLS_MODEL=global-dynamic` |
| Tools in the image | no `llvm-bolt`, no jemalloc or tcmalloc; the TBB allocator (`libtbbmalloc_proxy.so`) is there |
| Huge pages on the compute nodes | transparent huge pages `always` for anonymous memory; none for library text |

No candidate below changes `-march`, `-ffp-contract` or the math flags, except the two labelled `znver3`. Without
FMA instructions in the target the compiler cannot fuse a multiply with an add, which is the usual way a rebuild
changes rounding, so identical output is expected and the gates test it.

## Method

`bench/jobs/buildopt_role.sh` builds the variants of `bench/jobs/buildopt_variants.sh` and runs them side by side
on one node, on interleaved cores, as in the exact pages:

| Step | Layout of each pool | Events | What is compared |
|---|---|---|---|
| Timing screen and one-thread gate | 32 one-thread processes x 8 events | golden events 0 to 255 | every event and collection (`bench/gate/bitwise.py`); CPU time of the event loop paired by worker (`bench/paired_timing.py`) |
| Threaded gate | 16 processes x 8 threads x 16 events | golden events 0 to 255 | every event and collection, on DD4hep builds that also carry the per-event seeding patch of issue 10 |
| Long run | 16 processes x 8 threads x 1,024 events, seed 3001 | all golden events in every process | the ledger figure; one build per node, with the combined build and the stock image build on other nodes of the same job |

A comparison counts only if all workers of both pools ended without error and 256 events were compared. Builds
are stored as tar files and reused between jobs, keyed by a checksum of sources, patches, build scripts and
flags.

## Screen of the candidates

The log ratio is candidate over reference, CPU time of the event loop, mean over 32 workers with its standard
error. Negative is faster.

| Candidate | Reference | Log ratio (s.e.) | One thread | 16 x 8 | Job |
|---|---|---|---|---|---|
| LTO alone | combined | +0.0088 (0.0019) | identical | | 62921184 |
| link options | combined | -0.0213 (0.0013) | identical | | 62921184 |
| link options | combined | -0.0151 (0.0012) | identical | identical | 62922401 |
| LTO with link options | combined | -0.0683 (0.0024) | identical | | 62921184 |
| LTO with link options | combined | -0.0609 (0.0012) | identical | identical | 62922401 |
| profile-guided | LTO with link options | -0.1074 (0.0017) | identical | identical | 62922672 |
| TLS `initial-exec` | LTO with link options | does not load | | | 62922672 |
| TLS `initial-exec`, Geant4 preloaded | LTO with link options | -0.0166 (0.0019) | identical | | 62922672 |
| TLS `initial-exec`, Geant4 preloaded | LTO with link options | -0.0277 (0.0017) | identical | identical | 62923253 |
| BOLT base | LTO with link options | -0.0069 (0.0014) | identical | identical | 62923594 |
| BOLT on the Geant4 libraries | LTO with link options | -0.0434 (0.0014) | identical | identical | 62923594 |
| BOLT base, profile-guided | profile-guided | +0.0038 (0.0012) | identical | identical | 62924166 |
| BOLT, profile-guided | profile-guided | -0.0079 (0.0013) | identical | identical | 62924166 |
| TLS `initial-exec`, preloaded, profile-guided | profile-guided | -0.0347 (0.0012) | identical | identical | 62924166 |
| TBB allocator preloaded | combined | -0.0369 (0.0013) | different | | 62921184 |
| `-march=znver3` | LTO with link options | +0.0075 (0.0064) | different | | 62924497 |
| `-march=znver3 -ffp-contract=off` | LTO with link options | +0.0167 (0.0015) | identical | | 62924497 |

The candidates:

- LTO: `-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON` for Geant4 and DD4hep. It acts inside each shared library.
- Link options: `-fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt` at compile time and
  `-Wl,-Bsymbolic-functions` at link time. A call inside a library is bound when the library is linked, and a
  call between libraries goes through the GOT without a PLT stub.
- Profile-guided: LTO with link options, built with `-fprofile-use` from the profile of an instrumented build
  (`-fprofile-generate -fprofile-update=atomic`). The training run is 32 one-thread processes on golden
  events 512 to 575, which the gate and the screen do not use.
- TLS `initial-exec`: `-DGEANT4_BUILD_TLS_MODEL=initial-exec`, and `-DDD4HEP_IGNORE_GEANT4_TLS=True` because
  DD4hep refuses such a Geant4 at configure time.
- BOLT: `llvm-bolt` 18.1.8, built in the image from the LLVM source (`bench/jobs/boltbuild_role.sh`). The base is
  the build relinked with `-Wl,--emit-relocs` and compiled with `-fno-reorder-blocks-and-partition`. The Geant4
  libraries are instrumented, run on the training events, and rewritten with `-reorder-blocks=ext-tsp
  -reorder-functions=hfsort -split-functions -split-all-cold`. All 31 libraries were instrumented and 26 were
  rewritten. For the other five the training run wrote no profile file (`bolt_libs.txt`), and they stay as built.
- TBB allocator: `libtbbmalloc_proxy.so.2` of the image in `LD_PRELOAD`, under the combined build.
- `znver3`: LTO with link options for the instruction set of the nodes, once as the compiler does it and once
  with the fusing of multiply and add forbidden.

What the screen says:

- LTO alone is 0.9% slower. With the link options it saves 6 to 7%, three to four times what the link options
  save alone. GCC does not optimise across the exported functions of a shared library while they may be
  interposed, so LTO has little to work on until interposition is switched off.
- Profile guidance saves a further 10% and is the largest single step.
- BOLT, base build and rewrite together, saves 4.2% against LTO with link options and 0.8% against the
  profile-guided build. The rewrite alone, against its own base, is 3.6% and 1.2%. The profile-guided compiler
  already lays the code out by the same kind of profile, so the extra tool is not worth carrying.
- The `initial-exec` model only loads when the Geant4 libraries are preloaded. Loaded the usual way, every
  worker stops with `libG4particles.so: cannot allocate memory in static TLS block`. Preloaded, it saves 2 to 3% and passes both gates. The
  model and the preloading are not separated in this test.
- The TBB allocator is 3.6% faster and lowers the summed peak RSS of the pool from 62.3 to 58.7 GiB, and it fails
  the bitwise gate. The events differ in the four endcap tracker collections and their particle links only. For
  the image build under the same allocator (job 62922744) a comparison without regard to order finds the same
  hits in every event ([hit order](hit_order.md)).
- `-march=znver3` gives no gain here. As the compiler does it the output differs in all 256 events, as expected. The
  pairs still have the same input events and seeds, but the simulated tracks diverge, so the timing error is
  larger. Without the fusing the output is identical in the one-thread gate and the build is 1.7% slower.

The first job (62921184) reached its time limit on the node of the two LTO pools after the fingerprints were
written. Their comparisons were made afterwards on the login node from the files of the job (`offline_*` in its
result directory; 256 events compared in each), and job 62922401 repeated the gate inside the job. LTO alone has
the offline comparison only.

Huge pages for library text have low priority on this build. The compute nodes offer no direct route: file-backed huge
pages are not in the kernel configuration and the hugetlbfs pool is empty. What remains is a preload library that
copies the text to anonymous memory. Job 62934404 counted instruction TLB misses in the event loops of a full node
(16 x 8, profile-guided build with TLS preload). There are 0.68 misses served by the second level and 0.006 page walks per 1,000
instructions. At an assumed 7 and 30 cycles each, that is 0.8% of the cycles. This is an estimate of the cost, and the
part that huge pages would remove is not measured. The counts are in
`results/build-level-2026-12-09/62934404/`, the rates from `bench/itlb_rates.py`.

Not tried: static Geant4 libraries (DD4hep loads Geant4 from several plugin libraries, which would each carry a
copy), and prelinking.

## LTO with link options: long run

Job 62923237 ran the long run of four builds at once, one node each. The fourth is the profile-guided build,
which has its own section below.

| Build (job 62923237) | Events per node-hour, outer | node-ms per event | In the event loops | CPU-s per event (loop) | Peak of the summed worker RSS (GiB) |
|---|---|---|---|---|---|
| stock, image build | 13,692 | 262.9 | 14,249 | 31.26 | 91.0 |
| combined exact build | 14,715 | 244.7 | 15,228 | 29.23 | 99.7 |
| LTO with link options | 16,039 | 224.5 | 16,430 | 27.05 | 98.2 |

LTO with link options needs 8.3% fewer node-ms per event than the combined build of the same job, and 7.5% less
CPU per event in the loop. Against the stock run of the same job it is 14.6% fewer node-ms. This is one long run
per build on separate nodes; single pairs have scattered by 1 to 3% in the exact jobs. The two screens (5.9% and
6.6% of loop CPU) are the measure of the effect, and the long run is the ledger figure. The summed peak RSS is 1.5 GiB below that of the combined build.

Identity against the combined build, 256 golden events and 37 collections:

| Check | Job | Result |
|---|---|---|
| One thread | 62921184, 62922401 | identical |
| 16 x 8 threads, both sides on the seeding patch | 62922401 | identical |

The combined build is bit-identical to the image build with one thread ([page](exact_combined.md)). The long
run itself gives the throughput. It is not an identity check: without the seeding patch a run with threads is
not reproducible (issue 10).

## Profile-guided build: long run

The profile-guided build is LTO with link options compiled with the profile of a training run. Job 62922401
built the instrumented variant and ran it on golden events 512 to 575, in one-thread processes. The profile is
3,545 files in one tar file, with the checksum in `profile.txt` of that job. Job 62922672 built with it
and ran both gates against LTO with link options. Job 62923237 ran the long run on a fourth node, next to the
three builds of the table above.

| Build (job 62923237) | Events per node-hour, outer | node-ms per event | In the event loops | CPU-s per event (loop) | Peak of the summed worker RSS (GiB) |
|---|---|---|---|---|---|
| combined exact build | 14,715 | 244.7 | 15,228 | 29.23 | 99.7 |
| LTO with link options | 16,039 | 224.5 | 16,430 | 27.05 | 98.2 |
| profile-guided | 18,337 | 196.3 | 18,768 | 23.74 | 99.2 |

| Profile-guided against | node-ms per event | CPU per event in the loop |
|---|---|---|
| LTO with link options | -12.5% | -12.3% |
| combined exact build | -19.8% | -18.8% |
| stock image build | -25.3% | -24.1% |

In the screen the profile-guided build used 10.2% less loop CPU than LTO with link options (log ratio -0.1074,
standard error 0.0017), on events the training did not see. In the long run it used 12.3% less, on one pair of
nodes. Every worker of the long run simulates all 1,024 golden events, and 64 of them are the training events. The summed peak RSS is within 1 GiB of the combined build.

Identity against LTO with link options, 256 golden events and 37 collections:

| Check | Job | Result |
|---|---|---|
| One thread | 62922672 | identical |
| 16 x 8 threads, both sides on the seeding patch; profile-guided Geant4, DD4hep without profile | 62922672 | identical |

In the threaded gate the Geant4 is the profile-guided one and the DD4hep is built without the profile: the
seeding patch changes the DD4hep source, and the profile belongs to the unpatched source.

What a profile-guided build asks of the recipe:

- GCC finds the profile of an object file by its path and checks it against the source. Here the instrumented
  build and the final build use the same source and build directories (`/tmp/g5src/bo-pgo-*` and
  `/tmp/g5build/bo-pgo-*`), the same compiler and the same patches, and the profile is unpacked into the build
  directory first. GCC can also relocate a profile (`-fprofile-prefix-path`), which we did not try. The recipe
  must check the checksum of the profile and that the files land next to the objects of both packages: with
  `-Wno-missing-profile` a build without any profile also succeeds.
- The profile is an input of the build, to be kept with its checksum. A new training run can give another
  profile and another binary. The gates here hold for this profile; a new one needs the two gates again (job
  62922672 built and gated in 15 minutes on one node).
- A change of the Geant4 or DD4hep source makes the profile stale for the changed functions.
  `-Wno-error=coverage-mismatch` turns the mismatch into a warning. We did not build or time with a stale
  profile, so the training should be repeated after a source change.
- The training sample is the golden unit ([page](golden_unit.md)). Bit identity and performance on other
  samples are not measured.

## Thread-local storage, BOLT: long run

Job 62924836 ran two survivors of the screen on top of the builds above, each on its own node next to the combined
build: `initial-exec` thread-local storage on the profile-guided build, with the Geant4 libraries preloaded, and
BOLT on the Geant4 libraries of LTO with link options.

| Build (job 62924836) | Events per node-hour, outer | node-ms per event | In the event loops | CPU-s per event (loop) | Peak of the summed worker RSS (GiB) |
|---|---|---|---|---|---|
| combined exact build | 14,642 | 245.9 | 15,203 | 29.32 | 99.0 |
| profile-guided, TLS `initial-exec`, Geant4 preloaded | 18,595 | 193.6 | 19,095 | 23.39 | 99.0 |
| BOLT on LTO with link options | 16,663 | 216.0 | 17,170 | 25.90 | 99.6 |

The combined build agrees with its run in job 62923237 to 0.5%. Against it in the same job the TLS variant uses
21.3% less node time. Against the profile-guided build of job 62923237 it is 1.4% faster, less than the 3.4% of
the screen; the two are in different jobs. BOLT on the profile-guided build gave 0.8% in the screen and was not
run long.

## Name order and the TBB allocator: long run

[Decision 0008](../decisions/0008-hit-order.md) lets the same hits in another order pass the identity gate. With
the name-order patch of `stack/patches/dd4hep` the TBB allocator no longer changes the output
([hit order](hit_order.md)). The full stack is the profile-guided build with `initial-exec` TLS and the Geant4
libraries preloaded, the name-order patch, and `libtbbmalloc_proxy.so.2` of the image preloaded.

Screen and gates, job 62927634, 256 golden events:

| Comparison | Log ratio (s.e.) | One thread | 16 x 8 |
|---|---|---|---|
| name order against profile-guided with TLS preload | +0.0052 (0.0013) | same hits, `MuonEndcapHits` reordered | |
| full stack against profile-guided with TLS preload | -0.0447 (0.0015) | same hits, `MuonEndcapHits` reordered | |
| full stack against the name-order patch on the combined build | | | identical |

Long run, job 62928027, one build per node:

| Build (job 62928027) | Events per node-hour, outer | node-ms per event | In the event loops | CPU-s per event (loop) | Peak of the summed worker RSS (GiB) | Peak node memory in use (GiB) |
|---|---|---|---|---|---|---|
| combined exact build | 14,982 | 240.3 | 15,304 | 29.10 | 98.5 | 133.2 |
| profile-guided | 18,230 | 197.5 | 18,640 | 23.89 | 100.6 | 136.3 |
| full stack | 19,403 | 185.5 | 20,004 | 22.25 | 65.3 | 99.4 |

| Full stack against | node-ms per event | CPU per event in the loop |
|---|---|---|
| profile-guided, same job | -6.0% | -6.9% |
| combined exact build, same job | -22.8% | -23.6% |
| stock image build, job 62923237 | -29.4% | -28.8% |

Against the profile-guided build of the same job the summed worker RSS falls by 35.3 GiB and the node's used
memory by 36.9 GiB, so the drop is not an artefact of how RSS is summed. The long run changes TLS, name order and
allocator together. In the one-thread screen the TBB allocator alone lowered the summed RSS from 61.6 to 57.8 GiB
for 32 processes; why the drop is larger with eight threads per process is not measured (glibc keeps several
arenas per process, which is one candidate). The role did not record the effective `LD_PRELOAD` or the loaded
libraries of a worker. The allocator was configured in the same preload list as the Geant4 libraries, which the
`initial-exec` build needs in order to start, but that does not show that the proxy loaded.

The name-order patch changes one DD4hep source file. The profile of job 62922401 belongs to the unpatched file,
and GCC warns about a coverage mismatch for four functions of that file only: `constructSensitives`, the
constructor, the destructor and the static initialiser. `constructSensitives` is called when the sensitive
detectors are built, before the event loop. The screen shows +0.5% for the name order on the profile-guided
build, at four standard errors, and +0.1% (0.14%) on the combined build. We did not retrain the profile with the
patch. A retrained profile would show whether the cost persists; it would not by itself separate a stale
profile from a change of code layout, since retraining can move code too.

Another allocator: the image has no jemalloc or tcmalloc, and we did not download either. The counts of
allocation calls give a scenario for the size of such a gain. With the exact patches two golden events make 8.46 million
calls, about 4.2 million per event. The TBB allocator already caches per thread, as jemalloc and tcmalloc do.
Suppose another allocator saved 10 ns per call against it. That is about 0.04 s per event, 0.2% of the loop
CPU of the full stack. Effects of
contention and memory locality are outside this estimate. We do not ask for either in the recipe on it.

## Thread layouts: long run

All long runs above use 16 processes of 8 threads, which leaves half of the hardware threads idle. Job 62934345
ran the profile-guided build with `initial-exec` TLS at four layouts, one per node. Every layout runs each of the
first 1,024 golden events 16 times, so the events per process fall as the number of processes grows. The processes are
not pinned to cores, as in the other long runs.

| Layout (processes x threads) | Events per process | Events per node-hour, outer | node-ms per event | In the event loops | CPU-s per event (loop) | Peak of the summed worker RSS (GiB) | Peak node memory in use (GiB) |
|---|---|---|---|---|---|---|---|
| 16 x 8 | 1,024 | 18,422 | 195.4 | 19,017 | 23.35 | 100.4 | 134.1 |
| 16 x 16 | 1,024 | 20,914 | 172.1 | 21,564 | 41.12 | 156.0 | 198.1 |
| 32 x 8 | 512 | 20,980 | 171.6 | 21,494 | 41.42 | 186.2 | 219.9 |
| 64 x 4 | 256 | 20,592 | 174.8 | 21,588 | 41.46 | 239.3 | 266.6 |

The three layouts that fill the node agree in the loop to 0.5%, so the choice between them is about memory and start-up.
The 16 x 16 layout gives 13.5% more events per node-hour than the present one. The summed RSS grows by
55.5 GiB. That layout needed the least memory of the three in this job. It is also the only one with the 1,024 events per
process that the ledger convention asks for, so it has the ledger row. Each layout ran once, on its own
node, so differences of 2% between the full layouts do not rank them. Fewer events per process also raise the share of
start-up in the outer rate. The run with
8 threads per process is 0.9% below the run of the same build in job 62924836.

### The full stack at 16 x 16

Job 62937844 ran the same comparison with the full stack of the section above, which adds the name-order patch and the TBB allocator. One node per layout, 1,024
events per process.

| Layout, full stack | Events per node-hour, outer | node-ms per event | In the event loops | CPU-s per event (loop) | Peak of the summed worker RSS (GiB) | Peak node memory in use (GiB) |
|---|---|---|---|---|---|---|
| 16 x 8 | 19,329 | 186.2 | 19,920 | 22.31 | 64.7 | 99.3 |
| 16 x 16 | 21,890 | 164.5 | 22,472 | 39.36 | 84.4 | 118.9 |

The observed gain is 13.3%, close to the one without the two additions, with one run per layout. Node time per event falls by 11.7%.
The second thread per core adds 20 GiB to the summed RSS here, against 56 GiB on the build without the additions. Name order and
allocator changed together, so this does not separate them. The run with 8 threads per process agrees with job 62928027 to
0.4%. The job recorded the preload list it asked for, with the allocator in it. Whether the workers loaded the
library was not checked.

The baseline page estimated 14% for hyperthreading from short runs on the stock build.

### Same events at every layout

Before the long run each node simulated golden events 0 to 255 at its layout, with the per-event seeding patch and
the same seed in all processes. The seed of an event then follows from its index in the input file of its process. The
two layouts with 16 processes cut the input the same way, so every event can be compared. The other two cut it into
shorter files, so only part of the events have the same seed. We compare those with `bench/gate/by_event_number.py`.
All 37 collections are compared bit for bit.

| Layout against 16 x 8 | Events with the same seed | Events that differ |
|---|---|---|
| 16 x 16 | 256 | 0 |
| 32 x 8 | 128 | 0 |
| 64 x 4 | 64 | 0 |

The full stack has the same gate between its two layouts: all 256 events are bit-identical.

The long runs use the DD4hep without the seeding patch, as all long runs on this page do. Their random streams depend
on which thread takes which event (issue #10), so they are not compared event by event.

## Change to the sw recipe

Nothing here is a new package. For the image, the Geant4 and DD4hep packages of the sw recipe would get:

- `CMAKE_INTERPROCEDURAL_OPTIMIZATION=ON`;
- `-fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt` in the C++ flags;
- `-Wl,-Bsymbolic-functions` in the shared and module linker flags.

For the profile-guided build the recipe adds `-fprofile-use -fprofile-correction -Wno-missing-profile
-Wno-error=coverage-mismatch` and unpacks the profile into the build directory first, with the conditions of the
section above.

For the full stack the recipe also builds Geant4 with `GEANT4_BUILD_TLS_MODEL=initial-exec` and DD4hep with
`DD4HEP_IGNORE_GEANT4_TLS=True`, applies `stack/patches/dd4hep/sd-construction-by-name.patch`, and the run sets
`LD_PRELOAD` to the Geant4 libraries and the TBB allocator proxy that the image already ships. With
`initial-exec` the Geant4 libraries cannot be opened with `dlopen` later in the run, so they must be preloaded.

`stack/build_geant4.sh` and `stack/build_dd4hep.sh` take these as `G5_CXX_FLAGS`, `G5_LD_FLAGS` and
`G5_CMAKE_EXTRA`; unset, they build as the image does. With `-Bsymbolic-functions` a library calls its own
functions directly, so a tool that replaces a Geant4 function by preloading another definition no longer
reaches the calls inside the library. Nothing in our chain does that.

## What was not checked

- Bit identity beyond the first 256 golden events.
- Physics lists other than `FTFP_BERT`, and samples other than ttbar without pile-up.
- The build time with LTO against without. Three builds at once on one node took about 9.5 minutes each,
  with LTO or without.
- Whether the gain holds for the libraries we did not rebuild (CLHEP, ROOT, podio and EDM4hep are those of the
  image).
