#!/usr/bin/env bash
# Prototype A in event generation: build the process with helreuse in all real-emission files from a finished
# process, then generate events with the same seeds from both and compare the event files as printed.
#   sbatch ... event_job.sh <reference process tgz> <work dir on pscratch> <result dir> [runs] [events]
#SBATCH -J g5-real-events
set -uo pipefail
ref="${1:?reference tgz}"; work="${2:?work}"; res="${3:?results}"; runs="${4:-16}"; events="${5:-2000}"
repo="${G5_REPO_DIR:?}"; gen="$repo/bench/generation"; : "${G5_PDFSET_DIR:?}"
mkdir -p "$work" "$res" || exit 2
tmp="/tmp/g5real_${USER}_${SLURM_JOB_ID:?}"; rm -rf "$tmp"; mkdir -p "$tmp" || exit 2
trap 'rm -rf "$tmp"' EXIT
say() { echo "$(date +%T) $*"; }
say "job $SLURM_JOB_ID on $(hostname), commit $(git -C "$repo" rev-parse HEAD)"
cat > "$tmp/build.sh" <<S
set -eu
cd "$tmp"
tar --no-same-owner -xzf "$ref"
python3 "$gen/real/apply_helreuse.py" madgraph_process
ls -d madgraph_process/SubProcesses/P*/ | xargs -P 32 -I{} bash -c 'cd {} && make madevent_mintMC > make_g5hr.log 2>&1 || { echo "make failed in {}"; exit 255; }'
grep -c . madgraph_process/helreuse.json
tar -czf "$work/a.tgz.part" madgraph_process && mv "$work/a.tgz.part" "$work/a.tgz"
S
say "build"
G5_G4DATA=/tmp G5_MOUNTS="$tmp:$work:$(dirname "$ref")" "$repo/stack/run_in_image.sh" bash "$tmp/build.sh" > "$res/build.log" 2>&1 || { say "build failed"; exit 1; }
rm -rf "$tmp/madgraph_process"
export G5_GEN_KEEP_LOGS=0
rc=0
for v in ref a; do
    tb="$ref"; [ "$v" = a ] && tb="$work/a.tgz"
    mkdir -p "$work/packs/$v"; touch "$work/packs/$v/KEEP_LHE"
    say "events $v"
    bash "$gen/gen_node.sh" "$v" "$res/$v.json" "$tb" "$work/packs/$v" 16 16 "$events" 98000003 3600 50 1 "$runs" > "$res/$v.log" 2>&1 || rc=1
done
say "compare"
n=0; same=0
for d in "$work"/packs/ref/run_*; do
    r=$(basename "$d"); n=$((n + 1))
    a="$work/packs/a/$r/events.lhe.gz"; b="$d/events.lhe.gz"
    if [ -s "$a" ] && [ -s "$b" ] && cmp -s <(zcat "$a") <(zcat "$b"); then same=$((same + 1)); echo "$r identical"
    else echo "$r differ: $(cmp <(zcat "$a") <(zcat "$b") 2>&1 | head -1)"; fi
done > "$res/compare.txt"
say "runs $n, identical LHE files $same"
exit $rc
