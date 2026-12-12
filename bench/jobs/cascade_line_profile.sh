#!/usr/bin/env bash
# One node: the line-level profile of the inner loops (docs/benchmarks/bertini_inner_loops.md, measurement 1). No new replay: the saved
# profile of the 10,000 lowest-priority calls is resolved again, with the official libraries at the paths they had when it was taken,
# and its inline frames keep their source lines.
#   cascade_line_profile.sh <result dir> <profile dir of step 1> <debug tar>
# T_TAR: the official build.
set -uo pipefail
res="${1:?result dir}"; prof="${2:?profile dir}"; dbg="${3:?debug tar}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
mkdir -p "$res" "${G5_SCRATCH:?}"; res="$(cd "$res" && pwd)"
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_DD4HEP_PREFIX; export G5_REPO_DIR="$here"; source "$here/bench/jobs/node_setup.sh"
: "${T_TAR:?}"
stop() { stamp "STOPPED: $*"; exit 1; }
I=/tmp/g5install; D=/tmp/g5debug; mkdir -p "$I" "$D"
b="$(tar -tf "$T_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"
[ -d "$I/$b-g4" ] || tar -xf "$T_TAR" -C "$I" "$b-g4" || stop "official build"
tar -xf "$dbg" -C "$D" || stop "debug build"
{ git -C "$here" rev-parse HEAD; hostname; sha256sum "$T_TAR" "$dbg" "$prof/lowest.data"; } > "$res/code.txt" 2>&1

stamp "stacks with source lines"
perf script -i "$prof/lowest.data" -F ip,sym,dso,dsoff 2>/dev/null > "$G5_SCRATCH/lowest_dsoff.txt" || stop "perf script"
python3 "$here/bench/cascade/inline_stacks.py" --lines "$D/$b-g4/lib" < "$G5_SCRATCH/lowest_dsoff.txt" > "$res/lowest_lines.txt" || stop "inline"
grep -q " @ .*:[0-9]" "$res/lowest_lines.txt" || stop "no source lines"
python3 "$here/bench/cascade/line_table.py" "$res/lowest_lines.txt" --json "$res/line_table.json" > "$res/line_table.md" || stop "line table"
# the same samples must fall in the same parts as in the stacks of step 1
xz -dc "$prof/lowest_inl.txt.xz" > "$G5_SCRATCH/step1_inl.txt" || stop "step 1 stacks"
python3 "$here/bench/cascade/line_table.py" "$G5_SCRATCH/step1_inl.txt" --top 0 | grep "^## \|^cascade" > "$res/parts_step1.txt"
grep "^## \|^cascade" "$res/line_table.md" | sed 's/, leaf without source line [0-9]*//' > "$res/parts_lines.txt"
sed -i 's/, leaf without source line [0-9]*//' "$res/parts_step1.txt"
cmp -s "$res/parts_step1.txt" "$res/parts_lines.txt" || stop "parts differ from step 1"
xz -T 8 "$res/lowest_lines.txt"
stamp "node done"
