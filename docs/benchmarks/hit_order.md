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

| Collection | Events | Hits | Events that differ in order | Events that differ after sorting | Of those in order, two blocks swapped |
|---|---|---|---|---|---|
| PixelEndcapReadout | 256 | 122,710 | 256 | 0 | 256 |
| ShortStripEndcapReadout | 256 | 178,658 | 256 | 0 | 256 |
| LongStripEndcapReadout | 256 | 151,846 | 256 | 0 | 256 |
| MuonEndcapHits | 256 | 818,412 | 254 | 0 | 254 |
| the four barrel collections | 256 each | 648,475 | 0 | 0 | |

The hits are the same in every event. Where the order differs, it is always the stock order with one leading
block moved to the end. In the one event we looked at by eye the two blocks are the hits of the negative and of
the positive endcap.

## Where it comes from

In DD4hep the two endcaps of a subdetector are two sensitive detectors that write into one collection.
`Geant4DetectorSensitivesConstruction::constructSensitives` creates the Geant4 sensitive detectors in a loop over
`Geant4GeometryInfo::sensitives`. That is a `std::map` with the `SensitiveDetector` handle as key, and a handle
compares by the address of its object (`Handle.h`, `operator<`). The loop therefore runs in the order of the
heap addresses of these objects, and the hits of the two endcaps reach the collection in that order.

Job 62924947 tested this with a patch that runs the loop in the order of the detector names
(`bench/jobs/ordertest/sd-construction-by-name.patch`, on the combined exact build).

| Comparison, 256 golden events, one thread | Bitwise | Without regard to order |
|---|---|---|
| name order under glibc against name order under the TBB allocator | identical | same hits |
| name order against the combined exact build, both under glibc | different | same hits; MuonEndcapHits in another order in 254 events, the other seven collections in the same order |

With the name order the output no longer depends on the allocator in this test. Against the present output the
name order changes one collection, MuonEndcapHits. In the one event we looked at, stock has the positive muon
endcap first and the negative pixel endcap first.

## What it means

- The stock output is reproducible as long as the allocator and the sequence of allocations before the geometry
  conversion stay the same. A change that moves these objects can swap the endcap blocks without touching the
  physics, and the bitwise gate then reports a difference in every event.
- No candidate of the exact or build-level work has triggered it so far: all of them passed the bitwise gate.
- An allocator other than glibc's cannot pass the bitwise gate against the image build as it stands.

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

- Runs with threads. Each worker thread constructs its sensitive detectors from the same map, so the same order
  is expected in every thread; that is not tested.
- Other detectors than the ODD, and the calorimeter collections beyond the bitwise gate (they agree bit for bit
  in both jobs).
- Whether other address-ordered containers affect the output in other configurations. In these two jobs the
  sensitive-detector order accounts for every difference.
- An upstream report. Decision 0006 keeps this in our repositories.
