#!/usr/bin/env bash
# One node: today's MadGraph (3.5.9) against a newer release, same cards and same accuracy of the second grid step.
#
#   sbatch ... bench/jobs/generation_version_job.sh <work dir> <result dir> <MadGraph dir>
#
#   1. old: today's process with copied Born evaluations and the official flags, with the grids of $G5_OLD_GRIDS. Its events run at low
#      priority beside step 2, because writing the new process and the last channels of the grid steps leave most cores idle.
#   2. new: the process written by <MadGraph dir> with the same cards, flags and patch, then both grid steps (req_acc 0.003).
#   3. the events of the new process, alone on the node once the old ones have ended.
# gen_version_post.sh writes the observables of each run as soon as it ends and drops its HepMC file.
# The new process is kept as <work dir>/new.tgz, its unpacked directory stays in <work dir>/build until the job ends well.
# G5_NO_OLD=1 leaves out the old sample (then G5_OLD_GRIDS isn't needed). G5_POINT_WEIGHTS=1 builds the new process with gen_point_weights.py.
#SBATCH -J g5-gen-version
set -uo pipefail
work="${1:?work dir}"; res="${2:?result dir}"; mg="${3:?MadGraph dir}"
repo="${G5_REPO_DIR:?}"; gen="$repo/bench/generation"
no_old="${G5_NO_OLD:-0}"
tarball="${G5_GEN_TARBALL:?}"; : "${G5_PDFSET_DIR:?}"
if [ "$no_old" = 1 ]; then grids="$tarball"; else grids="${G5_OLD_GRIDS:?}"; fi
flags="-O3 -march=znver3 -ffp-contract=off"; acc=0.003
events="${G5_EVENTS:-17500}"; runs="${G5_RUNS:-132}"; old_seed="${G5_OLD_SEED:-93000003}"; new_seed="${G5_NEW_SEED:-94000003}"
end=$(( $(date +%s) + ${G5_SECONDS:?seconds of the time limit} ))
for f in "$tarball" "$grids" "$mg/bin/mg5_aMC" "$mg/input/mg5_configuration.txt" "$G5_PDFSET_DIR"; do [ -e "$f" ] || { echo "missing: $f"; exit 2; }; done
mkdir -p "$work/packs" "$res" || exit 2
tmp="/tmp/g5version_${USER}_${SLURM_JOB_ID:?}"; rm -rf "$tmp"; mkdir -p "$tmp/base" || exit 2
trap 'touch "$work/STOP"; rm -rf "$tmp"' EXIT
rm -f "$work/STOP"
say() { echo "$(date +%T) $*"; }
image() { G5_G4DATA=/tmp "$repo/stack/run_in_image.sh" "$@"; }
say "job $SLURM_JOB_ID on $(hostname), commit $(git -C "$repo" rev-parse HEAD)"
( while true; do echo "$(date +%s) $(head -1 /proc/stat)"; sleep 10; done ) > "$res/node_cpu.txt" & sampler=$!
export G5_GEN_KEEP_LOGS=0
mkdir -p "$work/packs/old" "$work/packs/new"; touch "$work/packs/old/KEEP_LHE" "$work/packs/new/KEEP_LHE" "$work/packs/old/END_FAILED" "$work/packs/new/END_FAILED"

( # old sample, beside the build
    [ "$no_old" = 1 ] && { echo "old sample left out (G5_NO_OLD=1)"; exit 0; }
    tar --no-same-owner -xzf "$tarball" -C "$tmp/base" \
        && cat > "$tmp/flags.sh" <<S && G5_MOUNTS="$tmp" image bash "$tmp/flags.sh" > "$res/old_build.log" 2>&1 \
        && bash "$gen/gen_fold_process.sh" "$tmp/flags.tgz" "$grids" "$tmp/old.tgz" > "$res/old_process.log" 2>&1 || { echo "old process not built"; exit 1; }
G5_BORN_CACHE=1 bash "$gen/gen_build_process.sh" flags "$tmp/base" "$tmp/flags.tgz" "$flags"
S
    rm -rf "$tmp/base" "$tmp/base_flags" "$tmp/flags.tgz"
    cp "$tmp/old.tgz" "$work/old.tgz.part" && mv "$work/old.tgz.part" "$work/old.tgz"
    nice -n 19 bash "$gen/gen_node.sh" old "$res/old.json" "$tmp/old.tgz" "$work/packs/old" 12 16 "$events" "$old_seed" "${G5_OLD_WINDOW:-19000}" 50 1 "$runs"
) > "$res/old.log" 2>&1 &
old=$!
( G5_MOUNTS="$work:$res" image bash "$gen/gen_version_post.sh" "$res/obs" "$work/STOP" 8 "$work/packs/old" "$work/packs/new" ) > "$res/post.log" 2>&1 &
post=$!

rc=0
export G5_MG_DIR="$mg" G5_GEN_FLAGS="$flags" G5_BORN_CACHE=1 G5_REQ_ACC="$acc" G5_NB_CORE=128
cat > "$tmp/new.sh" <<S
export G5_MG_DIR="$G5_MG_DIR" G5_GEN_FLAGS="$flags" G5_BORN_CACHE=1 G5_REQ_ACC="$acc" G5_NB_CORE=128 G5_POINT_WEIGHTS=${G5_POINT_WEIGHTS:-0}
bash "$gen/gen_build_process.sh" output "$work/build" "$tarball" && bash "$gen/gen_build_process.sh" grids "$work/build" "$work/new.tgz"
S
if [ ! -s "$work/new.tgz" ]; then
    say "new process: write, compile, grids"
    G5_MOUNTS="$tmp:$work:$(dirname "$tarball"):$mg" image bash "$tmp/new.sh" > "$res/new_build.log" 2>&1 || { rc=1; say "new process failed"; }
    cp "$work/build/timeline.txt" "$res/new_timeline.txt" 2>/dev/null
fi
say "wait for the old sample"; wait "$old" || rc=1
if [ -s "$work/new.tgz" ]; then
    window=$(( end - $(date +%s) - 2700 )); [ "$window" -gt 9000 ] && window=9000
    say "events of the new process, launch window $window s"
    if [ "$window" -gt 0 ]; then bash "$gen/gen_node.sh" new "$res/new.json" "$work/new.tgz" "$work/packs/new" 16 16 "$events" "$new_seed" "$window" 50 1 "$runs" > "$res/new.log" 2>&1 || rc=1
    else say "no time left for events"; rc=1; fi
fi
touch "$work/STOP"; say "wait for the observables"; wait "$post" || rc=1
kill "$sampler" 2>/dev/null
[ "$rc" = 0 ] && rm -rf "$work/build"
say "done rc=$rc"
exit $rc
