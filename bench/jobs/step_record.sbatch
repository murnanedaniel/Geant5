#!/usr/bin/env bash
#SBATCH -J g5-step-record
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q regular
#SBATCH -N 1
#SBATCH -t 01:00:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu_ceiling/slurm-%j.out
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu_ceiling_wt
source $W/bench/jobs/env_perlmutter.sh
export G5_SCRATCH=/pscratch/sd/d/danieltm/geant5_wp5 G5_EXTRA_MOUNTS=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work:/pscratch/sd/d/danieltm/geant5_wp2
export S_TAR=/pscratch/sd/d/danieltm/geant5_wp2/retrain/build3/pgo3.tar S_MT_TAR=/pscratch/sd/d/danieltm/geant5_wp2/retrain/build3/pgo3-mt.tar
export S_OFFICIAL_PLUGIN=/pscratch/sd/d/danieltm/geant5_wp2/retrain/plugins3/profile
$W/bench/jobs/step_record_node.sh /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu_ceiling/$SLURM_JOB_ID /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu_ceiling/records_$SLURM_JOB_ID
