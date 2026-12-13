#!/bin/bash
#SBATCH -J g5-p3-angle
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:12:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-angle-%j.out
set -eo pipefail
umask 007
ulimit -c 0
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-angle-$SLURM_JOB_ID
H=$(realpath ../../../wp4/src/g4hepem/G4HepEm)
N=$PWD/bench/gpu/native/angles
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_NO_G4DATA=1 G5_SCRATCH=$O G5_EXTRA_MOUNTS="$A:$H"
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
cd "$O"
B=$(mktemp -d /tmp/angle.XXXXXXXX)
inimage cmake -G Ninja -S "$N" -B "$B" -DCMAKE_BUILD_TYPE=Release -DHEPEM="$H" >build.log 2>&1
inimage cmake --build "$B" -j 24 >>build.log 2>&1
inimage "$B/compare" "$A"
python3 "$N/check.py" |tee summary.txt
