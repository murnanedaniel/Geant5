#!/usr/bin/env bash
# Four nodes, one quarter of the golden file each (bench/jobs/chain_golden.sh). About 20 minutes.
#   source bench/jobs/env_perlmutter.sh
#   sbatch -A $G5_ACCOUNT -C cpu -q debug -N 4 -t 00:30:00 --exclusive -J g5-chain-golden bench/jobs/chain_golden_job.sh
set -uo pipefail
: "${G5_WORK:?source bench/jobs/env_perlmutter.sh first}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
[ -f "$repo/bench/bench.py" ] || repo="$G5_CHAIN_REPO"
res="$G5_WORK/runs/golden/$SLURM_JOB_ID"
mkdir -p "$res"
nodes=($(scontrol show hostnames "$SLURM_NODELIST"))
echo "job $SLURM_JOB_ID on ${nodes[*]}"
for q in 0 1 2 3; do
    srun -N1 -n1 -c 256 --cpu-bind=none -w "${nodes[$q]}" --overlap \
        bash "$repo/bench/jobs/chain_golden.sh" "$q" "$res" > "$res/role_q$q.log" 2>&1 &
done
wait
n=$(ls "$G5_SCRATCH"/golden/q*/g4/w*/edm4hep.root 2>/dev/null | wc -l)
echo "$n of 64 worker outputs"
[ "$n" -eq 64 ]
