#!/usr/bin/env bash
# Make a runs directory whose run i links the Geant4 file of golden run (i mod 16), as production links
# the Release 1 edm4hep.root into each run directory. Runs 16 and above are replicas (other digitisation seeds),
# used to fill a node beyond 16 runs.
#   bench/chain/link_runs.sh <golden runs dir> <new runs dir> <number of runs>
set -euo pipefail
g="${1:?golden runs dir}"; d="${2:?new runs dir}"; n="${3:?runs}"
for i in $(seq 0 $((n - 1))); do
    mkdir -p "$d/$i"
    ln -sfn "$g/$((i % 16))/edm4hep.root" "$d/$i/edm4hep.root"
done
