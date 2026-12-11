#!/usr/bin/env bash
# Second grid step of the golden process for several folding settings on one node (docs/benchmarks/generation_folding.md).
#
#   sbatch -A m4958 -C cpu -q regular -N 1 -t 04:00:00 --exclusive bench/jobs/generation_fold_grids_job.sh <result dir> <cores per arm> \
#       <name>:<xi>,<y>,<phi>:<req_acc> ...
#
# Builds the process once with copied Born evaluations and -O3 -march=znver3 -ffp-contract=off, then runs the arms side by side.
# Everything large stays in the node's /tmp and is removed at the end; the result directory gets about 11 MB per arm.
# G5_GEN_TARBALL: process with grids. G5_FOLD_PROCESS: a process that is already built (test), then nothing is compiled.
#SBATCH -J g5-fold-grids
set -uo pipefail
res="${1:?result dir}"; cores="${2:?cores per arm}"; shift 2
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"; gen="$repo/bench/generation"
tb="${G5_GEN_TARBALL:-$PSCRATCH/geant5_gen/process/ttbar_fxfx_pr9_ninja.tgz}"
w="/tmp/g5fold_${USER}_${SLURM_JOB_ID:-nojob}_$$"
mkdir -p "$res" "$w/base"; trap 'rm -rf "$w"' EXIT
ulimit -n "$(ulimit -Hn)"
export G5_G4DATA="$w" G5_MOUNTS="$w:$res"
echo "$(date +%T) job ${SLURM_JOB_ID:-none} on $(hostname), commit $(git -C "$repo" rev-parse HEAD), arms: $*"
if [ -n "${G5_FOLD_PROCESS:-}" ]; then
    cp "$G5_FOLD_PROCESS" "$w/process.tgz" || exit 1
else
    tar -xzf "$tb" -C "$w/base" || exit 1
    printf 'export G5_BORN_CACHE=1; exec bash "%s" flags "%s" "%s" "%s"\n' "$gen/gen_build_process.sh" "$w/base" "$w/process.tgz" \
        "-O3 -march=znver3 -ffp-contract=off" > "$w/build.sh"
    ( cd "$w" && "$repo/stack/run_in_image.sh" bash "$w/build.sh" ) > "$res/build.log" 2>&1 < /dev/null || { echo "build failed"; exit 1; }
    rm -rf "$w/base" "$w/base_process"
fi
echo "$(date +%T) process ready"
"$repo/stack/run_in_image.sh" bash "$gen/copy_sysfiles.sh" "$w/sys" > "$res/copy_sysfiles.log" 2>&1 || { echo "copy of the system files failed"; exit 1; }
export G5_RUN_ARGS="-v $w/sys/bin:/usr/bin:ro -v $w/sys/lib:/usr/lib/x86_64-linux-gnu:ro -v $w/sys/locale:/usr/lib/locale:ro -v $w/sys/zoneinfo:/usr/share/zoneinfo:ro -v $w/sys/ld.so.cache:/etc/ld.so.cache:ro"
printf 'export G5_FOLD_ONLY="%s"; exec bash "%s" "%s" "%s" "%s" %s %s\n' "${G5_FOLD_ONLY:-}" "$gen/gen_fold_grids.sh" "$w/process.tgz" "$w/arms" "$res" \
    "$cores" "$*" > "$w/arms.sh"
"$repo/stack/run_in_image.sh" bash "$w/arms.sh" < /dev/null; rc=$?
echo "$(date +%T) end rc=$rc"
exit $rc
