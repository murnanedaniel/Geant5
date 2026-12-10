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

## After decision 0008: the name order in the stack

[Decision 0008](../decisions/0008-hit-order.md) takes option 1: the same hits in another order within a
collection pass the identity gate, and `bench/gate/unordered.py` is the check. The decision asks for the stages
after Geant4 to be run on reordered input before the patch or the allocator enters the ledger.

### The patch

`stack/patches/dd4hep/sd-construction-by-name.patch` is the version for the stack. `constructSensitives` collects
pointers to all entries of the map, sorts them by detector name with a stable sort and loops over them. Every
entry is kept, and entries with the same name stay in the order of the map. `stack/build_dd4hep.sh` applies it
with the other patches. In `bench/jobs/buildopt_role.sh` it is a candidate (variant `nameorder`), so that the
combined exact build stays the reference of the earlier jobs. The same change is pull request 5 on the
`colliderml` branch of `murnanedaniel/DD4hep`.

| Name order (`nameorder`) against the combined exact build, 256 golden events | Job | Bitwise | Without regard to order |
|---|---|---|---|
| One thread | 62927008 | different | same hits; `MuonEndcapHits` in another order in 254 events |
| 16 processes x 8 threads, both on the seeding patch | 62925996 | different | the same |
| CPU of the event loop, paired, log ratio | 62927008 | +0.0010 (0.0014) | |

The result is that of the test patch: one collection changes its order once, and no other collection changes.

### The stages after Geant4 on reordered input

Job 62927008 ran tracking, Pandora, the tables and packaging on two inputs: the name-order output and the
stock-order output of the same 256 events (`bench/jobs/order_chain.sh`). Each arm is 32 runs of 8 events with
the v23 configuration and the same seeds. `bench/chain/fingerprint.py` hashes every branch and column in event
order.

| Output | Files per arm | Differ in content |
|---|---|---|
| Tracking: measurements, particles, tracks, truth tracks, vertices, performance files, hit and track tables | 480 | 0 |
| Pandora tables: calorimeter cells, clusters, particle-flow objects | 96 | 0 |
| Truth tables: particles, generator particles | 64 | 0 |
| Published parquet (ten tables, tracker simhits among them) | 10 | 0, all byte-identical |
| `sim_with_tracks.root`, `reco_edm4hep.root` | 64 | 64 |

The two files that differ carry the Geant4 collections through. What differs in them is what differs in the
input: `MuonEndcapHits` and its particle links, the wall-clock time stamp of the event header and the run
metadata string. `bench/chain/order_verdict.py` checks every differing item of every file against that list, the
file inventory of both arms, and that every stage ended well for every run. Job 62927008 passes it. The event
numbers of all 64 rewritten inputs are those expected for each run (checked afterwards from the files). The
tracks in the two files agree, and the muon hits are not in the published tables.
Of the 160 parquet tables that tracking writes per arm, 95 are not byte-identical and agree in content. The
tracking stage writes rows in completion order, as [the chain page](chain.md) describes.

Two earlier attempts of this check failed for reasons that have nothing to do with hit order. We keep them as
notes on the method:

- Job 62925996 used the threaded pools. A threaded run stores events in completion order, and tracking numbers
  and seeds events by entry. 298 of 362 files differed, the published truth particle table among them.
- Job 62926680 used the one-thread pools as written. The serial run manager stores every event twice (issue 5).
  The 480 standalone tracking files were identical. The tracks inside `sim_with_tracks.root` and
  `reco_edm4hep.root` differed; with two entries per event number the fingerprint cannot put entries in a common
  order, and we draw no conclusion about the stages from this run. The tables stage stopped with `EventHeader.eventNumber is not
  unique; cannot map events`.

`bench/chain/unique_events.py` now rewrites each input with every event once, in event-number order, for both
arms.

### Name order and TBB allocator on the profile-guided build

Job 62927634. The full stack is the profile-guided build with LTO and link options, `initial-exec` TLS with the
Geant4 libraries preloaded, the name-order patch, and the TBB allocator preloaded (variant
`pgo-tlsp-name-tbbmalloc`).

| Comparison, 256 golden events | Layout | Bitwise | Without regard to order |
|---|---|---|---|
| full stack against `nameorder` (glibc, image flags) | 16 x 8 threads, seeding patch | identical | same hits |
| `nameorder` against the combined exact build | 16 x 8 threads, seeding patch | different | same hits; `MuonEndcapHits` in 254 events |
| full stack against profile-guided with TLS preload | one thread | different | same hits; `MuonEndcapHits` in 254 events |

With the patch in place, the full stack against the name order on the combined build is bit-identical at 16 x 8
on these 256 events. With one thread the two name-ordered profile-guided variants each differ from the
profile-guided build in `MuonEndcapHits` and its links only, in the same 254 events; they were not compared
with each other directly. The timing
of this stack is on [the build-level page](build_level.md).

## What was not checked

- Runs with threads, for the stock build under the TBB allocator. The name order has its threaded gate above.
- Other detectors than the ODD, and the calorimeter collections beyond the bitwise gate (they agree bit for bit
  in both jobs).
- Whether other address-ordered containers affect the output in other configurations. In these two jobs the
  test patch removes every difference between the two allocators.
- An upstream report. Decision 0006 keeps this in our repositories.
