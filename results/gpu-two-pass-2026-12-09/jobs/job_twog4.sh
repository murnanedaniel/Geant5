#!/usr/bin/env bash
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --exclusive
#SBATCH -t 00:20:00
#SBATCH -J g5-wp5-twog4
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/twog4_%j.out
# Geant4 twin of the second pass: the 256 events of layout k1_8x8 of job_two.sh, two seeds, Urban at all energies,
# and one with the stock scattering and one without photonuclear processes.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W; S=$PSCRATCH/geant5_wp5/twog4_$SLURM_JOB_ID; mkdir -p $S
cp $PSCRATCH/geant5_wp5/sim/calo25_1024.bank /tmp/bank
export SMOKE_TIMEOUT=1000; U="--ui '/process/msc/EnergyLimit 10 TeV'"; NG="--ui '/physics_lists/em/GammaNuclear false' --ui '/physics_lists/em/ElectroNuclear false'"
SMOKE_OUT=$S/warm ./smoke_cpu.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
v() { tag=$1 seed=$2; shift 2; for p in 0 1 2 3 4 5 6 7; do c=$((p*16)); SMOKE_OUT=$S/$tag SMOKE_CPUS=$c-$((c+15)) ./smoke_cpu.sh p$p --em-source /tmp/bank --em-source-first $((p*32)) --gun geantino --events 32 --threads 16 --seed $((seed+p)) "$@" & done; wait; python3 two_rate.py 1 $S/$tag; }
v g4u 3001 $U
v g4u_b 5001 $U
v g4 3001
v g4ung 3001 $U $NG
