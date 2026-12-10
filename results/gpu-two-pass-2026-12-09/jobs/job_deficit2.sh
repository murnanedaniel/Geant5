#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-msc
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/msc_%j.out
# Scattering settings, the same on both sides. u: Urban at all energies; un: no lateral displacement;
# um: minimal step limit; up: safety plus. Geant4 twin of each, and the stock Geant4.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5
export SMOKE_OUT=$PSCRATCH/geant5_wp5/msc_$SLURM_JOB_ID; mkdir -p $SMOKE_OUT
export G5_CELER=$W/install/celeritas_vg2
C="--celeritas --celer-max-tracks 65536 --celer-init-capacity 2097152 --celer-field-map $W/cache/odd_solenoid_rz.covfie"
G="--gun-eta -1 1 --events 800 --threads 6"
U="--ui '/process/msc/EnergyLimit 10 TeV'"
declare -A V=( [u]="$U" [un]="$U --ui '/process/msc/LateralDisplacement false'" [um]="$U --ui '/process/msc/StepLimit Minimal'" [up]="$U --ui '/process/msc/StepLimit UseSafetyPlus'" )
SMOKE_TIMEOUT=600 $W/smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
export SMOKE_TIMEOUT=780
for p in e- gamma; do
  k=0
  for v in u un um up; do
    SMOKE_CPUS=$((k*14))-$((k*14+5)) SMOKE_GPU=$k $W/smoke.sh cel${v}_$p $C ${V[$v]} --gun $p --gun-energy 10 $G &
    SMOKE_CPUS=$((k*14+6))-$((k*14+11)) $W/smoke.sh g4${v}_$p ${V[$v]} --gun $p --gun-energy 10 $G &
    k=$((k+1))
  done
  SMOKE_CPUS=56-61 $W/smoke.sh g4_$p --gun $p --gun-energy 10 $G &
  wait
done
