#!/usr/bin/env bash
# CPU per task of two builds of the golden process that both run in the pinned image, on one node, one run
# each, one after the other: the same cards, seed, number of events, all cores of the node. The channel logs
# of both runs are kept and summed by gen_mint_times.py (labels a and b).
#
#   gen_timing_image.sh <label> <result dir> <process tarball a> <process tarball b> <out dir> <events> <seed>
set -uo pipefail
label="${1:?label}"; res="${2:?result dir}"; ta="${3:?tarball a}"; tb="${4:?tarball b}"
out="${5:?out dir}"; events="${6:?events}"; seed="${7:?seed}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$res" "$out"
res="$(cd "$res" && pwd)"; out="$(cd "$out" && pwd)"
fail=0
for side in a b; do
    [ "$side" = a ] && t="$ta" || t="$tb"
    [ -s "$t" ] || { echo "timing $label: no tarball $t" >&2; exit 2; }
    rm -f "$res/${label}_$side"[._]*   # nothing of an earlier attempt may pass the checks below
    G5_RUN_ARGS="-e G5_GEN_KEEP_LOGS=1" bash "$here/gen_node.sh" "${label}_$side" "$res/${label}_$side.json" "$t" \
        "$out/${label}_$side" 1 "$(nproc)" "$events" "$seed" 600 -1 1 1 > "$res/${label}_$side.log" 2>&1 \
        || { echo "timing $label: side $side failed" >&2; fail=1; }
    for f in channel_logs.tgz time.txt run.json events.lhe.gz; do
        cp "$out/${label}_$side/run_0/$f" "$res/${label}_${side}_$f" 2>/dev/null
    done
    [ -s "$res/${label}_${side}_channel_logs.tgz" ] && [ -s "$res/${label}_$side.json" ] \
        || { echo "timing $label: side $side left no result or no channel logs" >&2; fail=1; }
done
python3 "$here/gen_mint_times.py" "a=$res/${label}_a_channel_logs.tgz" "b=$res/${label}_b_channel_logs.tgz" \
    --json "$res/${label}_tasks.json" --require log_MINT2.txt > "$res/${label}_tasks.txt" 2>&1 \
    || { echo "timing $label: no time per task for event generation" >&2; fail=1; }
exit $fail
