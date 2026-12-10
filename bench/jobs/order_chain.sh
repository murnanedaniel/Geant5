#!/usr/bin/env bash
# The stages after Geant4 on two pools of Geant4 output that hold the same events with the hits
# of some collections in another order (PI decision 0008, docs/benchmarks/hit_order.md).
#   order_chain.sh <reference pool> <candidate pool> <result dir>     (sourced by buildopt_role.sh)
# A pool is <pool>/w000 ... w031, one edm4hep.root each (the one-thread gate of buildopt_role.sh:
# 8 events per file). The stages number and seed events by entry, and the serial run manager
# stores every event twice, so each file is first rewritten with every event once in the order
# of the event numbers (bench/chain/unique_events.py). Each worker's file is then one run. Both arms run the v23 stages with the same configuration and
# seeds: tracking, Pandora, tables, packaging (bench/chain/stage.py). The outputs are then
# fingerprinted in event order (bench/chain/fingerprint.py), and bench/chain/order_verdict.py checks the inputs,
# every stage, the inventory and every differing item against the allow list. The verdict is in
# <result dir>/order_chain/verdict.txt, and the script returns its status.
# Needs G5_CML_REPO, G5_CML_SETUP and G5_CML_MOUNTS as the chain measurements (docs/benchmarks/chain.md).
oc_ref="$1"; oc_cand="$2"; oc_res="$3/order_chain"
: "${G5_CML_REPO:?}" "${G5_CML_SETUP:?}" "${G5_CML_MOUNTS:?}"
oc_here="$G5_REPO_DIR/bench/chain"
oc_base="$G5_SCRATCH/$SLURM_JOB_ID/order_chain_$(basename "$oc_ref")_$(basename "$oc_cand")"
[ -e "$oc_base" ] && { stamp "order chain: $oc_base exists"; return 2; }
echo "reference $oc_ref, candidate $oc_cand" > "$3/order_chain_arms.txt"
oc_ev="${G5_ORDER_CHAIN_EVENTS:-8}"; oc_n="${G5_ORDER_CHAIN_RUNS:-32}"; oc_last=$((oc_n - 1))
mkdir -p "$oc_res"
export PYTHONWARNINGS=ignore
oc_stage() {  # oc_stage <arm> <stage> <units> <concurrency> [make_config options]
    local arm="$1" s="$2" u="$3" k="$4"; shift 4
    local d="$oc_base/$arm/runs"
    python3 "$oc_here/make_config.py" "$s" --runs-dir "$d" --events-per-run "$oc_ev" --runs "$oc_n" --out "$oc_res/cfg_${s}_$arm.yaml" "$@" > /dev/null
    python3 "$oc_here/stage.py" "$s" --runs-dir "$d" --config "$oc_res/cfg_${s}_$arm.yaml" --units "$u" --concurrency "$k" \
        --events-per-unit "$oc_ev" --work "$oc_res/work_${s}_$arm" --result "$oc_res/${s}_$arm.json" --label "${s}_$arm" | tail -1
}
stamp "order chain: every event once, in event order (bench/chain/unique_events.py)"
for arm in ref cand; do
    pool="$oc_ref"; [ "$arm" = cand ] && pool="$oc_cand"
    for w in $(seq 0 $oc_last); do mkdir -p "$oc_base/$arm/runs/$w"; done
    inimage bash -c 'set -o pipefail; pids=(); for w in $(seq 0 $3); do
            python3 "$0/unique_events.py" "$1/w$(printf %03d $w)/edm4hep.root" "$2/runs/$w/edm4hep.root" 2>"$2/unique_$w.err" | tail -1 &
            pids+=($!)
        done; rc=0; for p in "${pids[@]}"; do wait $p || rc=1; done; exit $rc' "$oc_here" "$pool" "$oc_base/$arm" "$oc_last" > "$oc_res/unique_$arm.txt" 2>&1 \
        || { stamp "order chain: input rewrite failed ($arm)"; return 1; }
    echo "$arm: $(grep -c ": $oc_ev events of" "$oc_res/unique_$arm.txt") of $oc_n files with $oc_ev events"
done
# The two arms of a stage run side by side; nothing is timed here.
stamp "order chain: tracking"
for arm in ref cand; do oc_stage $arm digi 0-$oc_last $oc_n --set threads=4 & done; wait
stamp "order chain: Pandora"
for arm in ref cand; do oc_stage $arm pandora 0-$oc_last $oc_n --set processes=1 --set work_root="$oc_base/pwork_$arm" & done; wait
stamp "order chain: tables"
for arm in ref cand; do oc_stage $arm tables 0-$oc_last $oc_n & done; wait
stamp "order chain: packaging"
# The packaging writes chunks of 1,000 events and only chunk 0 is made here, so it has to hold all events.
oc_chunk=(); [ $((oc_ev * oc_n)) -le 1000 ] || oc_chunk=(--set chunk_size=$((oc_ev * oc_n)))
for arm in ref cand; do oc_stage $arm package 0 1 "${oc_chunk[@]}" & done; wait
stamp "order chain: fingerprints"
for arm in ref cand; do
    G5_MOUNTS="$G5_MOUNTS:$G5_CML_MOUNTS" inimage python3 "$oc_here/fingerprint.py" make \
        $(for w in $(seq 0 $oc_last); do echo "$oc_base/$arm/runs/$w"; done) "$oc_base/$arm/parquet" \
        --root "$oc_base/$arm" -o "$oc_res/fp_$arm.json.gz" --workers 64 2>&1 | tail -3
done
inimage python3 "$oc_here/fingerprint.py" compare "$oc_res/fp_ref.json.gz" "$oc_res/fp_cand.json.gz" \
    --json "$oc_res/compare.json" > "$oc_res/compare.txt" 2>&1
# The Geant4 files differ by construction (the order under test), so the comparison above fails;
# the verdict on the stages is order_verdict.py.
inimage python3 "$oc_here/order_verdict.py" "$oc_res" --runs "$oc_n" --events "$oc_ev" --json "$oc_res/verdict.json" > "$oc_res/verdict.txt" 2>&1
oc_rc=$?
cat "$oc_res/verdict.txt"
return $oc_rc
