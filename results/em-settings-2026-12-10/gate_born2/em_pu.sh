#!/usr/bin/env bash
# em_pu.sh check <first> <last> | array task k, pileup files 4k+1 to 4k+4:
#   control   tasks 0 to 5: the reference and the reference with other random numbers, no born2
#   pools     ref and born2; needs the file control_passed, written after the verdict on the control. Pools that exist are kept.
#SBATCH -J g5-wp9-empu
#SBATCH -o empu-%A_%a.out
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9; source $W/env_wgate.sh; unset G5_STEERING_ARGS G5_PRELOAD
PU=/global/cfs/cdirs/m4958/data/ColliderML/simulation/hard_scatter/pileup_only/v2/runs; POOL=$PSCRATCH/geant5_wp9/pileup_pool
export G5_PLUGIN_PATH=$W/cache/plugin_em2 G5_INPUT=$G5_LAB/wp0/data/golden/ttbar_pu0_1024.hepmc3 G5_SCREEN_TAR=$G5_LAB/wp2/cache/builds/pgo-tls-name-tracks-5dfb0389dbec.tar G5_SCREEN_TAR_MT=$G5_LAB/wp2/cache/builds/pgo-tls-name-tracks-5dfb0389dbec-mt.tar
export G5_REPO_DIR=$W/emsnap G5_SCRATCH=/tmp/g5empu G5_EXTRA_MOUNTS=$PSCRATCH/geant5_wp9:/global/cfs/cdirs/m4958/data
for x in $G5_INPUT $G5_SCREEN_TAR $G5_SCREEN_TAR_MT $G5_G4DATA_SRC $G5_PLUGIN_PATH/libGeant5Bench.so; do [ -s $x ] || { echo "missing $x"; exit 2; }; done
grep -q G5_EM_THREAD_END $G5_PLUGIN_PATH/libGeant5Bench.so || { echo "old plugin"; exit 2; }; [ -z "$(git -C $W/emsnap status --porcelain)" ] || { echo "not clean"; exit 2; }
if [ "$1" = check ]; then n=0; for i in $(seq $2 $3); do [ -s $PU/$i/events_pileup.hepmc3 ] && n=$((n + 1)) || echo "missing $i"; done; echo "$n files present"; exit; fi
k=${SLURM_ARRAY_TASK_ID:?}; mkdir -p $POOL; fs=(); for i in $(seq $((4 * k + 1)) $((4 * k + 4))); do fs+=("$i:$PU/$i/events_pileup.hepmc3"); done
case "${1:-}" in
    control) arms="ref refb" ;;
    pools) arms="ref born2"; [ -s $POOL/control_passed ] || { echo "the control has not passed"; exit 2; } ;;
    *) echo "control or pools"; exit 2 ;;
esac
bash $G5_REPO_DIR/bench/jobs/em_pileup_node.sh $POOL "$arms" pileup 10000 "${fs[@]}"; rc=$?; echo "task $k rc=$rc"; exit $rc
