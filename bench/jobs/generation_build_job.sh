#!/usr/bin/env bash
# One stage of the process build (bench/generation/gen_build_process.sh) on one node, in the pinned image.
#
#   sbatch -A m4958 -C cpu -N 1 ... bench/jobs/generation_build_job.sh <output|grids|flags> <work dir> <tarball> <result dir> [flags]
#
# Under salloc, start it with srun (salloc runs its command on the login node):
#   salloc ... srun -N1 -n1 bash bench/jobs/generation_build_job.sh ...
# A sampler writes the busy threads and memory of the node every 10 s to <result dir>/build_<stage>_samples.txt.
#SBATCH -J g5-gen-build
set -uo pipefail
stage="${1:?stage}"; work="${2:?work dir}"; tarball="${3:?tarball}"; res="${4:?result dir}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
mkdir -p "$work" "$res" "$(dirname "$tarball")"
echo "job ${SLURM_JOB_ID:-nojob} on $(hostname), stage $stage, commit $(git -C "$repo" rev-parse HEAD), work $work"
( while true; do
    used=$(awk '/^MemTotal/ {t = $2} /^MemAvailable/ {a = $2} END {print t - a}' /proc/meminfo)
    echo "$(date +%s.%N) $(head -1 /proc/stat) USED $used"; sleep 10
  done ) > "$res/build_${stage}_samples.txt" &
sampler=$!
export G5_G4DATA="${G5_G4DATA:-/tmp}"
export G5_MOUNTS="$(dirname "$work"):$(dirname "$tarball")"
cd "$work" && "$repo/stack/run_in_image.sh" bash "$repo/bench/generation/gen_build_process.sh" "$stage" "$work" "$tarball" \
    "${@:5}" > "$res/build_${stage}.log" 2>&1
rc=$?
kill "$sampler" 2>/dev/null
cp "$work/timeline.txt" "$res/build_timeline.txt" 2>/dev/null
echo "stage $stage rc=$rc"
exit $rc
