#!/bin/bash
#SBATCH -J g5-p3-longcheck
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:35:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-bankread-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
ref="$A/p3-paired-$2/long"
trial="$A/p3-paired-$1/long"
cmp "$trial/stack.sha256" "$ref/stack.sha256"
if [[ ${3:-} == reader ]]; then
  test "$(wc -l < "$trial/inputs")" = 5
  test "$(wc -l < "$ref/inputs")" = 5
  cmp <(head -3 "$trial/inputs") <(head -3 "$ref/inputs")
  cmp <(sed -n '4p' "$trial/inputs" |cut -d' ' -f1) <(sed -n '4p' "$ref/inputs" |cut -d' ' -f1)
  for file in "$trial/inputs" "$ref/inputs"; do
    sed -n '4,5p' "$file" |sha256sum -c -
  done
else
  cmp "$trial/inputs" "$ref/inputs"
fi
python3 -B bench/gpu/native/long_counters.py "$ref" "$trial" 128
bash bench/gpu/native/long_check.sbatch "$1" &
reader=$!
rc=0
G5_BANK_SIZE=128 bash bench/gpu/native/identical.sbatch "$1/long" "$2/long" || rc=1
wait "$reader" || rc=1
exit "$rc"
