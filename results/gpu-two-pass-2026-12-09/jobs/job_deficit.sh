#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-deficit
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/deficit_%j.out
# Single-particle banks into the ECal barrel: Geant4 against Celeritas variants, same seeds.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5
export SMOKE_OUT=$PSCRATCH/geant5_wp5/deficit_$SLURM_JOB_ID; mkdir -p $SMOKE_OUT
export G5_CELER=$W/install/celeritas_vg2
F=$W/cache/odd_solenoid_rz.covfie
SMOKE_TIMEOUT=600 $W/smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
C="--celeritas --celer-max-tracks 65536 --celer-init-capacity 2097152 --celer-field-map $F"
G="--gun-eta -1 1 --events 400 --threads 4"
for p in gamma e-; do
  SMOKE_CPUS=0-7   SMOKE_TIMEOUT=1500 $W/smoke.sh g4_$p --gun $p --gun-energy 10 $G &
  SMOKE_CPUS=8-15  SMOKE_GPU=0 SMOKE_TIMEOUT=1500 $W/smoke.sh cel_$p $C --gun $p --gun-energy 10 $G &
  SMOKE_CPUS=16-23 SMOKE_GPU=1 G5_RUN_ENV="G5_CELER_NO_FIELD=1" SMOKE_TIMEOUT=1500 $W/smoke.sh celnf_$p $C --gun $p --gun-energy 10 $G &
  SMOKE_CPUS=24-31 SMOKE_GPU=2 SMOKE_TIMEOUT=1500 $W/smoke.sh celreg_$p $C --celer-region ECalBarrelRegion --celer-region ECalEndcapRegion --gun $p --gun-energy 10 $G &
  SMOKE_CPUS=32-39 SMOKE_GPU=3 G5_RUN_ENV="G5_CELER_IGNORE_ZERO_EDEP=1" SMOKE_TIMEOUT=1500 $W/smoke.sh celz_$p $C --gun $p --gun-energy 10 $G &
  SMOKE_CPUS=40-47 SMOKE_TIMEOUT=1500 $W/smoke.sh g4b_$p --gun $p --gun-energy 10 $G --seed 2002 &
  wait
done
echo done
