#!/usr/bin/env bash
# em_gate.sh check | array task k (0 to 13): batch k of the 80 runs of the 25 ns gate for born2, 6 runs on one node, with layers and HCal cells
#SBATCH -J g5-wp9-emgate
#SBATCH -o emgate-%A_%a.out
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9/env_wgate.sh; unset G5_STEERING_ARGS
export G5_REPO_DIR=$G5_LAB/wp9/emsnap G5_WINDOW_BUILD_KEY=5dfb0389dbec G5_PLUGIN_PATH=$G5_LAB/wp9/cache/plugin_em2 G5_GATE_LAYERS=$PSCRATCH/geant5_wp9/gate_born2
# The reference summaries (job 62936784) have the truth rule --keep-rule. The first try (62968557) had an old window program and declared the other rule.
export G5_WINDOW_TRUTH=keep-rule G5_WINDOW_BIN=$G5_LAB/wp9/cache/window_2b97dd9/bin/readout_window; v=pgo-tlsp-name-tracks-tbbmalloc-w25-walk-drop
# G5_BATCH_SUFFIX=r puts the repeat of a failed batch next to the first attempt (b10r). A folder that exists is refused then.
one() { k=$1; all=($(<$G5_LAB/gate/ref_runs.txt)); [ ${#all[@]} = 80 ] || { echo "run list ${#all[@]}"; return 2; }; rs=(${all[@]:$((k * 6)):6}); res=$G5_RESULTS/gate_born2_keep/b$(printf %02d $k)$G5_BATCH_SUFFIX
    for f in "$G5_WINDOW_BIN" "$G5_PLUGIN_PATH/libGeant5Bench.so" "$G5_CML_SETUP" "$G5_G4DATA_SRC" $G5_BUILD_CACHE/pgo-tls-name-tracks-$G5_WINDOW_BUILD_KEY{,-mt}.tar; do [ -s "$f" ] || { echo "missing $f"; return 2; }; done
    for r in "${rs[@]}"; do for f in "$G5_REF_INPUT/$r.hepmc" "$G5_WINDOW_REF_G4/run_$r/edm4hep.root" "$G5_WINDOW_REF_SUMMARIES/run_$r.parquet" "$G5_WINDOW_REF_CHAIN/runs/$((r-1000))/window.json"; do [ -s "$f" ] || { echo "missing $f"; return 2; }; done
        python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); sys.exit(not (d["window_ns"] == 25 and d["keep_rule"] is True and d["events"] == 1280))' "$G5_WINDOW_REF_CHAIN/runs/$((r-1000))/window.json" || { echo "run $r: the reference has another window or truth rule"; return 2; }; done
    strings "$G5_WINDOW_BIN" | grep -q -- --keep-rule || { echo "old window program"; return 2; }
    grep -q G5_EM_THREAD_END "$G5_PLUGIN_PATH/libGeant5Bench.so" || { echo "old plugin"; return 2; }
    [ -z "$(git -C $G5_REPO_DIR status --porcelain)" ] || { echo "code not clean"; return 2; }; [ ! -e "$res/ok" ] || { echo "$res done before"; return 2; }
    [ -z "${G5_BATCH_SUFFIX:-}" ] || [ ! -e "$res" ] || { echo "$res exists"; return 2; }
    [ "$2" = check ] && { echo "checks passed for batch $k: ${rs[*]}"; return 0; }
    mkdir -p "$res" "$G5_GATE_LAYERS"; git -C $G5_REPO_DIR rev-parse HEAD > "$res/code.txt"; sha256sum "$G5_PLUGIN_PATH"/*.so >> "$res/code.txt"
    bash $G5_REPO_DIR/bench/jobs/window_gate_tmp_node.sh "$res" "$v" "${rs[@]}"; rc=$?; [ $rc = 0 ] && date > "$res/ok"; echo "batch $k rc=$rc"; return $rc; }
if [ "$1" = check ]; then for k in $(seq 0 13); do one $k check; done; exit; fi
one ${SLURM_ARRAY_TASK_ID:?}
