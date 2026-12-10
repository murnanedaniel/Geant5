#!/usr/bin/env bash
# Calorimeter stepping study (docs/benchmarks/calo_steps.md): one list of roles per node
# (bench/jobs/calo_role.sh).
#   source bench/jobs/env_perlmutter.sh     # plus G5_SOURCES and G5_HEPEM_SRC
#   G5_ROLES="long:stock long:combined long:hepem_wdt screen:stock,combined,hepem_wdt+long:hepem" \
#   salloc -A $G5_ACCOUNT -C cpu -q interactive -N 4 -t 02:00:00 --exclusive -J g5-calo bash bench/jobs/calo_job.sh
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
res="${G5_RESULTS:-$G5_WORK/runs/calo}/$SLURM_JOB_ID"
mkdir -p "$res"
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
if ! srun -N1 -n1 env G5_G4DATA=/tmp "$repo/stack/run_in_image.sh" true > "$res/image_check.log" 2>&1; then
    echo "image check failed on the compute node:"; cat "$res/image_check.log"
    exit 2
fi
echo "job $SLURM_JOB_ID on $SLURM_NODELIST, commit $G5_GIT_COMMIT, results $res"
nodes=($(scontrol show hostnames "$SLURM_NODELIST"))
i=0; pids=(); bad=0
for roles in ${G5_ROLES:?set G5_ROLES}; do
    srun -N1 -n1 -c 256 --cpu-bind=none -w "${nodes[$i]}" --overlap \
        bash "$repo/bench/jobs/calo_role.sh" "$roles" "$res" > "$res/node_$i.log" 2>&1 &
    pids+=($!); i=$((i + 1))
done
for p in "${pids[@]}"; do wait "$p" || bad=$((bad + 1)); done
echo "done, $bad nodes failed"
[ "$bad" -eq 0 ]
