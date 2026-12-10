#!/usr/bin/env bash
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH -t 00:30:00
#SBATCH -J g5-wp5-isolate3
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/isolate_%j.out
# As truthall of job_isolate2.sh, but only what the two passes lose is taken out of the truth: e-, e+ and gamma born in a calorimeter and everything they make.
cd /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; mkdir -p runs/gate/isolate_$SLURM_JOB_ID; ./isolate_node.sh emtruthall 1000 1002
