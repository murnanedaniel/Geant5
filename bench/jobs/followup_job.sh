#!/usr/bin/env bash
# Follow-up to the baseline job: function-level profile, from-source builds with their
# bit-identity checks, and the event generation cost. One role per node.
#
#   source bench/jobs/env_perlmutter.sh
#   export G5_GEN_TARBALL=/path/to/madgraph_process.tgz
#   salloc -A $G5_ACCOUNT -C cpu -q interactive -N 2 -t 01:30:00 --exclusive -J g5-followup \
#       bash bench/jobs/followup_job.sh
#
# G5_ROLES selects the roles (default "profile generation"); "crosscheck" and any baseline
# role can be added, one node each.
# Results: $G5_WORK/runs/baseline/<job id>/
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
res="$G5_WORK/runs/baseline/$SLURM_JOB_ID"
mkdir -p "$res"
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
if ! srun -N1 -n1 env G5_G4DATA=/tmp "$repo/stack/run_in_image.sh" true > "$res/image_check.log" 2>&1; then
    echo "image check failed on the compute node:"; cat "$res/image_check.log"
    exit 2
fi
echo "job $SLURM_JOB_ID on $SLURM_NODELIST, commit $G5_GIT_COMMIT, results $res"
nodes=($(scontrol show hostnames "$SLURM_NODELIST"))
i=0
for role in ${G5_ROLES:-profile generation}; do
    srun -N1 -n1 -c 256 --cpu-bind=none -w "${nodes[$i]}" --overlap \
        bash "$repo/bench/jobs/followup_role.sh" "$role" "$res" > "$res/role_$role.log" 2>&1 &
    i=$((i + 1))
done
wait
echo "done"
