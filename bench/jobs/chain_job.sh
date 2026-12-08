#!/usr/bin/env bash
# WP3 chain measurements: one role per node (bench/jobs/chain_role.sh), roles from G5_ROLES in node order.
#   source <site env>; export G5_CHAIN_REPO=<this checkout> G5_ROLES="digi_ref digi_rep ..."
#   sbatch -A m4958 -C cpu -q debug -N <n> -t 00:30:00 --exclusive -J g5-wp3-chain bench/jobs/chain_job.sh
set -uo pipefail
: "${G5_WORK:?source the site env first}" "${G5_ROLES:?roles}"
repo="${G5_CHAIN_REPO:?}"
res="$G5_WORK/runs/chain/$SLURM_JOB_ID"
mkdir -p "$res"
# Run from a snapshot of bench/ and stack/, so that the checkout can change while the job runs.
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
snap="$res/snapshot"; mkdir -p "$snap"; cp -r "$repo/bench" "$repo/stack" "$snap/"
repo="$snap"
nodes=($(scontrol show hostnames "$SLURM_NODELIST"))
echo "job $SLURM_JOB_ID on ${nodes[*]}, roles $G5_ROLES, commit $G5_GIT_COMMIT"
i=0
for role in $G5_ROLES; do
    srun -N1 -n1 -c 256 --cpu-bind=none -w "${nodes[$i]}" --overlap \
        bash "$repo/bench/jobs/chain_role.sh" "$role" "$res" > "$res/role_$role.log" 2>&1 &
    i=$((i + 1))
done
wait
