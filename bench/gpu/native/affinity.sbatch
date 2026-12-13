#!/bin/bash
#SBATCH -J g5-p3-affinity
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -A m4958_g
#SBATCH -t 00:28:00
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
cp bench/gpu/native/golden_pair.sh "$root/driver.sh"
sha256sum "$root/driver.sh" > "$root/driver.sha256"
export G5_LIVE_TUNING="G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1"
export G5_LOCAL_MAP="$root/map"
srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none python3 -B bench/gpu/native/affinity.py > "$root/map"
cat "$root/map"
echo 16 > "$root/threads"
for layout in free local physical; do
  export G5_BANK_CASE=$layout G5_PLACEMENT=$layout
  echo "$layout:$1:async" >> "$root/population"
  label="$root/$layout"
  srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash "$root/driver.sh" 63107126 "$1" both 16 73001 43101
  python3 -B bench/gpu/native/external_config.py "$label/external" > "$label/configuration.json"
  for rank in 0 1 2 3; do
    bus=$(sed -n "$((rank+1))p" "$root/map" |cut -d' ' -f1)
    file="$label/native/w$rank.log"
    test "$(grep -c "G5_NATIVE_DEVICE pci=$bus " "$file")" = 2
    test "$(grep -c 'G5_RESUME_TRUTH recovered=' "$file")" = 32
    if grep -E 'G5_RESUME_TRUTH .*pending=[1-9]' "$file"; then exit 2; fi
    grep -q 'G5_ASYNC_SERVICE enabled=1' "$file"
  done
  echo 0 > "$label/exit_code"
done
