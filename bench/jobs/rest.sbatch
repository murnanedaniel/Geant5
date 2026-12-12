#!/usr/bin/env bash
#SBATCH -J g5-rest-of-geant4
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q regular
#SBATCH -N 2
#SBATCH -t 01:00:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu_ceiling/rest-%j.out
# docs/benchmarks/rest_of_geant4.md: two nodes, the timed pools in opposite order; node 0 adds perf, node 1 the step profiler.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/rest_wt
source $W/bench/jobs/env_perlmutter.sh
export G5_SCRATCH=/tmp/g5rest_scratch G5_EXTRA_MOUNTS=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work:/pscratch/sd/d/danieltm/geant5_wp2
export R_TAR=/pscratch/sd/d/danieltm/geant5_wp2/retrain/build3/pgo3.tar R_PROFILE=/pscratch/sd/d/danieltm/geant5_wp2/retrain/build3/profile-63025169.tar
R=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu_ceiling/rest_$SLURM_JOB_ID
srun -N 2 --ntasks-per-node=1 -c 256 bash -c 'o=("O X P" "X O C"); R_ORDER="${o[$SLURM_PROCID]}" '"$W"'/bench/jobs/rest_node.sh '"$R"'/node$SLURM_PROCID'
