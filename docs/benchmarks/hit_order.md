# The order of endcap hits depends on heap addresses

WP2. Measured on 2026-12-09 in the pinned image on Perlmutter CPU nodes. A finding from the build-level work
([page](build_level.md)): the stock image build writes the hits of the endcap tracker collections in an order that
depends on where the heap places a few objects. With another allocator the same hits come out in another order.
Result files are in `results/build-level-2026-12-09/62922744/` and `62924947/`.

## What we saw

The TBB allocator of the image (`libtbbmalloc_proxy.so.2` in `LD_PRELOAD`) is 4% faster than glibc's and fails the
bitwise gate. Job 62922744 ran the gate pools on the stock image build with and without it, each 32 one-thread
processes x 8 golden events with the same seeds.

| Stock image build, glibc against TBB allocator | Result |
|---|---|
| CPU of the event loop, paired, log ratio | -0.0434 (0.0013) |
| Summed peak RSS of the pool (GiB) | 61.0 and 58.5 |
| Bitwise gate | different in all 256 events |
| Collections that differ | the four endcap tracker collections and their particle links |
| Collections that agree bit for bit | the other 29 |

`bench/gate/unordered.py` compares the tracker hits without regard to their order. A hit is the row of all stored
fields plus its link to the particle; the hits of a collection are sorted by cell id and then by every other
field, and the sorted lists are compared bit for bit.

| Collection | Events | Hits | Events that differ in order | Events that differ after sorting | Ordered mismatches that are two blocks swapped |
|---|---|---|---|---|---|
| PixelEndcapReadout | 256 | 122,710 | 256 | 0 | 256 |
| ShortStripEndcapReadout | 256 | 178,658 | 256 | 0 | 256 |
| LongStripEndcapReadout | 256 | 151,846 | 256 | 0 | 256 |
| MuonEndcapHits | 256 | 818,412 | 254 | 0 | 254 |
| the four barrel collections | 256 each | 648,475 | 0 | 0 | |

The hits are the same in every event. Where the order differs, it is always the stock order with one leading
block moved to the end. In the one event we looked at by eye, for PixelEndcapReadout and
MuonEndcapHits, the two blocks are the hits at negative and at positive z. The strip collections and the other
events were not looked at this way.

## Where it comes from

What the source says:

- In the ODD the two endcaps of a subdetector are two detectors with one readout. `OpenDataPixels.xml` has
  `PixelEndcapN` and `PixelEndcapP`, both with `readout="PixelEndcapReadout"`.
- `Geant4DetectorSensitivesConstruction::constructSensitives` creates the Geant4 sensitive detectors, and attaches
  their volumes, in a loop over `Geant4GeometryInfo::sensitives`. That is a `std::map` with the
  `SensitiveDetector` handle as key, and a handle compares by the address of its object (`Handle.h`,
  `operator<`). The loop therefore runs in the order of the heap addresses of these objects.

We did not trace how the hits of two sensitive detectors reach one collection in the output. The proposed
mechanism is that they are appended in the order in which the detectors were created. The test below is the
evidence for it.

Job 62924947 tested this with a patch that runs the loop in the order of the detector names
(`bench/jobs/ordertest/sd-construction-by-name.patch`, on the combined exact build). The patch moves the
creation of each sensitive detector, with the attachment of its volumes, into name order. It keeps the address
order inside each set of volumes. It is a test patch: two detectors with the same name would collapse into one,
which a version for production must not allow.

| Comparison, 256 golden events, one thread | Bitwise | Without regard to order |
|---|---|---|
| name order under glibc against name order under the TBB allocator | identical | same hits |
| name order against the combined exact build, both under glibc | different | same hits; MuonEndcapHits and its particle links in another order in 254 events, the other seven collections in the same order |

With the name order the output is the same under the two allocators in this test. Against the present output
the name order changes one tracker collection, MuonEndcapHits, and its particle-link collection. In the one event we looked at, stock has the positive muon
endcap first and the negative pixel endcap first.

## What it means

- The order of the endcap hits in the stock output is not fixed by the code. A change that moves these objects
  relative to each other can swap the endcap blocks without touching the physics, and the bitwise gate then
  reports a difference: in all 256 events for stock under the TBB allocator, in 254 for the name order.
- The candidates that passed the bitwise gate did not trigger it: the three exact patches, the link options, LTO
  with link options, the profile-guided build, BOLT and the preloaded TLS variant. The TBB allocator did.
- Under the TBB allocator the image build does not pass the bitwise gate as it stands. Other allocators are not
  tested.

## Options

1. Impose the name order in `constructSensitives` (the test patch). The output then differs from the image build
   in the order of MuonEndcapHits and holds the same hits. It would need a decision that this counts as exact, and
   a new reference for the bitwise gate.
2. Impose an order that reproduces the present one for the ODD. That keeps the gate reference, and it writes an
   accident of the heap into the code; we did not try it.
3. Leave the build as it is and compare the endcap collections without regard to order when an allocator is
   tested. The gate then has two modes.

With option 1 the TBB allocator becomes a candidate. Job 62924947, name order under both allocators:

| TBB allocator against glibc, name order | Value |
|---|---|
| CPU of the event loop, paired, log ratio | -0.0352 (0.0035) |
| Summed peak RSS of the pool (GiB) | 58.7 against 62.2 |

That is a screen on 256 events. It has no threaded gate and no long run.

## What was not checked

- Runs with threads.
- Other detectors than the ODD, and the calorimeter collections beyond the bitwise gate (they agree bit for bit
  in both jobs).
- Whether other address-ordered containers affect the output in other configurations. In these two jobs the
  test patch removes every difference between the two allocators.
- An upstream report. Decision 0006 keeps this in our repositories.
