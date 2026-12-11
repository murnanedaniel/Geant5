#!/usr/bin/env bash
# em_layers_repeat.sh check | dry | array task t (task number of the gate, em_final.sh): the layers of the 12 batches that stopped at the check on late hits
#SBATCH -J g5-wp9-layers
#SBATCH -o emlayers-%A_%a.out
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9; source $W/env_wgate.sh; unset G5_STEERING_ARGS G5_PRELOAD
export G5_REPO_DIR=$W/finalsnap G5_WINDOW_BUILD_KEY=5dfb0389dbec G5_PLUGIN_PATH=$W/cache/plugin_bt1 G5_WINDOW_BIN=$W/cache/window_2b97dd9/bin/readout_window G5_REF_LAYERS=$PSCRATCH/geant5_wp9/gate_born2
want="4 6 9 10 11 14 15 16 20 22 23 24"; all=($(<$G5_LAB/gate/ref_runs.txt)); script=$W/btune/bench/jobs/gate_layers_repeat_node.sh
one() { t=$1; k=$((t % 14)); v=official-drop; [ $t -lt 14 ] || v=official; rs=(${all[@]:$((k * 6)):6}); kept=$W/results/window/gate_final/$v/b$(printf %02d $k); out=$PSCRATCH/geant5_wp9/gate_final_repeat/$v
    [[ " $want " == *" $t "* ]] && [ ! -e $kept/ok ] || { echo "task $t is not one of the 12"; return 2; }; [ "$(head -1 $kept/code.txt)" = "$(git -C $G5_REPO_DIR rev-parse HEAD)" ] && [ -z "$(git -C $G5_REPO_DIR status --porcelain)" ] || { echo "other code"; return 2; }
    [ "$(sed -n 2p $kept/code.txt | cut -d' ' -f1)" = "$(sha256sum $G5_PLUGIN_PATH/libGeant5Bench.so | cut -d' ' -f1)" ] || { echo "other plugin"; return 2; }
    for r in ${rs[@]}; do for f in $G5_REF_INPUT/$r.hepmc $kept/runs/$r/{run.json,window.json,ddsim.log.gz} $G5_REF_LAYERS/{layers,cells}_${r}_ref.npz; do [ -s $f ] || { echo "missing $f"; return 2; }; done; for f in $out $PSCRATCH/geant5_wp9/gate_final/$v; do [ ! -e $f/layers_${r}_cand.npz ] || { echo "$f has run $r"; return 2; }; done; done
    for f in $G5_WINDOW_BIN $G5_G4DATA_SRC $G5_BUILD_CACHE/pgo-tls-name-tracks-$G5_WINDOW_BUILD_KEY{,-mt}.tar; do [ -s $f ] || { echo "missing $f"; return 2; }; done
    [ "${2:-}" = check ] && { echo "checks passed for task $t, $v batch $k: ${rs[*]}"; return; }; bash $script $kept $v $out ${rs[@]}; rc=$?; echo "task $t rc=$rc"; return $rc; }
case "${1:-}" in
    check) for t in $want; do one $t check || exit; done ;;
    dry) D=$PSCRATCH/geant5_wp9/login_tmp/repeatdry_$$; mkdir -p $D; export G5_REPEAT_TMP=$D/tmp G5_INSTALL=$D/install G5_REPEAT_G4DATA=$G5_LAB/wp0/cache/g4data G5_NO_G4DATA=1 G5_REF_EVENTS=2 G5_WINDOW_THREADS=2; bash $script $W/results/window/gate_final/official-drop/b04 official-drop $D/out 1048; echo "dry rc=$?"; cat $D/out/*.check.txt | cut -c1-200; ls $D/out ;;
    *) one ${SLURM_ARRAY_TASK_ID:?} ;;
esac
