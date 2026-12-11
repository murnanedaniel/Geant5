#!/usr/bin/env bash
# em_tune.sh dry | census <runs> | time "<arms>" <run>: tuning of the drop, frozen copy bttune_snap
#SBATCH -J g5-wp9-tune
#SBATCH -o emtune-%j.out
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9; source $W/env_wgate.sh; unset G5_STEERING_ARGS G5_PRELOAD
export G5_TUNE_INPUT=/global/cfs/cdirs/m4958/data/ColliderML/simulation/hard_scatter/ttbar/v1/runs G5_PLUGIN_PATH=$W/cache/plugin_bt1 G5_EXTRA_MOUNTS=/global/cfs/cdirs/m4958/data:$PSCRATCH/geant5_wp9
export G5_INPUT=$G5_TUNE_INPUT/1187/events.hepmc G5_SCREEN_TAR=$G5_LAB/wp2/cache/builds/pgo-tls-name-tracks-5dfb0389dbec.tar
if [ "$1" = dry ]; then
    export G5_REPO_DIR=$W/btune G5_SCRATCH=$PSCRATCH/geant5_wp9/login_tmp/tunedry_$$ G5_SCREEN_TAR= G5_SCREEN_G4DATA=$G5_LAB/wp0/cache/g4data G5_NO_G4DATA=1
    export G5_MOUNTS=$G5_LAB:$PSCRATCH; [ "$2" = time ] || [ "$2" = pileup ] || { G5_TUNE_PROCS=1 G5_TUNE_THREADS=2 G5_TUNE_EVENTS=2 bash $G5_REPO_DIR/bench/jobs/em_tune_node.sh $G5_SCRATCH/res census 1187; echo "census rc=$?"; }
    [ "$2" != pileup ] || { export G5_TUNE_INPUT=/global/cfs/cdirs/m4958/data/ColliderML/simulation/hard_scatter/pileup_only/v2/runs G5_TUNE_NAME=events_pileup.hepmc3 G5_TUNE_PREFIX=pu; G5_TUNE_PROCS=1 G5_TUNE_THREADS=2 G5_TUNE_EVENTS=20 bash $G5_REPO_DIR/bench/jobs/em_tune_node.sh $G5_SCRATCH/res census 165; echo "pileup rc=$?"; ls $G5_SCRATCH/res; exit; }
    G5_SCREEN_LAST_CORE=3 G5_TUNE_PROCS=1 G5_TUNE_EVENTS=2 bash $G5_REPO_DIR/bench/jobs/em_tune_node.sh $G5_SCRATCH/res time "all03 safe1 ecal03_h_safe1" 1187; echo "time rc=$?"; exit
fi
export G5_REPO_DIR=$W/btsnap G5_SCRATCH=/tmp/g5tune; res=$W/results/tune
for x in $G5_INPUT $G5_SCREEN_TAR $G5_G4DATA_SRC $G5_PLUGIN_PATH/libGeant5Bench.so; do [ -s $x ] || { echo "missing $x"; exit 2; }; done; [ -z "$(git -C $G5_REPO_DIR status --porcelain)" ] || { echo "not clean"; exit 2; }
[ "$1" = check ] && { git -C $G5_REPO_DIR log -1 --format=%h; echo "check passed"; exit; }
if [ "$1" = pileup ]; then shift; export G5_REPO_DIR=$W/finalsnap G5_TUNE_INPUT=/global/cfs/cdirs/m4958/data/ColliderML/simulation/hard_scatter/pileup_only/v2/runs G5_TUNE_NAME=events_pileup.hepmc3 G5_TUNE_PREFIX=pu G5_TUNE_EVENTS=625; res=$PSCRATCH/geant5_wp9/census_pileup; mkdir -p $res
    [ -z "$(git -C $G5_REPO_DIR status --porcelain)" ] || { echo "not clean"; exit 2; }; for i in "$@"; do [ -s $G5_TUNE_INPUT/$i/events_pileup.hepmc3 ] || { echo "missing $i"; exit 2; }; done; [ -z "${CHECK:-}" ] || { echo "pileup check passed: $*"; exit; }; set -- census "$@"; fi
kind=$1; shift; bash $G5_REPO_DIR/bench/jobs/em_tune_node.sh $res $kind "$@"; rc=$?; echo "$kind rc=$rc"; exit $rc
