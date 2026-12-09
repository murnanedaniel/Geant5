#!/usr/bin/env bash
# Field and navigation census (WP9) on one node: eight single-thread ddsim runs of 16
# golden events each (events 0 to 127), with the census actions of bench/plugin attached.
# Run 0 (events 0 to 15) is fingerprinted against the stock single-thread reference, to
# show that the census leaves the output unchanged.
#
#   source bench/jobs/env_perlmutter.sh
#   G5_PLUGIN_PATH=<census plugin> sbatch -A m4958 -q debug -C cpu -N 1 -t 30 bench/jobs/census_job.sh <result dir>
#SBATCH -J g5-wp9-census
#SBATCH -o census-%j.out
set -uo pipefail
res="${1:?result dir}"
source "${G5_REPO_DIR:?export G5_REPO_DIR (sbatch copies the script)}/bench/jobs/node_setup.sh"
scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/census"
mkdir -p "$res" "$scr"
cd "$scr"
REF="$G5_REPO_DIR/results/baseline-2026-12-08/62875347/fingerprint_stock_T1_first16.json"
stamp "census, results in $res, commit $G5_GIT_COMMIT, plugin $G5_PLUGIN_PATH"
for i in 0 1 2 3 4 5 6 7; do
    d="$scr/r$i"; mkdir -p "$d"
    taskset -c $((i * 2)) "$G5_REPO_DIR/stack/run_in_image.sh" python3 "$G5_REPO_DIR/stack/ddsim_golden.py" \
        --input "$G5_INPUT" --output "$d/edm4hep.root" --events 16 --skip $((i * 16)) --threads 1 --seed 1001 \
        --census "$d/census.json" > "$d/run.log" 2>&1 &
done
wait
stamp "runs done"
for i in 0 1 2 3 4 5 6 7; do
    mkdir -p "$res/r$i"
    cp "$scr/r$i/census.json" "$res/r$i/" 2>/dev/null
    grep -E "G5_DDSIM_DONE|G5_LIBS" "$scr/r$i/run.log" > "$res/r$i/libs.txt"
    tail -n 30 "$scr/r$i/run.log" > "$res/r$i/run_tail.log"
done
inimage python3 "$G5_REPO_DIR/bench/gate/bitwise.py" fingerprint "$scr/r0/edm4hep.root" -o "$res/r0/fingerprint.json" > /dev/null 2>&1
inimage python3 "$G5_REPO_DIR/bench/gate/bitwise.py" compare "$REF" "$res/r0/fingerprint.json" \
    --json "$res/r0/bitwise_vs_reference.json" | tail -1 | sed "s/^/r0 vs stock reference: /"
stamp "census job ended"
