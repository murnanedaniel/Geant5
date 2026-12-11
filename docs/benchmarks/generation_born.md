# Repeated Born matrix elements in event generation

WP3, measured on 2026-12-10. The process is the golden one in the image, MadGraph5_aMC@NLO 3.5.9
([profile](generation_profile.md)). The change is a patch of generated code, applied when the process is built.

## Result

- With repeated Born matrix elements copied, the official layout needs 23.5 node-ms per event in place of 26.9. Both figures are means of the same two nodes.
- The events stay the same: all 840,000 parton records of that job are identical as printed.
- One job with 24 runs per node was lost to "Too many open files". The pack script now reads the system files from a copy on the node, and the next job with four such packs stayed far below the limit.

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

## 16 runs per node

Two jobs with 16 runs of 16 cores on every node. Both packs on a node have the same seeds, and the second job has the packs in another order.

| Job, node | Build | Order | Events out | node-ms per event | Change |
|---|---|---|---|---|---|
| 62965404, nid200074 | `-O3` | 1 | 129,297 | 28.30 | |
| 62965404, nid200074 | `-O3`, patch | 2 | 129,297 | 24.69 | -12.8% |
| 62969557, nid005416 | `-O3` | 2 | 129,967 | 28.40 | |
| 62969557, nid005416 | `-O3`, patch | 1 | 129,967 | 24.80 | -12.7% |
| 62965404, nid200075 | `-O3`, patch | 2 | 129,967 | 24.68 | |
| 62965404, nid200075 | `-O3 -march=znver3 -ffp-contract=off`, patch | 1 | 129,967 | 23.58 | -4.5% |
| 62969557, nid005947 | `-O3`, patch | 1 | 129,297 | 24.80 | |
| 62969557, nid005947 | `-O3 -march=znver3 -ffp-contract=off`, patch | 2 | 129,297 | 23.80 | -4.0% |

In each of the four pairs all 280,000 parton records are identical as printed, and so are the 16 `<init>` blocks. The merged events have equal
event numbers, and their summary columns agree within 1e-4 of the value plus 1e-9 (`id_*.json`). The build with both changes also has the same 280,000 records as the `-O3` pack with the same seeds in the other job.

By MadGraph's own timers the patch changes the CPU of the channel jobs as follows, both builds at `-O3`:

| Task | Job 62965404 | Job 62969557 |
|---|---|---|
| All tasks | -13.9% | -14.0% |
| Counterterms | -59.3% | -59.4% |
| N-body prefactor | -24.4% | -24.5% |
| Real emission | +0.4% | +0.3% |
| Loops | +0.6% | +0.7% |
| Integrated counterterms | +0.9% | +0.8% |
| FxFx clustering | +1.2% | +1.2% |

## 24 runs per node

Job 62992446 compares the official layout with the same layout and the patch. Both builds have `-O3 -march=znver3 -ffp-contract=off`. Each node ran both packs
with the same seeds, in opposite order.

| Node | Build | Order | Events out | node-ms per event | Change |
|---|---|---|---|---|---|
| nid004634 | without the patch | 1 | 194,919 | 26.83 | |
| nid004634 | patch | 2 | 194,919 | 23.01 | -14.2% |
| nid005017 | without the patch | 2 | 194,478 | 26.94 | |
| nid005017 | patch | 1 | 194,478 | 24.02 | -10.9% |
| Both | without the patch | | 389,397 | 26.89 | |
| Both | patch | | 389,397 | **23.51** | -12.5% |

All 840,000 parton records are identical as printed, and so are the 48 `<init>` blocks (`62992446/identical.json`). For the merged events we compared the event numbers, which are equal, and the summary columns,
which agree within 1e-4 of the value plus 1e-9.
The CPU of the channel jobs falls by about the same on both nodes, 13.3% and 13.1%. The node time differs more, partly because slots stood empty for longer at the end of the patched pack on
nid005017. Per task the change is as with 16 runs. The counterterms lose 61% and the N-body prefactor 24%. The other large tasks change by 2% or less.

The earlier row for the official layout is 26.4, from two other nodes. This job also has the copy of the system files described below, in both builds. So the gain from the patch
is the 12.5% of this job, and not the difference between the two ledger rows.

The clock starts with the first container, as in all rows. The check of the PDF set and other small steps of the script before it took 6 to 20 s per pack, 0.2% of the node time. The clean-up after the clock took less than 1 s. With both included the figures would be about 23.57 with the patch and 26.95 without it.
They are not in these figures (`62992446/open_files_and_untimed.txt`).

After this job the patch got one more line, which sets the stored couplings to zero at the start. Until then the first lookups compared an empty entry with the coupling. Such an entry could not be used, because
its configuration number had an invalid value from the start.
Four channel jobs and four grid steps on a login node have equal checksums with both versions (`login_two_patch_versions.txt`).

## Open files with 24 runs

The first job for this comparison, 62971776, gave no result. Both packs stopped with "Too many open files" 8 to 10 minutes after their start, and MadGraph then waited until the time limit.

One process, `fuse-overlayfs`, serves all files of the container. Job 62988746 repeated such a pack for 18 minutes and recorded its open files (`fdtest_62988746/trace.txt`).
They rose from 9,000 to 493,565 about ten minutes after the start and then fell back, without an error. The limit on the node is 600,000. In that phase many short channel jobs start at once, and each of them starts
programs like `date`, `rm` and `cp`. This is consistent with files that are closed later than they are opened, which we did not trace. The failed job didn't record the number, but its errors came in the same phase. So the cause of its failure is inferred.

`gen_node.sh` now copies the system programs and libraries of the image to the node and mounts the copy over the same paths. That is 0.73 GB and takes 6 to 8 s, which the timing includes.
Near the peak about 85% of the listed open files were from these paths (`fdtest_62988746/files_509s.txt`). With the copy the largest number in the four packs of job 62992446 was 34,162. A small pack gave the same showered files with and without the copy.

The script also raises the limit of open files, refuses to start when it is too low, and ends a run that writes no log line for 30 minutes. A production with 24 runs per node should use this version.
