#!/usr/bin/env bash
#SBATCH --job-name=g5-baseline
#SBATCH --constraint=cpu
#SBATCH --qos=interactive
#SBATCH --nodes=4
#SBATCH --time=02:00:00
#SBATCH --exclusive
# The as-shipped baseline of the golden unit (deliverable D0.1), four nodes side by side:
#   node 0  throughput: three repeats, another seed, a pinned run, output sizes, gate tools
#   node 1  thread scaling 1 to 256, memory time series
#   node 2  process x thread packing
#   node 3  single thread, cost map, reproducibility, single particles, geantinos
#
#   source bench/jobs/env_perlmutter.sh
#   sbatch -A $G5_ACCOUNT -o $G5_WORK/runs/baseline/slurm-%j.out bench/jobs/baseline.sbatch
#
# Results: $G5_WORK/runs/baseline/<job id>/*.json
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}"
repo="${G5_REPO_DIR:-$SLURM_SUBMIT_DIR}"
res="$G5_WORK/runs/baseline/$SLURM_JOB_ID"
mkdir -p "$res"
export G5_GIT_COMMIT="$(git -C "$repo" rev-parse HEAD)$(git -C "$repo" status --porcelain | head -1 | sed 's/.*/-dirty/')"
# The digest of the local image is checked by stack/run_in_image.sh. If this node cannot
# inspect the image store, say so and go on: the check then rests on the submit host.
if ! G5_G4DATA=/tmp "$repo/stack/run_in_image.sh" true >/dev/null 2>"$res/digest_check.log"; then
    echo "WARNING: image digest check failed on $(hostname): $(cat "$res/digest_check.log")"
    export G5_SKIP_DIGEST_CHECK=1
fi
echo "job $SLURM_JOB_ID on $SLURM_NODELIST, commit $G5_GIT_COMMIT, results $res"
i=0
for role in throughput threads packing costmap; do
    srun -N1 -n1 -c 256 --cpu-bind=none -r $i --exact \
        bash "$repo/bench/jobs/baseline_role.sh" "$role" "$res" > "$res/role_$role.log" 2>&1 &
    i=$((i + 1))
done
wait
echo "done"
