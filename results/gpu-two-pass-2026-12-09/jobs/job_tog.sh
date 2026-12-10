#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-tog
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/tog_%j.out
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5
export SMOKE_OUT=$PSCRATCH/geant5_wp5/tog_$SLURM_JOB_ID; mkdir -p $SMOKE_OUT
export G5_CELER=$W/install/celeritas_gn G5_VG=$W/install/vecgeom2
C="--celeritas --celer-max-tracks 131072 --celer-init-capacity 4194304 --celer-field-map $W/cache/odd_solenoid_rz.covfie --celer-ignore CoulombScat"
U="--ui '/process/msc/EnergyLimit 10 TeV'"; NG="--ui '/physics_lists/em/GammaNuclear false' --ui '/physics_lists/em/ElectroNuclear false'"
SMOKE_TIMEOUT=600 $W/smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
export SMOKE_TIMEOUT=720
# 10 GeV photons, one process off on both sides. Geant4 with the photon processes split (gs: nothing else changed).
GS="--ui '/process/em/UseGeneralProcess false'"; N=4800
declare -A GV=( [gs]="" [nomsc]="--ui-prerun '/process/inactivate msc' --ui-prerun '/run/beamOn $N'" [noann]="--ui-prerun '/process/inactivate annihil' --ui-prerun '/run/beamOn $N'" [noray]="--ui-prerun '/process/inactivate Rayl' --ui-prerun '/run/beamOn $N'" )
declare -A CV=( [gs]="" [nomsc]="" [noann]="--celer-ignore annihil" [noray]="--celer-ignore Rayl" )
G="--gun gamma --gun-energy 10 --gun-eta -1 1 --events $N"; k=0
for v in gs nomsc noann noray; do
  SMOKE_CPUS=$((k*16))-$((k*16+7)),$((64+k*16))-$((64+k*16+7)) SMOKE_GPU=$k G5_RUN_ENV="$([ $v = nomsc ] && echo G5_CELER_NO_MSC=1)" $W/smoke.sh cel$v $C $U $G ${CV[$v]} --threads 8 --seed 21 &
  SMOKE_CPUS=$((k*16+8))-$((k*16+15)),$((64+k*16+8))-$((64+k*16+15)) $W/smoke.sh g4$v $U $NG $GS $G ${GV[$v]} --threads 16 --seed 22 &
  k=$((k+1))
done
wait
