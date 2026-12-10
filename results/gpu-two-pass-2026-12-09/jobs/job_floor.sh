#!/usr/bin/env bash
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q debug
#SBATCH -N 2
#SBATCH --exclusive
#SBATCH -t 00:30:00
#SBATCH -J g5-wp5-floor
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/floor_%j.out
srun -N 2 -n 2 --ntasks-per-node=1 -c 256 --cpu-bind=none bash /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/floor_role.sh
