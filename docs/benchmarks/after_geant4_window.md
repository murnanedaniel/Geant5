# The stages after Geant4 on files with the readout window

On files made with the Geant4 options of decision [0011](../decisions/0011-late-track-limit.md), the four stages after Geant4 take 12.3 node-ms
per event. On the same node, files without the window gave 12.8. Both were read from the node's memory, with one run each.

The official figure stays at 13.5 ([chain page](chain_repeat.md#faster-tables-no-cache-drop)). It was read from scratch, with a separate input file for every run.

The changed and the unchanged stages write byte-identical published files from the files with the window (660 of 660).

## Set-up

Job 62972053 did everything on one node.

1. Geant4 made 16 files of 1,024 events, with the build, plugin and options of the official 93.8 ([timing](window_timing.md)). The files stayed in `/tmp`, which is memory.
2. The four stages ran on them, with 64 runs of 1,024 events at once. Four runs share one Geant4 file. All other output went to scratch.
3. The same node then ran two more arms, one after the other.

| Arm, in order | Geant4 files | Stages |
|---|---|---|
| Window | the 16 new files | changed: new particle writer, system allocator in tracking, faster tables |
| Window, unchanged stages | the same files | without these changes |
| No window | 16 files of the earlier chains, copied to `/tmp` | changed |

Cached pages were not dropped between the stages.

## Time

These are outer node-ms per event of the 65,536. The last two columns are the chains on scratch, with files without the window and the changed stages.

| Stage | Window | No window | Window, unchanged stages | Scratch, 62967900 | Scratch with cache drop, 62968674 |
|---|---|---|---|---|---|
| Digitisation and tracking | 4.16 | 4.28 | 10.04 | 4.47 | 4.75 |
| Pandora | 4.60 | 4.60 | 4.27 | 4.82 | 4.61 |
| Tables | 1.68 | 1.72 | 4.34 | 1.94 | 1.86 |
| Packaging | 1.88 | 2.20 | 1.72 | 2.25 | 2.05 |
| Sum | 12.33 | 12.80 | 20.37 | 13.48 | 13.27 |

The fair comparison is between the first two columns. The window saves 0.47 there, or 4%. Packaging holds 0.32 of it. With the same code and files without the window,
packaging took between 2.05 and 2.25 in three runs, so part of this can be variation between runs. We haven't repeated either arm.

The CPU time is a steadier measure. With the window it falls by 8% in tracking and by 6% in Pandora:

| CPU, node-ms per event | Window | No window |
|---|---|---|
| Digitisation and tracking | 4.09 | 4.44 |
| Pandora | 3.66 | 3.91 |
| Tables | 0.60 | 0.63 |
| Packaging | 0.72 | 0.86 |

Pandora's outer time is the same in both, because it waited more in the arm with the window.

The files without the window took 12.80 here and 13.27 to 13.48 from scratch. Reading the Geant4 files from memory may explain this. It was also another node,
and the runs share their input files, so we can't separate the three.

## Checks

- Changed against unchanged stages, on the files with the window: 660 of 660 published files have the same checksums.
- Files without the window: 660 of 660 published files have the checksums of the earlier chain.
- In every arm, each of the ten published tables holds 65,536 rows with 65,536 different event numbers.
- The logs of all 16 Geant4 processes show the limit, the rule for open hits and the window.
- `bench/chain/check_written.py` found no problem in any stage. For the files with the window it allows sizes from 0.3 to 1.05 of the earlier ones, because less is written.

The published files with the window can't be compared with the earlier ones, because the Geant4 events differ.

## Limits

- One run per arm, on one node, and always in this order.
- Four runs read the same Geant4 file. Separate files for all 64 runs would take about 326 GB and don't fit in memory next to the stages.
- The particle writer is a preloaded library, until the image holds it ([ACTS fork pull request 4](https://github.com/murnanedaniel/acts/pull/4)). The changes to the tables are in
  [pipeline pull request 70](https://github.com/OpenDataDetector/ColliderML-Production/pull/70), which isn't merged.
- The 16 files hold the same 1,024 input events with 16 seeds.
- Only ttbar without pileup, and runs of 1,024 events. Production runs have 1,280.

Job script: `bench/jobs/chain_window_role.sh`. Results: `results/chain-window-2026-12-10`.
