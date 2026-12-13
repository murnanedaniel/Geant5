#!/bin/bash
set -euo pipefail
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
A=$(realpath ..)
O=$A/p3-paired-$SLURM_JOB_ID
mkdir -p /tmp/g5install
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used --format=csv,noheader,nounits -l 1 > "$O/gpu.csv" &
monitor=$!
trap 'kill "$monitor" 2>/dev/null || true' EXIT
rc=0
measure_bank() {
  G5_SAMPLE_THREADS=$3 G5_BANK_CASE=$1 bash bench/gpu/native/paired.sh 63103922 "$4" "$2" "$3" 73001 43101 || rc=1
}
measure_bank original native 4 63104853
measure_bank shared native 4 "$1"
measure_bank many native 16 "$1"
measure_bank celer external 16 63104853
exit "$rc"
