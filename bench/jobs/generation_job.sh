#!/usr/bin/env bash
# Event generation of the golden unit on whole nodes, inside the pinned image (issue #14).
#
#   sbatch -A m4958 -C cpu -q <qos> -N <nodes> -t <time> bench/jobs/generation_job.sh <plan> <result dir>
#   salloc -A m4958 -C cpu -q interactive -N <nodes> -t <time> bench/jobs/generation_job.sh <plan> <result dir>
#
# <plan> is `smoke` or the name of a plan file in bench/generation/ (for example levers.plan).
# Each line of a plan is one node: gen_node.sh arguments after the result file, that is
#   <label> <slots> <cores per run> <events per run> <first seed> <launch window s> <nevt_job> <shower_jobs> <max runs>
# G5_GEN_TARBALL is the compiled process with its grids (default: the in-image ttbar build).
#SBATCH -J g5-gen
#SBATCH -o g5-gen-%j.log
set -uo pipefail
plan="${1:?plan}"
res="${2:?result dir}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
here="$repo/bench/jobs"
tarball="${G5_GEN_TARBALL:-$PSCRATCH/geant5_gen/process/ttbar_fxfx_pr8.tgz}"
outroot="${G5_GEN_OUT:-$PSCRATCH/geant5_gen/runs}/${SLURM_JOB_ID:-nojob}"
mkdir -p "$res" "$outroot"

case "$plan" in
smoke)  # does the process run in this image, with each lever switched on
    lines=("smoke_plain 2 32 1000 1000003 600 -1 1 2"
           "smoke_levers 1 64 1000 2000003 600 200 4 1") ;;
*.plan) # a plan file in bench/generation/: one node per line, comments start with #
    mapfile -t lines < <(grep -vE '^\s*(#|$)' "$repo/bench/generation/$plan") ;;
*) echo "unknown plan $plan" >&2; exit 2 ;;
esac

if [ "$plan" = smoke ]; then
    # Both smoke lines share one node.
    for l in "${lines[@]}"; do
        read -r label rest <<< "$l"
        read -r slots cores events seed window nevt shower maxr <<< "$rest"
        bash "$here/../generation/gen_node.sh" "$label" "$res/$label.json" "$tarball" "$outroot/$label" \
            "$slots" "$cores" "$events" "$seed" "$window" "$nevt" "$shower" "$maxr" > "$res/$label.log" 2>&1 &
    done
    wait
    exit 0
fi

# One node per line, named explicitly: `srun -r` put two lines on one node in job 62883241.
mapfile -t nodes < <(scontrol show hostnames "$SLURM_JOB_NODELIST")
k=0
for l in "${lines[@]}"; do
    read -r label rest <<< "$l"
    read -r slots cores events seed window nevt shower maxr <<< "$rest"
    srun -N1 -n1 -w "${nodes[$k]}" --overlap bash "$here/../generation/gen_node.sh" "$label" "$res/$label.json" "$tarball" \
        "$outroot/$label" "$slots" "$cores" "$events" "$seed" "$window" "$nevt" "$shower" "$maxr" \
        > "$res/$label.log" 2>&1 &
    k=$((k + 1))
done
wait
