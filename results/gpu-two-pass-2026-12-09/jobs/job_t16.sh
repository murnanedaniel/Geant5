#!/usr/bin/env bash
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q debug
#SBATCH -N 2
#SBATCH --exclusive
#SBATCH -t 00:30:00
#SBATCH -J g5-wp5-t16
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/t16_%j.out
# Timing only, full build stack, 25.5 ns limit, 512 events per process, outputs on the node's /tmp (nothing on scratch).
# Node 0: Geant4 in one pass with the slab walk of WP10, 16 x 16. Node 1: first pass with bank, without and with the walk.
if [ -z "${SLURM_PROCID:-}" ] || [ "${1:-}" != node ]; then
  cp "$0" /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/t16_$SLURM_JOB_ID.sh
  srun -N 2 -n 2 --ntasks-per-node 1 -c 256 --cpu-bind=none bash /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/t16_$SLURM_JOB_ID.sh node; exit
fi
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/floor_env.sh
export G5_REPO_DIR=$W/wp5/Geant5_run G5_PLUGIN_PATH=$W/wp5/cache/plugin_run2
D=$G5_RESULTS/t16_$SLURM_JOB_ID; S=/tmp/g5_t16_$SLURM_JOB_ID; mkdir -p $D $S
source $G5_REPO_DIR/bench/jobs/node_setup.sh; stack_on || exit 1
L="--steering-arg=--late-limit=25.5"; P1="--steering-arg=--em-stop=calo --steering-arg=--em-bank --steering-arg=--em-retarded-time=25.5"
run() { n=$1 t=$2 seed=$3; shift 3; stamp "start $n"
  bench throughput --input $G5_INPUT --result $D/throughput_$n.json --out-dir $S/$n --procs 16 --threads $t --events-per-proc 512 --same-events --rotate-events 1024 --seed $seed "$@" > $D/$n.log 2>&1
  for w in $S/$n/w*; do grep -h "G5_EM_BANK\|G5_WINDOW\|G5_LIBS" $w/log.txt; done > $D/info_$n.txt; stamp "end $n: $(tail -1 $D/$n.log)"; }
WN="--steering-arg=--slab-walk=neutron"; WB="--steering-arg=--slab-walk=both"
if [ $SLURM_PROCID = 0 ]; then run ref_16x16_walk 16 5001 $L $WB
else run first_16x16 16 3001 $L $P1; run first_16x16_walk_a 16 3001 $L $P1 $WN; run first_16x8_walk 8 3001 $L $P1 $WN; run first_16x16_walk_b 16 4001 $L $P1 $WN; df -h /tmp | tail -1; fi
