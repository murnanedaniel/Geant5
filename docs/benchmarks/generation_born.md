# Repeated Born matrix elements in event generation

WP3, measured on 2026-12-10. The process is the golden one in the image, MadGraph5_aMC@NLO 3.5.9
([profile](generation_profile.md)). The change is a patch of generated code, applied when the process is built.

## Why they repeat

For every phase-space point the event loop needs the weight of the integration channel up to four times, and each time it evaluates the Born matrix element.
Before each evaluation it sets the coupling and marks the stored amplitudes as invalid. For part of the points the momenta and the coupling are
the same as in one of the last two evaluations ([the four calls](generation_profile.md#what-the-n-body-prefactor-timer-contains)).

In 14 single channel jobs between 38% and 49% of the calls were such repeats (`login_channels.txt`).

## The patch

`bench/generation/gen_born_cache.py` changes `SBORN_SPLITORDERS` in the `born.f` of every subprocess. It keeps the last two complete evaluations
and copies one back if its key is equal.

| | Content |
|---|---|
| Key | all 4-momenta, compared as bits; the coupling `G`; the FKS configuration `NFKSPROCESS` |
| Stored and copied back | helicity amplitudes `SAVEAMP`, squared diagrams `AMP2`, colour amplitudes `JAMP2`, the result `ANS` |
| Set on a copy | the energies and z momenta in `SAVEMOM`, `HEL_FAC`, the flag `CALCULATEDBORN` |

`G` is enough for the couplings, because the routine that sets alpha_s computes all others from it. The first calls of a configuration select the helicities
that contribute. They are not stored. The caller computes everything it derives from the result at every call, with a copy as without.

We read the key and the state from the code that version 3.5.9 writes. The patch refuses any other version, and it stops if a place it changes
is not found. It writes the version and the checksums of the patched files to `born_cache.json` in the process.
Apart from the few lines at which the patch is attached, the repository holds no MadGraph code. To build with it, set `G5_BORN_CACHE=1` for `gen_build_process.sh flags`.

## Checks on single channels

Job 62961166 ran pairs of channel jobs with and without the patch, both at `-O3`, on one node (`pairs_62961166.txt`).

| Compared | Pairs | Equal |
|---|---|---|
| Event files, 6 channels with 4 seeds each, SHA-256 | 24 | 24 |
| First grid step: grids, integrals and cross-sections, bit for bit | 46 | 46 |
| Second grid step, the same | 32 | 32 |

| Channel | CPU with the patch |
|---|---|
| gg to ttbar gg, 43 | -14.3% |
| gg to ttbar gg, 62 | -11.8% |
| gg to ttbar gg, 63 | -13.4% |
| gg to ttbar gg, 79 | -14.2% |
| gg to ttbar g, 10 | -16.0% |
| ug to ttbar ug, 1 | -15.4% |

Channels with more loop evaluations gain less, because the loops are unchanged.

## On the full node

Job 62965404 used the ledger layout with 16 runs per node. Both packs on a node have the same seeds.

| Node | Build | Events out | node-ms per event | Change |
|---|---|---|---|---|
| nid200074 | `-O3` | 129,297 | 28.30 | |
| nid200074 | `-O3`, patch | 129,297 | 24.69 | -12.8% |
| nid200075 | `-O3`, patch | 129,967 | 24.68 | |
| nid200075 | `-O3 -march=znver3 -ffp-contract=off`, patch | 129,967 | 23.58 | -4.5% |

In both pairs all 280,000 parton records are identical as printed, and so are the 16 `<init>` blocks. The merged events have equal summaries
(`id_o3_born.json`, `id_born_bornvec.json`).

By MadGraph's own timers the channel jobs need 13.9% less CPU with the patch at `-O3`:

| Task | CPU with the patch |
|---|---|
| Counterterms | -59.3% |
| N-body prefactor | -24.4% |
| Real emission | +0.4% |
| Loops | +0.6% |
| Integrated counterterms | +0.9% |
| FxFx clustering | +1.2% |

