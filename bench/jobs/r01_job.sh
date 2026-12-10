#!/usr/bin/env bash
# R01: one arm of bench/jobs/r01_role.sh per node (cur, nohelix, none).
#   source <site env>; export G5_CML_REPO=... G5_CML_SETUP=... G5_CML_MOUNTS=...
#   sbatch -A m4958 -C cpu -q regular -N 3 -t 01:00:00 --exclusive -J g5-r01 bench/jobs/r01_job.sh
set -uo pipefail
: "${G5_WORK:?source the site env first}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
res="${G5_RESULTS:-$G5_WORK/runs/exact}/$SLURM_JOB_ID"
mkdir -p "$res"
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
nodes=($(scontrol show hostnames "$SLURM_NODELIST"))
echo "job $SLURM_JOB_ID on ${nodes[*]}, commit $G5_GIT_COMMIT, results $res"
i=0
for arm in ${G5_R01_ARMS:-cur nohelix none}; do
    srun -N1 -n1 -c 256 --cpu-bind=none -w "${nodes[$i]}" --overlap \
        bash "$repo/bench/jobs/r01_role.sh" "$arm" "$res" > "$res/role_r01_$arm.log" 2>&1 &
    i=$((i + 1))
done
wait
echo "done"
