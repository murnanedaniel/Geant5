#!/usr/bin/env bash
# One node. 1,024 golden events per variant: 16 processes x 8 threads x 64 events, disjoint.
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/floor_env.sh
D=$G5_RESULTS/floor_$SLURM_JOB_ID; S=$G5_SCRATCH/floor_$SLURM_JOB_ID; mkdir -p $D $S
source $G5_REPO_DIR/bench/jobs/node_setup.sh; stack_on || exit 1
L="--steering-arg=--retarded-time=25"
run() { n=$1; shift; stamp "start $n"
  bench throughput --input $G5_INPUT --result $D/throughput_$n.json --out-dir $S/$n --procs 16 --threads 8 --events-per-proc 64 --seed 3001 "$@" > $D/$n.log 2>&1
  for w in $S/$n/w*; do grep -h "G5_EM_BANK\|G5_TIME_CUT\|G5_LIBS" $w/log.txt; done > $D/info_$n.txt; stamp "end $n: $(tail -1 $D/$n.log)"; }
if [ "${SLURM_PROCID:-0}" = 0 ]; then
  run control
  run calo25 $L --steering-arg=--em-stop=calo --steering-arg=--em-bank --steering-arg=--em-retarded-time=25
  run all25 $L --steering-arg=--em-stop=all
  run limit25 $L
else
  run control_b
  run calo0 --steering-arg=--em-stop=calo --steering-arg=--em-bank
  run all0 --steering-arg=--em-stop=all
  run calo25nb $L --steering-arg=--em-stop=calo
fi
