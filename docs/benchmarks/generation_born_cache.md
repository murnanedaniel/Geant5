# Event generation: a cache of repeated colour-linked Born calls

Screen B (`generation_colour_born.md`, PR 152) found that 45% of the calls of the colour-linked Born routines `SB_SF_kkk`
repeat the last call of the same routine with the same momenta, and that these calls give the same outputs whenever the
strong coupling is the same. In CPU time they are 1.2 node-ms per event. The coordinator approved building a cache
keyed on all inputs, on top of the Born copies, helicity reuse A and four helicities per call. The gate is bit-identical
results and a CPU-time saving of at least 1 node-ms per event, within 1 node-hour.

## Design

`bench/generation/bsf/cache_patch.py` changes `sborn_sf.f` of each subprocess. A routine `SB_SF_kkk` computes its two
outputs, `WGT_COL` and the split-order array `AMP_SPLIT_CNT`, from these inputs:
- the saved Born amplitudes `SAVEAMP` of the helicities that the filter `GOODHEL(:,NFKSPROCESS)` keeps,
- that filter,
- the factor `IDEN_VALUES(NFKSPROCESS)`,
- the split-order filter `KEEP_ORDER_CNT`,
- constants.

Its checks also read `P_BORN`, `SAVEMOM` and `CALCULATEDBORN`.

1. One snapshot per subprocess holds the shared inputs: `SAVEAMP` of the kept helicities, the filter, `IDEN` and
   `SAVEMOM` and `KEEP_ORDER_CNT`. Before every call the present values are compared with the snapshot bit for bit. If anything differs, the
   snapshot is replaced and its version number advances.
2. Each routine stores its outputs, the version at which they were computed and its `P_BORN`.
3. A call uses the stored outputs only if the version is the present one, `P_BORN` is the same bit for bit and
   `CALCULATEDBORN` is set. Otherwise it calls the routine and stores the outputs.

The strong coupling enters through `SAVEAMP`, so it needs no place of its own in the key. A call that is not a hit runs
the routine with its own checks of `CALCULATEDBORN` and `SAVEMOM`. A hit needs the same `SAVEMOM` and `P_BORN` as the
stored call, which passed those checks.

In shadow mode (`#bsfcacheshadow`) every hit also calls the routine, compares both outputs bit for bit, and gives back
the stored ones. `CPU_TIME` measures the cost of the cache (comparison and storing) and the time of the calls that a hit
would skip. The cache mode (`#bsfcache`) skips them.

## Prediction (written before the job)

Plan `bench/generation/bsf/bsf_cache.plan`: one node, the build without the cache and with it in shadow mode, 24 runs
of 500 events each with the same seeds.

- Hits: about 45% of the calls, as in the check of PR 152.
- Saving: the repeated calls were 1.2 node-ms per event in CPU time. The comparison with the snapshot reads about
  10,000 numbers per call in `P0_gg_ttxgg`, a few microseconds against about 100 microseconds per call, so it costs
  about 0.1 node-ms.

| Prediction | Low | Best guess | High |
|---|---|---|---|
| CPU-time saving, node-ms per event | 0.9 | 1.1 | 1.2 |
| Hits that differ from a new call | 0 | 0 | 0 |
| LHE files that differ from the build without the cache | 0 | 0 | 0 |

The gate at 1 node-ms is inside the range, so the cache may fail it.
