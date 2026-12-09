#!/usr/bin/env bash
# Offline cut of the truth record at the calorimeter entry, then the stages after Geant4 on the cut and on the
# uncut files (decision 0009, first step: what breaks downstream before a truth handler is written).
#
#   truth_cut_role.sh <result dir>      (one node; G5_TRUTH_INPUT=<runs dir>, run w in <runs dir>/<w>/edm4hep.root)
#
# The input is a set of stock Geant4 files with every event once in event order, for example the reference arm
# of an order-chain check (bench/jobs/order_chain.sh). Steps:
#   1. bench/truth/calo_truth_cut on every run (statistics in cut_stats/), copies of the uncut files as reference;
#   2. bench/gate/bitwise.py on both sets of Geant4 files: which collections the cut changes;
#   3. tracking, Pandora, tables and packaging on both arms with the v23 configuration and the same seeds;
#   4. fingerprints of every output (bench/chain/fingerprint.py) and a list of what differs, file type by file
#      type and column by column (bench/truth/cut_report.py). Nothing here is a pass or fail: the cut changes
#      the truth by construction, and the report says where.
# G5_TRUTH_HANDLER_POOL=<pool dir>: instead of the offline cut, the files of a pool run with the truncated truth
# record (variants pgo-tlsp-truth-* of buildopt_role.sh, G5_KEEP_GATE_OUTPUT=1). G5_TRUTH_INPUT is then the pool
# with the stock handler, both with w000, w001, ...; bench/chain/unique_events.py puts every event once in order.
# G5_TRUTH_CUT_ARGS: options of the tool, for example --keep-tracker-hits.
# Needs G5_CML_REPO, G5_CML_SETUP and G5_CML_MOUNTS as the chain measurements (docs/benchmarks/chain.md), and the
# tool built by bench/truth/build.sh at G5_TRUTH_CUT_BIN.
res="${1:?result dir}/truth_cut"
mkdir -p "/tmp/g5_g4data_$USER" && touch "/tmp/g5_g4data_$USER/.complete"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
: "${G5_TRUTH_INPUT:?}"; [ -n "${G5_TRUTH_HANDLER_POOL:-}" ] || : "${G5_TRUTH_CUT_BIN:?}"
: "${G5_CML_REPO:?}" "${G5_CML_SETUP:?}" "${G5_CML_MOUNTS:?}"
here="$G5_REPO_DIR/bench/chain"
gate="$G5_REPO_DIR/bench/gate"
base="$G5_SCRATCH/$SLURM_JOB_ID/truth_cut"
n="${G5_TRUTH_RUNS:-32}"; last=$((n - 1)); ev="${G5_TRUTH_EVENTS:-8}"
[ -e "$base" ] && { stamp "$base exists"; exit 2; }
mkdir -p "$res/cut_stats"
export PYTHONWARNINGS=ignore
export G5_MOUNTS="$G5_MOUNTS:$G5_CML_MOUNTS"
stamp "truth cut: $n runs of $G5_TRUTH_INPUT, commit $G5_GIT_COMMIT"

if [ -n "${G5_TRUTH_HANDLER_POOL:-}" ]; then
    for arm in ref cut; do
        pool="$G5_TRUTH_INPUT"; [ "$arm" = cut ] && pool="$G5_TRUTH_HANDLER_POOL"
        for w in $(seq 0 $last); do mkdir -p "$base/$arm/runs/$w"; done
        inimage bash -c 'set -o pipefail; pids=(); for w in $(seq 0 $3); do
                python3 "$0/unique_events.py" "$1/w$(printf %03d $w)/edm4hep.root" "$2/runs/$w/edm4hep.root" 2>/dev/null | tail -1 &
                pids+=($!)
            done; rc=0; for p in "${pids[@]}"; do wait $p || rc=1; done; exit $rc' "$here" "$pool" "$base/$arm" "$last" > "$res/unique_$arm.txt" 2>&1 \
            || { stamp "input rewrite failed ($arm)"; exit 1; }
        stamp "$arm: $(grep -c ": $ev events of" "$res/unique_$arm.txt") of $n files with $ev events"
    done
