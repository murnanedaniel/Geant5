# 0008: The order of hits within a collection is not part of the identity gate

Date: 2026-12-09. Decided by: Daniel Murnane (PI).

## Context

The order of endcap tracker hits in stock ddsim output changes with the memory allocator
([hit order](../benchmarks/hit_order.md)). On 256 golden events the hits and their particle links are the same,
and two blocks of each endcap collection are swapped. A patch that creates the sensitive detectors in name order
removes the dependence, and changes the order of one collection against the image build. Under the bitwise gate
neither the patch nor another allocator can count as exact.

## Decision

"Ordering is irrelevant." A change passes the identity gate when every collection holds the same hits with the
same content and the same particle links, in any order within the collection. `bench/gate/unordered.py` is the
check for this case. Collections that are not reordered are still compared bit by bit.

## Consequences

The name-order patch and the TBB allocator become candidates for the exact tier. Before either enters the
ledger we run the stages after Geant4 on the reordered input and require identical column hashes, since those
stages were only checked on input in the stock order.

## What would change our mind

A stage after Geant4, or a user of the dataset, whose result depends on the order of hits within a collection.
