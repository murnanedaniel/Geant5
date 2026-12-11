#!/usr/bin/env bash
# Two builds of the process on the same channel jobs, side by side on a quiet node (bench/generation/gen_channel_pairs.sh).
#
#   sbatch -A m4958 bench/jobs/generation_pairs_job.sh <build a.tgz> <build b.tgz> <task file> <result file>
#SBATCH -J g5-gen-pairs
#SBATCH -C cpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH -t 00:30:00
#SBATCH --exclusive
set -uo pipefail
repo="${G5_REPO_DIR:?checkout to run from}"
a="$(realpath "$1")"; b="$(realpath "$2")"; tasks="$(realpath "$3")"; out="$4"
w="/tmp/g5pairs_$USER"; rm -rf "$w"; mkdir -p "$w" && cd "$w" || exit 2
echo "job $SLURM_JOB_ID on $(hostname), commit $(git -C "$repo" rev-parse HEAD), $(sha256sum "$a" "$b" | cut -c1-16 | tr '\n' ' ')" > "$out"
G5_G4DATA=/tmp G5_MOUNTS="$w:$(dirname "$a"):$(dirname "$b")" "$repo/stack/run_in_image.sh" \
    bash "$repo/bench/generation/gen_channel_pairs.sh" "$w" "$a" "$b" "$tasks" 900 >> "$out" 2>&1
rc=$?; echo "done rc=$rc" >> "$out"; rm -rf "$w"; exit $rc
