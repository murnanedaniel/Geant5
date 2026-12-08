#!/usr/bin/env bash
# Make a runs directory for a later stage from the outputs of an earlier one: every entry of <src>/<i>/ is linked
# into <dst>/<i>/, so the later stage reads the earlier stage's files in place and writes its own next to the links.
# Run i links source run (i mod <source runs>): replicas fill a node beyond the 16 golden runs.
#   bench/chain/link_stage.sh <src runs dir> <dst runs dir> <runs> [<source runs, default 16>]
set -euo pipefail
s="${1:?src}"; d="${2:?dst}"; n="${3:?runs}"; m="${4:-16}"
for i in $(seq 0 $((n - 1))); do
    mkdir -p "$d/$i"
    for e in "$s/$((i % m))"/*; do
        b="$(basename "$e")"
        # records a later stage appends to are not linked, so that it cannot write into the earlier stage's run
        case "$b" in timing_summary.txt|timing.csv|*.json|*.log) continue ;; esac
        ln -sfn "$e" "$d/$i/$b"
    done
done
