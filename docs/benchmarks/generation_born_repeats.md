# Generation: Born calls of the multichannel weights, and their exact repeats

The call-stack profile of the build before the Born screen (`generation_born_profile.md`) puts a quarter of the samples
of the official generation in Born matrix elements under the multichannel weights (`Nbody_prefactor`,
`include_multichannel_enhance`). This page measures, on the official build of today (Born copies, helicity reuse A,
four helicities per call in the real emission and in `BORN`, 16.9 node-ms per event), how many Born calls each caller
makes and how many of them repeat an earlier call with the same inputs, bit for bit. Only such repeats can be skipped
without changing the events.

## Method

Plan `bench/generation/born/born_repeats.plan`, one node, two parts:

1. A call-stack profile of the official build with frame pointers kept, 24 runs of 1,000 events side by side, split
   with `gen_born_split.py` as before.
2. A build with `born/mc_count.py` and 24 runs of 500 events with the seeds of job 63082413. The script marks each of
   the 24 calls of `sborn` in `fks_singular.f` and `montecarlocounter.f` with its number. In `SBORN` it times
   `SBORN_SPLITORDERS` with `CPU_TIME` and sorts every call into a class:
   - `CALCULATEDBORN` set: the amplitudes of the call before are reused, no HELAS calls;
   - otherwise by the position of its key in a list of the last 64 distinct keys, most recent first, in the bins of
     the table below, or not found.

   | Bins of the position | 1 | 2 | 3-4 | 5-8 | 9-16 | 17-64 |
   |---|---|---|---|---|---|---|

   The key holds everything `SBORN_SPLITORDERS` and `BORN` read that can change during a run: the momenta, the FKS
   configuration, its helicity filter, and the couplings `GC_4`, `GC_5`, `GC_6` with the top mass and width, bit for
   bit. The strong coupling enters only through those three couplings, so a call at another renormalisation scale has
   another key. The Born copies of the official build keep two entries, so positions 1 and 2 are about what they
   already find. The time of the calls found at positions 3 to 64 is the most that a deeper cache on the same key could
   save, before its own cost.

`born/mc_analyse.py` sums the counters and converts seconds to node-ms per event as a share of the node CPU of the
pack, applied to 16.9 node-ms.

Gate (from the lead): if the repeats are worth at least 1 node-ms of node CPU, build the deeper cache and shadow-check
it with the rules of the colour-linked cache (`generation_born_cache.md`); otherwise stop and report.

## Prediction (written before the job)

The earlier profile gave 4.7 node-ms of Born calls under the multichannel weights before the Born screen; with the
screen, about 3.3. Part of these calls have the same momenta and coupling for several FKS configurations of one
phase-space point, which a list of 64 keys would find again; part runs at other scales, which it cannot.

| Prediction | Low | Best guess | High |
|---|---|---|---|
| Born time under the multichannel weights, node-ms per event | 2.5 | 3.3 | 4.0 |
| Calls with `CALCULATEDBORN` set, share of all `sborn` calls | 20% | 40% | 60% |
| Time of calls found at positions 3 to 64, node-ms per event | 0.2 | 1.0 | 2.5 |

The best guess is at the gate.

## Result

Job 63090818, one node, 0.54 node-hours, both parts in one job (`results/generation-born-repeats-2026-12-12/`). All
runs of both parts succeeded; the build log of the counting part shows 24 call sites in 28 `born.f` files.

Profile (`bprof2/born_split.json`): 238,124 samples in a window of 130 s. The Born matrix element under
`Nbody_prefactor` takes 18.6% of them, 3.1 node-ms per event. The whole Born task group takes 43.7%.

Counts (`mc_count.txt`, `mc_count.json`; 1,584 process files, 26.2 million calls of `SBORN_SPLITORDERS`):

| Class | Calls | CPU s | node-ms per event |
|---|---|---|---|
| key at position 1 | 4,729,931 | 20 | 0.02 |
| key at position 2 | 2,383,479 | 15 | 0.01 |
| key at positions 3-4 | 1,075,885 | 364 | 0.35 |
| key at positions 5-64 | 0 | 0 | 0 |
| key not found | 6,970,310 | 2,592 | 2.49 |
| `CALCULATEDBORN` set | 11,036,395 | 543 | 0.52 |

- Calls found at positions 1 and 2 take about 4 microseconds each: the Born copies already return them. They come from
  `sborncol_isr` and `sreal_deg` (position 1) and from the multichannel weights (position 2).
- The multichannel weights (`include_multichannel_enhance`, `fks_singular.f:1361`) make 9.6 million calls and hold
  2,695 s, 2.6 node-ms per event. Most of these calls (6.1 million) have a key that is not in the list. Another 1.1 million are
  found at position 3 or 4. The rest of the calls not found come from `get_mbar` in `montecarlocounter.f`.
- No call is found beyond position 4. A cache of four entries on the same key would find every repeat seen within the
  list of 64 keys, worth at most 0.35 node-ms per event before its own cost. Repeats further back than 64 distinct keys,
  and the calls after the last snapshot of each process, are not measured.
- 42% of the calls have `CALCULATEDBORN` set; they reuse the amplitudes of the call before and cost 0.5 node-ms in all.

| Prediction | Low | Best guess | High | Measured |
|---|---|---|---|---|
| Born time under the multichannel weights, node-ms per event | 2.5 | 3.3 | 4.0 | 3.1 (profile), 2.6 (counter) |
| Calls with `CALCULATEDBORN` set | 20% | 40% | 60% | 42% |
| Time of calls found at positions 3 to 64, node-ms per event | 0.2 | 1.0 | 2.5 | 0.35 |

The repeats are below the gate of 1 node-ms, so the work stops here: no deeper cache is built. The calls of the
multichannel weights that are not found differ from all of the last 64 keys in at least one input. The counter does not
record which one. From the code, the two likely ones are the Born momenta, which differ between FKS configurations of
the same phase-space point, and the strong coupling after `set_alphas` at another scale. Neither gives a bit-identical
repeat. The weight only uses the ratio of `AMP2` entries, which a change of the coupling scales together, but a route
through that ratio changes the bits of the weight and is outside this lane's rule.

The counter's time per class is CPU time of `SBORN_SPLITORDERS` only, against the node CPU of the counting pack, so it
is lower than the profile's share, which also counts `SBORN` and the callers' frames. Each process file is a snapshot
at its last write, every 2,000 calls.
