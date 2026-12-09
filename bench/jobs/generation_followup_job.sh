#!/usr/bin/env bash
# Follow-ups of the packed generation (issue 14): steps per node from a plan, one after the other on
# each node, all nodes side by side.
#
#   salloc -A m4958 -C cpu -q interactive -N 4 -t 04:00:00 --exclusive bench/jobs/generation_followup_job.sh \
#       followups.plan <result dir>
#
# Plan format: bench/generation/followups.plan. A step is skipped when the job has less time left than the
# step needs, so a late node never loses a finished step to the time limit.
#SBATCH -J g5-gen-fu
#SBATCH -o g5-gen-fu-%j.log
set -uo pipefail
plan="${1:?plan}"
res="${2:?result dir}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
gen="$repo/bench/generation"
tarball="${G5_GEN_TARBALL:-$PSCRATCH/geant5_gen/process/ttbar_fxfx_pr8.tgz}"
outroot="${G5_GEN_OUT:-$PSCRATCH/geant5_gen/runs}/${SLURM_JOB_ID:-nojob}"
mkdir -p "$res" "$outroot"
end=$(date -d "$(scontrol show job "$SLURM_JOB_ID" | grep -o 'EndTime=[^ ]*' | cut -d= -f2)" +%s)
echo "job $SLURM_JOB_ID on $SLURM_JOB_NODELIST, commit $(git -C "$repo" rev-parse HEAD), ends $(date -d @"$end" +%FT%T), results $res"

node_steps() {  # runs on the node: every plan line of this node index, in order
    local idx=$1
    grep -vE '^\s*(#|$)' "$gen/$plan" | while read -r n need kind label rest; do
        [ "$n" = "$idx" ] || continue
        left=$(( end - $(date +%s) ))
        if [ "$left" -lt "$need" ]; then
            echo "$(date +%T) $(hostname) skip $label: $left s left, needs $need"
            continue
        fi
        echo "$(date +%T) $(hostname) start $kind $label ($left s left)"
        case "$kind" in
        pack)   read -r slots cores events seed window nevt shower maxr <<< "$rest"
                bash "$gen/gen_node.sh" "$label" "$res/$label.json" "$tarball" "$outroot/$label" \
                    "$slots" "$cores" "$events" "$seed" "$window" "$nevt" "$shower" "$maxr" > "$res/$label.log" 2>&1 ;;
        timing) read -r events seed <<< "$rest"
                bash "$gen/gen_timing.sh" "$label" "$res" "$tarball" "$outroot" "$events" "$seed" ;;
        esac
        echo "$(date +%T) $(hostname) done $label rc=$?"
    done
}
export -f node_steps
export end gen plan res tarball outroot

mapfile -t nodes < <(scontrol show hostnames "$SLURM_JOB_NODELIST")
for k in "${!nodes[@]}"; do
    srun -N1 -n1 -w "${nodes[$k]}" --overlap bash -c "node_steps $k" > "$res/node_$k.log" 2>&1 &
done
wait
echo "done"
