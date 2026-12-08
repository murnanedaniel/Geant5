#!/usr/bin/env bash
# The as-shipped baseline of the golden unit (deliverable D0.1), four nodes side by side:
#   node 0  throughput: three repeats, another seed, a pinned run, output sizes, gate tools
#   node 1  thread scaling 1 to 256, memory time series
#   node 2  process x thread packing
#   node 3  single thread, cost map, reproducibility, single particles, geantinos
#
# Run it inside a four-node allocation. On Perlmutter the interactive QOS takes salloc only:
#
#   source bench/jobs/env_perlmutter.sh
#   salloc -A $G5_ACCOUNT -C cpu -q interactive -N 4 -t 02:00:00 --exclusive -J g5-baseline \
#       bash bench/jobs/baseline_job.sh
#
# With a batch QOS the same script works under sbatch with the same options.
#
# Results: $G5_WORK/runs/baseline/<job id>/*.json
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
res="$G5_WORK/runs/baseline/$SLURM_JOB_ID"
mkdir -p "$res"
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
# stack/run_in_image.sh checks the image against the pin on every call. Test it once on a
# compute node first, so that a node that cannot inspect its image store costs a minute
# and not the allocation.
if ! srun -N1 -n1 env G5_G4DATA=/tmp "$repo/stack/run_in_image.sh" true > "$res/image_check.log" 2>&1; then
    echo "image check failed on the compute node:"; cat "$res/image_check.log"
    exit 2
fi
echo "job $SLURM_JOB_ID on $SLURM_NODELIST, commit $G5_GIT_COMMIT, results $res"
# One role per node, by node name. (A relative node index with -r does not keep the steps
# on separate nodes here.)
nodes=($(scontrol show hostnames "$SLURM_NODELIST"))
i=0
for role in ${G5_ROLES:-throughput threads packing costmap}; do
    srun -N1 -n1 -c 256 --cpu-bind=none -w "${nodes[$i]}" --overlap \
        bash "$repo/bench/jobs/baseline_role.sh" "$role" "$res" > "$res/role_$role.log" 2>&1 &
    i=$((i + 1))
done
wait
echo "done"
