#!/bin/bash
#SBATCH -J g5-p3-fieldscheck
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -C cpu
#SBATCH -N 1
#SBATCH -t 01:35:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-wholecheck-%j.out
set -euo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
[[ $1 =~ ^[0-9]+$ ]]
root=$A/p3-whole-$1
test -s "$root/full_files"
test -s "$root/native/times.json"
test -s "$root/external/times.json"
unset G5_CHECK_LABEL
bash bench/gpu/native/whole_audit.sbatch "$1" 63117650 63119977
