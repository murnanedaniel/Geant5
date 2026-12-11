# 0009: Truth to the calorimeter entry is open; no fast or learned calorimeter; research budget lifted

Date: 2026-12-09. Decided by: Daniel Murnane (PI).

## Context

After the exact speedups the chain is at 285 node-ms per event against a budget of 36. A GPU node with EM
transport offloaded measured 266, limited by the GPUs and by the 64 host cores. Particles born on the GPU do not
reach the truth record. We asked what the dataset may give up.

## Decision

1. Truth record. "I think we should be open to only particle truth that enters the calorimeter. At least to
   understand the timing impact of that choices (also for cpu version)". We measure the cost and the saving of a
   truth record that stops at the calorimeter entry, on the CPU and on the GPU route. Adopting it for the dataset
   is a later decision, made on those numbers.
2. Calorimeter. "You may not use fast or learned calo sim." Every calorimeter hit comes from full transport.
   Parametrised showers, frozen showers and generative models are out of scope.
3. GPUs may be used.
4. Research runs are no longer capped at 500 node-hours (this replaces the limit in decision 0004). Reviewer
   time (Astra, Carbon, Neon) is not capped. We still keep the tally.
5. The search for speedups is to be broad: the literature and code bases of physics and computing, with each
   idea written down, ranked and tested in the same way as the work so far.

## Consequences

An idea register (`docs/ideas.md`) lists every candidate with its source, expected gain, tier (bit-identical,
content-identical, gate) and test. The 10,000 node-hours for production and the 36 node-ms budget are unchanged.

## Outcome for the truth record

Date: 2026-12-10. Decided by: Daniel Murnane (PI): "If it doesn't save cpu time, don't bother."

The truth record stays as it is. On the CPU the shorter record gave no resolved saving of Geant4 time. It would remove 73% of the
particles and make the published truth tables about half as large ([measurement](../benchmarks/calo_truth.md)). We don't build it for the dataset.
The GPU route would need such a record, and that route is stopped ([two passes](../benchmarks/gpu_two_pass.md)).

## What would change our mind

A measured loss for users of the dataset from the shorter truth record. For the outcome above: a resolved saving of CPU time, or work on the GPU route again.
