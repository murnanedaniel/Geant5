#!/bin/bash
# Compare the corrected sampler against the same external control and
# test the effect of allowing multiple host workers to use a stream.
set -euo pipefail
A=$(realpath ..)
O=$A/p3-paired-$SLURM_JOB_ID
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
python3 bench/gpu/native/require_angle.py "$A" "${2:?angle check job}"
mkdir -p /tmp/g5install
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used --format=csv,noheader,nounits -l 1 > "$O/gpu.csv" &
monitor=$!
trap 'kill "$monitor" 2>/dev/null || true' EXIT
rc=0
measure_bank() {
  date -u "+%FT%TZ $1" |tee -a "$O/phases.txt"
  G5_SAMPLE_THREADS=$3 G5_BANK_CASE=$1 bash bench/gpu/native/paired.sh 63103922 "$4" "$2" "$3" 73001 43101 || rc=1
}
measure_bank original native 4 "$1-parallel"
measure_bank celer external 4 "$1-parallel"
measure_bank serial native 1 "$1-parallel"
measure_bank shared native 4 "$1-leased"
measure_bank many native 16 "$1-leased"
measure_bank celer16 external 16 "$1-parallel"
exit "$rc"
