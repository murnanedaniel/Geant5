#!/usr/bin/env bash
# CPU per task of the two builds of the golden process, on one node, one run each, one after the other:
# the Release 1 process in its Release 1 environment (outside the image), then the image process in the
# pinned image. Same cards, same seed, same number of events, all cores of the node. The channel logs of
# both runs are kept and summed by gen_mint_times.py.
#
#   gen_timing.sh <label> <result dir> <image process tarball> <out dir> <events> <seed>
#
# G5_GEN_R1_TARBALL is the Release 1 process tarball.
set -uo pipefail
label="${1:?label}"
res="${2:?result dir}"
tarball="${3:?image process tarball}"
out="${4:?out dir}"
events="${5:?events}"
seed="${6:?seed}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
r1="${G5_GEN_R1_TARBALL:-/global/cfs/cdirs/m4958/data/ColliderML/simulation/hard_scatter/ttbar/v1/madgraph_process.tgz}"
work="/tmp/g5tim_${USER}_${SLURM_JOB_ID:-nojob}_$$"
mkdir -p "$res" "$out" "$work"
res="$(cd "$res" && pwd)"
out="$(cd "$out" && pwd)"
fail=0

# Release 1 build, Release 1 environment.
bash "$here/gen_ttbar_release1.sh" "$r1" "$work/r1" "$res/${label}_release1.json" "$events" "$seed" \
    > "$res/${label}_release1.log" 2>&1
proc="$(dirname "$(dirname "$(ls "$work"/r1/process/*/bin/generate_events | head -1)")")"
( cd "$proc" && find SubProcesses -path '*/G*' -name '*log*.txt' | tar -czf "$res/${label}_release1_channel_logs.tgz" -T - )
cp "$work/r1/mg.log" "$res/${label}_release1_mg.log" 2>/dev/null
cp "$proc/Events/run_build/events.lhe.gz" "$res/${label}_release1_events.lhe.gz" 2>/dev/null
[ -s "$res/${label}_release1_channel_logs.tgz" ] && [ -s "$res/${label}_release1.json" ] \
    || { echo "timing $label: the Release 1 run left no result or no channel logs" >&2; fail=1; }
rm -rf "$work"

# Image build, pinned image: one run with all cores.
G5_RUN_ARGS="-e G5_GEN_KEEP_LOGS=1" bash "$here/gen_node.sh" "${label}_image" "$res/${label}_image.json" "$tarball" \
    "$out/${label}_image" 1 "$(nproc)" "$events" "$seed" 600 -1 1 1 > "$res/${label}_image.log" 2>&1
cp "$out/${label}_image/run_0/channel_logs.tgz" "$res/${label}_image_channel_logs.tgz" 2>/dev/null
cp "$out/${label}_image/run_0/time.txt" "$res/${label}_image_time.txt" 2>/dev/null
cp "$out/${label}_image/run_0/events.lhe.gz" "$res/${label}_image_events.lhe.gz" 2>/dev/null

python3 "$here/gen_mint_times.py" "release1=$res/${label}_release1_channel_logs.tgz" \
    "image=$res/${label}_image_channel_logs.tgz" --json "$res/${label}_tasks.json" --require log_MINT2.txt \
    > "$res/${label}_tasks.txt" 2>&1 || { echo "timing $label: no time per task for event generation" >&2; fail=1; }

# Optional steps after the timing, on the same node: lines "<seconds needed> pack <label> <slots> <cores>
# <events> <first seed> <window> <nevt_job> <shower_jobs> <max runs>" in <result dir>/after_timing.plan. A line
# is skipped when the job (end time in $end, set by the job script) has less time left than it needs.
if [ -f "$res/after_timing.plan" ]; then
    grep -vE '^\s*(#|$)' "$res/after_timing.plan" | while read -r need kind lab slots cores ev sd window nevt shower maxr; do
        left=$(( ${end:-0} - $(date +%s) ))
        if [ "$left" -lt "$need" ]; then echo "$(date +%T) skip $lab: $left s left, needs $need"; continue; fi
        echo "$(date +%T) start $lab ($left s left)"
        bash "$here/gen_node.sh" "$lab" "$res/$lab.json" "$tarball" "$out/$lab" "$slots" "$cores" "$ev" "$sd" \
            "$window" "$nevt" "$shower" "$maxr" > "$res/$lab.log" 2>&1
        echo "$(date +%T) done $lab rc=$?"
    done
fi
exit $fail
