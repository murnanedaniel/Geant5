#!/usr/bin/env bash
# Step 2 of docs/benchmarks/generation_sampling_design.md: fit option A on the recorded trial points, one node.
#   sbatch -A m4958 -C cpu -q regular -N 1 -t 01:00:00 --exclusive bench/jobs/sampling_fit_job.sh <pack dir> <out dir>
#SBATCH -J g5-samp-fit
set -euo pipefail
src="${1:?pack dir with run_*/g5rec.tar}"; out="${2:?out dir}"
repo="${G5_REPO_DIR:?set G5_REPO_DIR}"
py=/global/common/software/nersc/pe/conda-envs/26.11.0/python-3.13/nersc-python/bin/python
# pre-flight: everything the step needs, before the work
[ -x "$py" ] || { echo "no $py"; exit 2; }
[ -f "$repo/bench/generation/sampling/fit_bounds.py" ] || { echo "no fit_bounds.py in $repo"; exit 2; }
n=$(ls "$src"/run_*/g5rec.tar 2>/dev/null | wc -l); [ "$n" -ge 8 ] || { echo "only $n recordings in $src"; exit 2; }
mkdir -p "$out"
echo "job ${SLURM_JOB_ID:-none} on $(hostname), commit $(git -C "$repo" rev-parse HEAD), $n recordings"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
/usr/bin/time -v "$py" "$repo/bench/generation/sampling/fit_bounds.py" "$src" "$out" --workers 120 2> "$out/time.txt"
tail -n 20 "$out/time.txt" | grep -E 'Elapsed|Maximum resident'
