#!/bin/bash
#SBATCH -J g5-p3-widths
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -A m4958_g
#SBATCH -t 00:30:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-paired-%j.out
set -euo pipefail
ulimit -c 0
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
python3 bench/gpu/native/require_angle.py "$A" 63107284
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
mkdir -p /tmp/g5install
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
mkdir "$A/p3-paired-$SLURM_JOB_ID"
(cd "$A/geo-63109035" && sha256sum -c range.sha256)
export G5_RETAIN_REASON=1
root=$A/p3-paired-$SLURM_JOB_ID
rc=0
for threads in 16 8 32; do
  export G5_BANK_CASE=w$threads
  label=$root/$G5_BANK_CASE
  status=0
  srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/golden_pair.sh 63107126 "$1" both "$threads" 73001 43101 || status=$?
  echo "$status" > "$label/exit_code"
  if ((status)); then rc=1; continue; fi
  cmp "$root/w16/inputs" "$label/inputs"
  cmp "$root/w16/stack.sha256" "$label/stack.sha256"
  for file in "$label"/native/w?.log; do
    test "$(grep -c 'G5_RESUME_TRUTH recovered=' "$file")" = 32
    if grep -E 'G5_RESUME_TRUTH .*pending=[1-9]' "$file"; then exit 2; fi
  done
  python3 -B bench/gpu/native/external_config.py "$label/external" > "$label/configuration.json"
done
exit "$rc"
