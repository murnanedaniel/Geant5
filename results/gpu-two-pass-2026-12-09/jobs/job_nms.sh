#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-nms
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/nms_%j.out
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5
export SMOKE_OUT=$PSCRATCH/geant5_wp5/nms_$SLURM_JOB_ID; mkdir -p $SMOKE_OUT
export G5_CELER=$W/install/celeritas_gn G5_VG=$W/install/vecgeom2
C="--celeritas --celer-max-tracks 131072 --celer-init-capacity 4194304 --celer-field-map $W/cache/odd_solenoid_rz.covfie --celer-ignore CoulombScat"
U="--ui '/process/msc/EnergyLimit 10 TeV'"; NG="--ui '/physics_lists/em/GammaNuclear false' --ui '/physics_lists/em/ElectroNuclear false'"
SMOKE_TIMEOUT=600 $W/smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
export SMOKE_TIMEOUT=720
# Photons of four energies, the same total energy per event, no multiple scattering on either side.
GS="--ui '/process/em/UseGeneralProcess false'"; N=4800; k=0
for v in "0.03 100" "0.3 10" "1 3" "3 1"; do
  set -- $v; G="--gun gamma --gun-energy $1 --gun-multiplicity $2 --gun-eta -1 1 --events $N"
  SMOKE_CPUS=$((k*16))-$((k*16+7)),$((64+k*16))-$((64+k*16+7)) SMOKE_GPU=$k G5_RUN_ENV="G5_CELER_NO_MSC=1" $W/smoke.sh cel$1 $C $U $G --threads 8 --seed 31 &
  SMOKE_CPUS=$((k*16+8))-$((k*16+15)),$((64+k*16+8))-$((64+k*16+15)) $W/smoke.sh g4$1 $U $NG $GS $G --ui-prerun "'/process/inactivate msc'" --ui-prerun "'/run/beamOn $N'" --threads 16 --seed 32 &
  k=$((k+1))
done
wait
