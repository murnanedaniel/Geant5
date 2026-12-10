#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-steps
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/steps_%j.out
# Every step of photons of 3 GeV and electrons of 1 GeV in the ODD, Geant4 and Celeritas, without multiple and Coulomb scattering; the
# records stay in /tmp and stepcmp.py compares rates, energies and angles. Then the photoelectric toggle that had no result in job 62943489.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W; R=$W/runs/steps_$SLURM_JOB_ID; S=/tmp/steps_$SLURM_JOB_ID; mkdir -p $R $S; stamp() { echo "$(date +%T) $*"; }
export G5_CELER=$W/install/celeritas_cf G5_VG=$W/install/vecgeom2 SMOKE_REPO=$W/Geant5_run SMOKE_PLUGIN=$W/cache/plugin_cf SMOKE_TIMEOUT=1300
SMOKE_OUT=$S/warm ./smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1; export SMOKE_OUT=$S
F=$W/cache/odd_solenoid_rz.covfie; U="--ui '/process/msc/EnergyLimit 10 TeV'"; C="--celeritas --celer-max-tracks 65536 --celer-init-capacity 2097152 --celer-field-map $F --celer-ignore CoulombScat"
NG="--ui '/physics_lists/em/GammaNuclear false' --ui '/physics_lists/em/ElectroNuclear false' --ui '/process/em/UseGeneralProcess false'"; M="--ui-prerun '/process/inactivate msc' --ui-prerun '/process/inactivate CoulombScat'"
rec() { p=$1 e=$2 n=$3 gpu=$4 t=${1%-}_$2; mkdir -p $S/g$t $S/c$t; G="--gun $p --gun-energy $e --gun-eta -1 1 --events $n"; c=$((gpu*16))
  SMOKE_CPUS=$c-$((c+3)),$((64+c))-$((64+c+3)) SMOKE_GPU=$gpu G5_RUN_ENV="G5_CELER_SPLINE=1 G5_CELER_NO_MSC=1 G5_CELER_STEPDUMP=$S/c$t/" ./smoke.sh cel_$t $C $U $G --threads 4 --seed 61 &
  SMOKE_CPUS=$((c+4))-$((c+15)),$((64+c+4))-$((64+c+15)) ./smoke.sh g4_$t $U $NG $G $M --ui-prerun "'/run/beamOn $n'" --threads 24 --seed 62 --step-dump $S/g$t/ & wait
  ls -l $S/g$t $S/c$t | awk '/bin/{s+=$5} END{print "record bytes",s}'; ./inimg.sh python3 stepcmp.py $S/g$t/ $S/c$t/ > $R/$t.txt 2>&1; tail -1 $R/$t.txt | cut -c1-150; cp $S/c$t/actions.txt $R/; cp $S/g$t/names_0.txt $R/; stamp "$t done"; }
rec gamma 3 1500 0 & rec e- 1 3000 1 &
N=2400; G="--gun gamma --gun-energy 3 --gun-eta -1 1 --events $N"
SMOKE_CPUS=32-39,96-103 SMOKE_GPU=2 G5_RUN_ENV="G5_CELER_SPLINE=1 G5_CELER_NO_MSC=1" ./smoke.sh celphot $C --celer-ignore phot $U $G --threads 8 --seed 51 &
SMOKE_CPUS=40-63,104-127 ./smoke.sh g4phot $U $NG $G $M --ui-prerun "'/process/inactivate phot'" --ui-prerun "'/run/beamOn $N'" --threads 48 --seed 52 &
wait; ./inimg.sh python3 where.py $S g4phot celphot > $R/phot.txt 2>&1; stamp done
