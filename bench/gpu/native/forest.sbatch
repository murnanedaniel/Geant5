#!/bin/bash
#SBATCH -J g5-p3-forest
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -t 00:29:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-forest-%j.out
set -euo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
test "$(cat "$A/p3-edm-63121348/tree.rejected")" = 0
test "$(cat "$A/p3-edm-63121348/shadow.rejected")" = 0
preflight=$A/p3-filecheck-63123193
sha256sum -c --quiet "$preflight/inputs.sha256"
for label in forest forestcheck; do
  grep -Eq "^63123156-$label,0,[1-9][0-9]*,0$" "$preflight/report.csv"
done
for label in normal proof tree concurrent; do
  export G5_SETUP_LABEL=$label
  startup=normal
  order=first
  policy=forest
  setup=shared
  build=63123156-forest
  case "$label" in
    normal) setup=ordinary; policy=fixed; build=63119499-sharedsetup ;;
    proof) setup=shadow; policy=forestcheck; build=63123156-forestcheck; order=second ;;
    concurrent) startup=overlap; order=second ;;
  esac
  cmp "$A/link-$build/lib/libG5Transport.so" "$A/link-63113742-pathasync/lib/libG5Transport.so"
  echo "trial $label setup $setup startup $startup"
  srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/whole.sh "$order" 32 128 "$build" "$startup" shared early "$policy" "$setup"
  base=$A/p3-whole-$SLURM_JOB_ID
  trial=$base-$label
  test -s "$trial/external/times.json"
  touch "$trial/forest"
  if [[ $label == proof ]]; then
    python3 -B bench/gpu/native/closed_check.py "$base-normal" "$trial" > "$trial/branches.json"
  elif [[ $label != normal ]]; then
    python3 -B bench/gpu/native/closed_check.py "$base-normal" "$trial" "$base-proof" > "$trial/branches.json"
  fi
done
