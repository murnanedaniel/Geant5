#!/bin/bash
#SBATCH -J g5-p3-flight
#SBATCH -N 1
#SBATCH -C gpu
#SBATCH -A m4958_g
#SBATCH -q debug
#SBATCH --gpus=4
#SBATCH -t 00:26:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-coupled-%j.out
set -euo pipefail
ulimit -c 0
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
[[ $1 =~ ^[0-9]+-photonlink$ && $2 == 63122001 ]]
test "$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)" -gt 200000000
srun -N1 -n1 -c128 --gpus=4 --cpu-bind=none bash bench/gpu/native/coupled.sh "$1" "$2"
