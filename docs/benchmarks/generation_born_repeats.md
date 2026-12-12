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
