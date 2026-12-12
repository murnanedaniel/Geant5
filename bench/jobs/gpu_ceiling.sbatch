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
BIN=${BIN:-/pscratch/sd/d/danieltm/geant5_wp5/ceiling/gpu/replay3}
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
  run 0 steps_e16 --mode steps --events 16 --repeat 5
  run 0 warp_e8 --mode showers --design warp --events 8
  run 0 warpfill_e8 --mode showers --design warpfill --events 8 ) &
( run 1 queue_k1_e8 --mode showers --design queue --events 8 --k 1
  run 1 queue_k4_e8 --mode showers --design queue --events 8 --k 4
  run 1 queue_k16_e8 --mode showers --design queue --events 8 --k 16
  run 1 queue_k4_s10_e8 --mode showers --design queue --events 8 --k 4 --sort 10
  run 1 queue_k4_e32 --mode showers --design queue --events 32 --k 4
  run 1 queue_k16_e32 --mode showers --design queue --events 32 --k 16 ) &
( # batch size over partitions of the same 32 events
  for p in 0 8 16 24; do run 2 queue_k4_e8_skip$p --mode showers --design queue --events 8 --skip $p --k 4; done
  for p in 0 16; do run 2 queue_k4_e16_skip$p --mode showers --design queue --events 16 --skip $p --k 4; done ) &
( for p in 0 4 8 12 16 20 24 28; do run 3 queue_k4_e4_skip$p --mode showers --design queue --events 4 --skip $p --k 4; done
  for p in 0 1 2 3 4 5 6 7; do run 3 queue_k4_e1_skip$p --mode showers --design queue --events 1 --skip $p --k 4; done ) &
wait %2 %3 %4 %5
kill %1 2>/dev/null
cat $OUT/status.txt
