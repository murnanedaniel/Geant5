#!/bin/bash
#SBATCH -J g5-p3-longbank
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
cp bench/gpu/native/golden_pair.sh "$root/driver.sh"
sha256sum "$root/driver.sh" > "$root/driver.sha256"
order=${5:-both}
[[ "$order" == both || "$order" == reverse ]] || exit 1
echo "$order" > "$root/order"
threads=${4:-16}
[[ "$threads" =~ ^(16|20|24|32)$ ]] || exit 1
echo "$threads" > "$root/threads"
export G5_BANK_EVENTS=128 G5_BANK_CASE=long
case "${3:-default}" in
  async) export G5_LIVE_TUNING="G5_ASYNC_SERVICE=1 G5_ASYNC_LOG=1" ;;
  default) unset G5_LIVE_TUNING ;;
  *) exit 2 ;;
esac
test "$(wc -l < "$A/p3-golden-$1/events.csv")" = 512
srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash "$root/driver.sh" "$1" "$2" "$order" "$threads" 73001 43101
for f in "$root"/long/native/w?.log; do
  test "$(grep -c 'G5_RESUME_TRUTH recovered=' "$f")" = 128
  if grep -E 'G5_RESUME_TRUTH .*pending=[1-9]' "$f"; then exit 1; fi
  if [[ ${3:-default} == async ]]; then grep -q 'G5_ASYNC_SERVICE enabled=1' "$f"; fi
done
python3 -B bench/gpu/native/external_config.py "$root/long/external" > "$root/long/configuration.json"
test "$(grep -h 'G5_NATIVE_DEVICE pci=' "$root"/long/native/w?.log |awk '{print $2}' |sort -u |wc -l)" = 4