else
for w in $(seq 0 $last); do
    mkdir -p "$base/ref/runs/$w" "$base/cut/runs/$w"
    cp "$G5_TRUTH_INPUT/$w/edm4hep.root" "$base/ref/runs/$w/edm4hep.root" || { stamp "missing input run $w"; exit 1; }
done
t0=$(date +%s)
inimage bash -c 'pids=(); for w in $(seq 0 $3); do
        "$0" "$1/ref/runs/$w/edm4hep.root" "$1/cut/runs/$w/edm4hep.root" $4 --json "$2/cut_stats/$w.json" > "$2/cut_stats/$w.log" 2>&1 &
        pids+=($!)
    done; rc=0; for p in "${pids[@]}"; do wait $p || rc=1; done; exit $rc' "$G5_TRUTH_CUT_BIN" "$base" "$res" "$last" "${G5_TRUTH_CUT_ARGS:-}" \
    || { stamp "truth cut failed"; exit 1; }
stamp "truth cut done in $(( $(date +%s) - t0 )) s (32 files at once)"
fi
du -sb "$base/ref/runs"/*/edm4hep.root "$base/cut/runs"/*/edm4hep.root > "$res/geant4_file_sizes.txt"

stamp "bitwise comparison of the Geant4 files"
for arm in ref cut; do
    inimage bash -c '
        set -e
        ls "$0"/*/edm4hep.root | xargs -P 32 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json >/dev/null"
        python3 $1/bitwise.py merge $(ls "$0"/*/edm4hep.root.fp.json | sort -V) -o "$2/fingerprint_geant4_$3.json"
    ' "$base/$arm/runs" "$gate" "$res" "$arm"
    rm -f "$base/$arm/runs"/*/edm4hep.root.fp.json
done
inimage python3 "$gate/bitwise.py" compare "$res/fingerprint_geant4_ref.json" "$res/fingerprint_geant4_cut.json" \
    --json "$res/bitwise_geant4_ref_vs_cut.json" > "$res/bitwise_geant4_ref_vs_cut.txt" 2>&1
tail -3 "$res/bitwise_geant4_ref_vs_cut.txt"

stage() {  # stage <arm> <stage> <units> <concurrency> [make_config options]
    local arm="$1" s="$2" u="$3" k="$4"; shift 4
    local d="$base/$arm/runs"
    python3 "$here/make_config.py" "$s" --runs-dir "$d" --events-per-run "$ev" --runs "$n" --out "$res/cfg_${s}_$arm.yaml" "$@" > /dev/null
    python3 "$here/stage.py" "$s" --runs-dir "$d" --config "$res/cfg_${s}_$arm.yaml" --units "$u" --concurrency "$k" \
        --events-per-unit "$ev" --work "$res/work_${s}_$arm" --result "$res/${s}_$arm.json" --label "${s}_$arm" | tail -1
}
# The two arms of a stage run side by side, so stage times compare the arms only roughly.
stamp "tracking"
for arm in ref cut; do stage $arm digi 0-$last $n --set threads=4 & done; wait
stamp "Pandora"
for arm in ref cut; do stage $arm pandora 0-$last $n --set processes=1 --set work_root="$base/pwork_$arm" & done; wait
stamp "tables"
for arm in ref cut; do stage $arm tables 0-$last $n & done; wait
stamp "packaging"
for arm in ref cut; do stage $arm package 0 1 & done; wait
stamp "fingerprints"
for arm in ref cut; do
    inimage python3 "$here/fingerprint.py" make $(for w in $(seq 0 $last); do echo "$base/$arm/runs/$w"; done) "$base/$arm/parquet" \
        --root "$base/$arm" -o "$res/fp_$arm.json.gz" --workers 64 2>&1 | tail -2
    du -sb "$base/$arm/parquet"/*/* > "$res/parquet_sizes_$arm.txt" 2>/dev/null
done
inimage python3 "$here/fingerprint.py" compare "$res/fp_ref.json.gz" "$res/fp_cut.json.gz" --json "$res/compare.json" \
    > "$res/compare.txt" 2>&1
inimage python3 "$G5_REPO_DIR/bench/truth/cut_report.py" "$res" --runs "$n" > "$res/report.txt" 2>&1
cat "$res/report.txt"
stamp "truth cut role done"
