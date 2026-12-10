#!/usr/bin/env bash
# Finish the grids of an interrupted process build (bench/generation/gen_resume_grids.py: only the channels
# without a result), check them and pack the process. With all channels done it only collects and packs.
#
#   sbatch -A m4958 -C cpu -q regular -N 1 -t 12:00:00 --exclusive \
#       bench/jobs/generation_resume_job.sh <work dir> <result tarball> <result dir>
#
# Refuses to run while a build job (named g5-gen-build*) is still running, because both would write the same files.
#SBATCH -J g5-gen-resume
set -uo pipefail
work="${1:?work dir}"; tarball="${2:?result tarball}"; res="${3:?result dir}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
q="$(squeue -h -u "$USER" -t RUNNING,COMPLETING -o '%i %j')" || { echo "squeue failed" >&2; exit 2; }
q="$(echo "$q" | awk -v me="${SLURM_JOB_ID:-0}" '$1 != me && ($2 ~ /^g5-gen-build/ || $2 == "g5-gen-resume") {print $1}')"
[ -z "$q" ] || { echo "build job $q is still running, nothing done" >&2; exit 2; }
proc="$work/madgraph_process"
[ -x "$proc/bin/generate_events" ] || { echo "no process in $work" >&2; exit 2; }
mkdir -p "$res"
rm -f "$proc/RunWeb"
export G5_G4DATA="${G5_G4DATA:-/tmp}" G5_MOUNTS="$work:$(dirname "$tarball")"
echo "job ${SLURM_JOB_ID:-nojob} on $(hostname), commit $(git -C "$repo" rev-parse HEAD)"
python3 "$repo/bench/generation/gen_resume_grids.py" "$proc" --dry-run
printf 'export HOME="%s"\nexec python3 "%s" "%s" --nb-core %s\n' "$work" "$repo/bench/generation/gen_resume_grids.py" \
    "$proc" "$(nproc)" > "$work/resume.sh"
"$repo/stack/run_in_image.sh" bash "$work/resume.sh" > "$res/resume_grids.log" 2>&1
rc=$?
echo "resume rc=$rc"
[ "$rc" = 0 ] || exit 1
n=$(ls "$proc"/SubProcesses/P*/GF*/res_1.dat 2>/dev/null | wc -l)
g=$(ls "$proc"/SubProcesses/P*/GF*/mint_grids 2>/dev/null | wc -l)
echo "channels with results $n, with grids $g"
[ "$n" = 498 ] && [ "$g" = 498 ] && [ -s "$proc/SubProcesses/job_status.pkl" ] \
    && grep "Total cross section" "$proc/Events/run_build/summary.txt" || { echo "not complete" >&2; exit 1; }
tar -czf "$tarball.part" -C "$work" madgraph_process && mv "$tarball.part" "$tarball" && ls -l "$tarball"
