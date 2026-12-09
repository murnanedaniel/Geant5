#!/usr/bin/env bash
# The step profile of all 1,024 golden events on one node: 64 single-thread workers x 16
# events with the stepping profiler, and the same events on 64 more cores without it.
# The plugin files of the workers are the input of bench/telemetry/crosstable.py.
#
#   source bench/jobs/env_perlmutter.sh
#   sbatch -A $G5_ACCOUNT -C cpu -q debug -N 1 -t 00:30:00 --exclusive -J g5-crosstable bench/jobs/crosstable_job.sh
#
# Results: $G5_RESULTS/<job id>/costmap.json and plugin_costmap/*.json
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}"
repo="${G5_REPO_DIR:?set G5_REPO_DIR to the checkout}"
res="${G5_RESULTS:-$G5_WORK/runs/crosstable}/$SLURM_JOB_ID"
mkdir -p "$res"
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
source "$repo/bench/jobs/node_setup.sh"
scr="$G5_SCRATCH/$SLURM_JOB_ID"
mkdir -p "$scr" && cd "$scr"
if ! env G5_G4DATA=/tmp "$repo/stack/run_in_image.sh" true > "$res/image_check.log" 2>&1; then
    echo "image check failed:"; cat "$res/image_check.log"; exit 2
fi
stamp "job $SLURM_JOB_ID, commit $G5_GIT_COMMIT, results $res"
bench costmap --input "$G5_INPUT" --result "$res/costmap.json" --out-dir "$scr/costmap" \
    --procs "${G5_CT_PROCS:-64}" --events-per-proc "${G5_CT_EVENTS:-16}" --core-offset 0 > "$res/costmap.log" 2>&1
stamp "costmap rc=$?"
mkdir -p "$res/plugin_costmap"
for d in "$scr"/costmap/*/; do cp "$d/bench.json" "$res/plugin_costmap/$(basename "$d").json"; done
tail -n 20 "$res/costmap.log"
stamp done
