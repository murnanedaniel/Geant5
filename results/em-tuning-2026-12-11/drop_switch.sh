#!/usr/bin/env bash
#SBATCH -J g5-wp9-switch
#SBATCH -o dropswitch-%j.out
# drop_switch.sh dry | check | identity
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9; source $W/env_wgate.sh; C=$G5_LAB/wp2/cache/builds; unset G5_REPO_DIR G5_PRELOAD G5_STEERING_ARGS
export S_TAR=$C/pgo2-9b4c6a95f7b6.tar S_MT_TAR=$C/pgo2-f7792cc84cf0-mt.tar S_PROFILE=$C/profile-pgo2-a0e9f1887038.tar
export S_BATCHES=$W/runs/event_batches_3b2319b.py S_GATE_TAR=$C/pgo-tls-name-tracks-5dfb0389dbec.tar S_GATE_MT_TAR=$C/pgo-tls-name-tracks-5dfb0389dbec-mt.tar S_GATE_REPO=$W/finalsnap S_GATE_PLUGIN=$W/cache/plugin_bt1
export G5_INPUT=/global/cfs/cdirs/m4958/data/ColliderML/simulation/hard_scatter/ttbar/v1/runs/1187/events.hepmc G5_EXTRA_MOUNTS=/global/cfs/cdirs/m4958/data:$PSCRATCH
if [ "$1" = dry ]; then
    export G5_SCRATCH=$PSCRATCH/geant5_wp9/login_tmp/swdry_$$ G5_NO_G4DATA=1 S_DRY=1 S_PROCS=1 S_THREADS=2; mkdir -p $G5_SCRATCH
    export S_INSTALL=$G5_SCRATCH/install S_BUILD=$G5_SCRATCH/build TMPDIR=$G5_SCRATCH S_EVENTS=2 S_G4DATA=$G5_LAB/wp0/cache/g4data
    bash $W/btune/bench/jobs/drop_switch_node.sh $G5_SCRATCH/res identity; echo "identity rc=$?"
    exit
fi
R=$W/switchsnap; export G5_SCRATCH=/tmp/g5switch
for x in $S_TAR $S_MT_TAR $S_PROFILE $S_GATE_TAR $S_GATE_MT_TAR $S_GATE_PLUGIN/libGeant5Bench.so $G5_INPUT $G5_G4DATA_SRC; do [ -s $x ] || { echo "missing $x"; exit 2; }; done
for x in $R $S_GATE_REPO; do [ -z "$(git -C $x status --porcelain)" ] || { echo "$x not clean"; exit 2; }; done
[ "$(git -C $S_GATE_REPO rev-parse --short=7 HEAD)" = a93eae6 ] || { echo "other gate code"; exit 2; }
kind=$1; [ $kind != check ] || { git -C $R log -1 --format=%h; echo "check passed"; exit; }
bash $R/bench/jobs/drop_switch_node.sh $W/results/switch/${SLURM_JOB_ID:?} $kind; rc=$?; echo "$kind rc=$rc"; exit $rc
