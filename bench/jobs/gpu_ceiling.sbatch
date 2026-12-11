#!/usr/bin/env bash
# GPU step ceiling (docs/benchmarks/gpu_step_ceiling.md): replay of the step record on the four A100 of one node.
#   sbatch bench/jobs/gpu_ceiling.sbatch <record dir>      (built replay binary in $BIN)
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q regular
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 01:00:00
#SBATCH -J g5-gpu-ceiling
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu_ceiling/slurm-%j.out
set -u
REC=${1:?record dir}
BIN=${BIN:-/pscratch/sd/d/danieltm/geant5_wp5/ceiling/gpu/replay}
OUT=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu_ceiling/replay_$SLURM_JOB_ID
mkdir -p $OUT; cp $BIN $OUT/replay
nvidia-smi -L | tee $OUT/gpus.txt
# stage the record into node memory once
L=/tmp/rec; mkdir -p $L; time cp $REC/*.bin $REC/*.txt $L/
nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used --format=csv,noheader -l 10 > $OUT/gpu.csv &
run() {  # gpu name args...
  local g=$1 n=$2; shift 2
  CUDA_VISIBLE_DEVICES=$g timeout 900 $OUT/replay $L "$@" --json $OUT/$n.json > $OUT/$n.log 2>&1; echo "$n rc=$?" >> $OUT/status.txt
}
( run 0 steps_e8 --mode steps --events 8 --repeat 5
  run 0 steps_e16 --mode steps --events 16 --repeat 5 ) &
( run 1 queue_k1_e8 --mode showers --design queue --events 8 --k 1
  run 1 queue_k4_e8 --mode showers --design queue --events 8 --k 4
  run 1 queue_k16_e8 --mode showers --design queue --events 8 --k 16
  run 1 queue_k4_s10_e8 --mode showers --design queue --events 8 --k 4 --sort 10 ) &
( run 2 warp_e8 --mode showers --design warp --events 8
  run 2 warpfill_e8 --mode showers --design warpfill --events 8
  run 2 warpfill_e32 --mode showers --design warpfill --events 32 ) &
( run 3 queue_k4_e1 --mode showers --design queue --events 1 --k 4
  run 3 queue_k4_e4 --mode showers --design queue --events 4 --k 4
  run 3 queue_k4_e32 --mode showers --design queue --events 32 --k 4
  run 3 queue_k16_e32 --mode showers --design queue --events 32 --k 16 ) &
wait %2 %3 %4 %5
kill %1 2>/dev/null
cat $OUT/status.txt
