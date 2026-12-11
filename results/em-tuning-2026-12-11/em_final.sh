#!/usr/bin/env bash
# em_final.sh check | array task k: final gate of the tuned drop, 80 runs in batches of 6. Tasks 0 to 13: official options with the drop; 14 to 27: the same without it.
#SBATCH -J g5-wp9-final
#SBATCH -o emfinal-%A_%a.out
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9/env_wgate.sh; unset G5_STEERING_ARGS G5_PRELOAD
export G5_REPO_DIR=$G5_LAB/wp9/finalsnap G5_WINDOW_BUILD_KEY=5dfb0389dbec G5_PLUGIN_PATH=$G5_LAB/wp9/cache/plugin_bt1
export G5_WINDOW_TRUTH=keep-rule G5_WINDOW_BIN=$G5_LAB/wp9/cache/window_2b97dd9/bin/readout_window
# G5_BATCH_SUFFIX=r puts the repeat of a failed batch next to the first attempt. A folder that exists is refused.
one() { t=$1; k=$((t % 14)); v=official-drop; [ $t -lt 14 ] || v=official; all=($(<$G5_LAB/gate/ref_runs.txt)); [ ${#all[@]} = 80 ] || { echo "run list ${#all[@]}"; return 2; }; rs=(${all[@]:$((k * 6)):6})
    top=gate_final; [ -z "${TEST:-}" ] || { top=gate_final_test; rs=(${all[0]}); }; res=$G5_RESULTS/$top/$v/b$(printf %02d $k)${G5_BATCH_SUFFIX:-}; export G5_GATE_LAYERS=$PSCRATCH/geant5_wp9/$top/$v
    for f in "$G5_WINDOW_BIN" "$G5_PLUGIN_PATH/libGeant5Bench.so" "$G5_CML_SETUP" "$G5_G4DATA_SRC" $G5_BUILD_CACHE/pgo-tls-name-tracks-$G5_WINDOW_BUILD_KEY{,-mt}.tar; do [ -s "$f" ] || { echo "missing $f"; return 2; }; done
    for r in "${rs[@]}"; do for f in "$G5_REF_INPUT/$r.hepmc" "$G5_WINDOW_REF_G4/run_$r/edm4hep.root" "$G5_WINDOW_REF_SUMMARIES/run_$r.parquet" "$G5_WINDOW_REF_CHAIN/runs/$((r-1000))/window.json"; do [ -s "$f" ] || { echo "missing $f"; return 2; }; done
        python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); sys.exit(not (d["window_ns"] == 25 and d["keep_rule"] is True and d["events"] == 1280))' "$G5_WINDOW_REF_CHAIN/runs/$((r-1000))/window.json" || { echo "run $r: the reference has another window or truth rule"; return 2; }; done
    strings "$G5_WINDOW_BIN" | grep -q -- --keep-rule || { echo "old window program"; return 2; }
    grep -q G5_EM_DROP "$G5_PLUGIN_PATH/libGeant5Bench.so" || { echo "old plugin"; return 2; }
    ( source "$G5_REPO_DIR/bench/jobs/buildopt_variants.sh"; variant $v && [ "$V_OFFICIAL" = 1 ] && [ -n "$V_EM" ] ) || { echo "no variant $v"; return 2; }
    [ -z "$(git -C $G5_REPO_DIR status --porcelain)" ] || { echo "code not clean"; return 2; }; [ ! -e "$res" ] || { echo "$res exists"; return 2; }
    [ "${2:-}" = check ] && { echo "checks passed for task $t, $v batch $k: ${rs[*]}"; return 0; }
    mkdir -p "$res" "$G5_GATE_LAYERS"; git -C $G5_REPO_DIR rev-parse HEAD > "$res/code.txt"; sha256sum "$G5_PLUGIN_PATH"/*.so >> "$res/code.txt"
    bash $G5_REPO_DIR/bench/jobs/window_gate_tmp_node.sh "$res" "$v" "${rs[@]}"; rc=$?; [ $rc = 0 ] && date > "$res/ok"; echo "task $t $v batch $k rc=$rc"; return $rc; }
# test: one run with each variant, to test the scripts. Its results are not used for the gate.
if [ "${1:-}" = test ]; then TEST=1; for t in 0 14; do one $t ${2:-} || exit; done; exit; fi
if [ "${1:-}" = check ]; then for t in $(seq 0 27); do one $t check || exit; done; exit; fi
one ${SLURM_ARRAY_TASK_ID:?}
