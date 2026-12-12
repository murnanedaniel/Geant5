# The plugin profile trained again from a fixed path

WP10, 2026-12-12. The official arm of WP5 measured 85.3 node-ms per event against the 83.6 of the ledger. Job 63066576 compared a plugin built from main with the stored
profile against the pinned plugin `plugin_pgo3_7c4bf99d92c1`. It ran 2.15 ± 0.19 node-ms per event slower, at 2 SE. Its output was bit-identical. GCC reported that the hottest functions of the plugin had no profile in that build. They are all in anonymous namespaces, and the
pinned source built from another path lost the profile in the same functions. This fits a profile of these functions tied to the path of their
source.

Two changes follow. `bench/plugin/build.sh` copies the plugin sources to `/tmp/g5src/geant5-plugin` for every build with a profile and stops if a
hot function has no usable profile. And the plugin profile is trained again from that path, which this page reports.

## Prediction

Written before the job (`results/plugin-retrain-2026-12-12/63067914/prediction.txt`):

1. The guard passes: no hot function without a profile.
2. The new plugin and the ledger plugin differ by at most 0.5 node-ms per event, so the loss of 2.15 is gone.
3. Their outputs are bit-identical on 256 golden events.

## Method

Only the plugin is trained again. The Geant4 and DD4hep build `pgo3-935b49805457` keeps its own profile. The plugin of commit 1aec396 (main
with the guard) is built with instrumentation from the fixed path and runs 512 events of input 1002 with the official options. They run as 128 processes of
two threads. It is then built again with the new profile in the same build directory, `/tmp/g5build/bo-pgo4-plugin`. The
timing pools run the official options at 16 x 16, alternating the ledger plugin (L) and the new one (N) in the order
L N N L N L L N. The identity test runs 256 golden events with each plugin on the DD4hep with a seed per event, and compares the fingerprints.

The job ran `results/plugin-retrain-2026-12-12/63067914/job.sh`. `bench/jobs/plugin_retrain_node.sh` takes the same steps with parameters,
and its summary of the pools skips the training pool, which the job script read as a timing pool. `timing.json` was written again after the job.
Two earlier submissions ran no timing. WP10 cancelled 63067504 before its build to take fixes of the guard. In 63067570 the instrumented plugin
was linked against the Geant4 of the job, which cannot be loaded without the preload, in place of the Geant4 of the image as in
`bench/jobs/retrain_node.sh`.

## Results

The build with the new profile printed no missing profile and no mismatch, and the guard passed. The 256 events are bit-identical.

| Pair | Ledger plugin | New plugin | New minus ledger |
|---|---|---|---|
| t1, t2 | 85.15 | 85.11 | -0.04 |
| t4, t3 | 84.61 | 85.25 | +0.64 |
| t6, t5 | 85.41 | 84.78 | -0.63 |
| t7, t8 | 85.28 | 85.48 | +0.20 |

The mean difference is +0.04 ± 0.53 node-ms per event at 2 SE. These pairs cannot tell the two plugins apart. The mean lies inside the
±0.5 of the prediction, and the upper end of the interval, 0.57, just beyond it. The interval excludes the loss of 2.15 of job 63066576.

The ledger plugin ran at 85.1 node-ms per event on this node, against the 83.6 of the ledger. Both plugins ran on the same node, so the
difference between them does not depend on this.

## The new plugin

`cache/plugin_pgo3_fbe6bd13e55b` in the work area (sha256 of the library fbe6bd13...), with its profile in `cache/profile-plugin-0721db45adcd.tar`.
A later build with this profile, in a job on a compute node, after `source bench/jobs/node_setup.sh`, which stages the Geant4 data and
mounts the `/tmp` of the node in the image (`inimage` below):

```bash
mkdir -p /tmp/g5build && tar -xf <work area>/cache/profile-plugin-0721db45adcd.tar -C /tmp/g5build   # gives /tmp/g5build/bo-pgo4-plugin
unset G5_G4_PREFIX G5_DD4HEP_PREFIX G5_PRELOAD G5_PLUGIN_PATH G5_ALLOW_MISSING_PROFILE   # the Geant4 and DD4hep of the image
G5_CXX_FLAGS="-march=x86-64 -mtune=generic -fno-semantic-interposition -fvisibility-inlines-hidden -fno-plt -fprofile-use -fprofile-correction -Wmissing-profile -Wno-error=coverage-mismatch" \
G5_LD_FLAGS="-Wl,-Bsymbolic-functions" G5_CMAKE_EXTRA="-DCMAKE_INTERPROCEDURAL_OPTIMIZATION=ON" G5_PLUGIN_BUILD_DIR=/tmp/g5build/bo-pgo4-plugin \
    inimage bench/plugin/build.sh <install dir>
```

`bench/plugin/build.sh` copies the sources to `/tmp/g5src/geant5-plugin` and stops if the source no longer fits the profile in a hot function.

Node-hours: about 0.44 for job 63067914. The failed submission 63067570 used about 0.06.
