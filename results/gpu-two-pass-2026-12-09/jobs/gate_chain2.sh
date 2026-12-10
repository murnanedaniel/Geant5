#!/usr/bin/env bash
# gate_chain.sh <g4 dir> <result dir> <run>... : chain after Geant4 and summaries, all large files in /tmp
g4=$1 res=$2; shift 2
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp6/env_rw.sh
export G5_REPO_DIR=$W/wp5/Geant5_gate G5_SCRATCH=/tmp/g5chainfix_$SLURM_JOB_ID G5_CML_MOUNTS="$G5_CML_MOUNTS:/tmp" G5_NO_G4DATA=1 G5_EXTRA_MOUNTS=$PSCRATCH/geant5_gate G5_REF_DIGI_THREADS=$(( $(nproc) / $# ))
unset G5_WINDOW G5_PLUGIN_PATH; mkdir -p $G5_SCRATCH $res
bash $G5_REPO_DIR/bench/gate/reference_chain.sh $g4 $G5_SCRATCH/chain $res/chain $res/summaries $G5_REF_INPUT "$@" > $res/chain.log 2>&1; rc=$?; grep "stage\|done\|fail" $res/chain.log | grep -v schema; exit $rc
