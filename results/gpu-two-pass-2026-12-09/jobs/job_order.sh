#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:25:00
#SBATCH -J g5-gpu-order
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/order_%j.out
# Element order fix (onload_patch.py part 12): single particles as in spl_62941406 and nms_62940104 with the same seeds, and a step record of 3 GeV photons
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W; R=$W/runs/order_$SLURM_JOB_ID; S=$PSCRATCH/geant5_wp5/order_$SLURM_JOB_ID; T=/tmp/rec; mkdir -p $R $S $T
export G5_CELER=$W/install/celeritas_cg G5_VG=$W/install/vecgeom2 SMOKE_REPO=$W/Geant5_run SMOKE_PLUGIN=$W/cache/plugin_cg SMOKE_TIMEOUT=1000 SMOKE_OUT=$S
F=$W/cache/odd_solenoid_rz.covfie; U="--ui '/process/msc/EnergyLimit 10 TeV'"; C="--celeritas --celer-max-tracks 131072 --celer-init-capacity 4194304 --celer-field-map $F --celer-ignore CoulombScat"
SMOKE_OUT=/tmp/warm ./smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
one() { tag=$1 gpu=$2 env=$3; shift 3; SMOKE_CPUS=$((gpu*16))-$((gpu*16+15)),$((64+gpu*16))-$((64+gpu*16+15)) SMOKE_GPU=$gpu G5_RUN_ENV="G5_CELER_GDML=0 G5_CELER_SPLINE=1 $env" ./smoke.sh $tag $C $U "$@" --gun-eta -1 1; }
( one nomsc_g10 0 G5_CELER_NO_MSC=1 --gun gamma --gun-energy 10 --events 4800 --seed 41 --threads 16 ) &
( one gs_g10 1 "" --gun gamma --gun-energy 10 --events 4800 --seed 42 --threads 16 ) &
( one nomsc_g3 2 G5_CELER_NO_MSC=1 --gun gamma --gun-energy 3 --events 4800 --seed 31 --threads 16 ) &
( one base_e10 3 "" --gun e- --gun-energy 10 --events 2400 --seed 43 --threads 16
  SMOKE_OUT=/tmp one rec 3 "G5_CELER_NO_MSC=1 G5_CELER_STEPDUMP=$T/" --gun gamma --gun-energy 3 --events 400 --seed 61 --threads 8; ./inimg.sh python3 extract.py cel $T/ $R/cel_gamma_3.npz ) &
wait; grep -h "Element order" $S/*/log.txt | sort -u | cut -c1-300; echo done
