#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-probe
#SBATCH -o g5-gpu-%j.out
W=${G5_WORK:?}/wp5
export SMOKE_OUT=$PSCRATCH/geant5_wp5/probe_$SLURM_JOB_ID; mkdir -p $SMOKE_OUT
F=$W/cache/odd_solenoid_rz.covfie; IN=${G5_WORK:?}/wp0/data/golden/ttbar_pu0_1024.hepmc3
nvidia-smi -L; nproc
# stage data once before the parallel runs
SMOKE_TIMEOUT=600 $W/smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used --format=csv,noheader -l 5 > $SMOKE_OUT/gpu.csv &
C="--celeritas --celer-field-map $F"
SMOKE_GPU=0 SMOKE_CPUS=0-7   SMOKE_TIMEOUT=1200 $W/smoke.sh cel_gun_e10 $C --gun e- --gun-energy 10 --events 8 --threads 1 &
SMOKE_GPU=1 SMOKE_CPUS=8-15  SMOKE_TIMEOUT=1200 $W/smoke.sh cel_gun_e10x100 $C --gun e- --gun-energy 10 --gun-multiplicity 100 --events 4 --threads 1 &
SMOKE_GPU=2 SMOKE_CPUS=16-23 SMOKE_TIMEOUT=1200 $W/smoke.sh cel_ttbar_t8 $C --input $IN --events 8 --threads 8 &
SMOKE_GPU=3 SMOKE_CPUS=24-31 SMOKE_TIMEOUT=1200 $W/smoke.sh cel_gun_endcap $C --gun e- --gun-energy 10 --gun-eta 1.8 2.4 --events 8 --threads 1 &
SMOKE_CPUS=32-39 $W/smoke.sh g4_gun_e10 --gun e- --gun-energy 10 --events 8 --threads 1 &
SMOKE_CPUS=40-47 $W/smoke.sh g4_gun_e10x100 --gun e- --gun-energy 10 --gun-multiplicity 100 --events 4 --threads 1 &
SMOKE_CPUS=48-55 $W/smoke.sh g4_ttbar_t8 --input $IN --events 8 --threads 8 &
SMOKE_CPUS=56-63 $W/smoke.sh g4_gun_endcap --gun e- --gun-energy 10 --gun-eta 1.8 2.4 --events 8 --threads 1 &
wait %2 %3 %4 %5 %6 %7 %8 %9
kill %1
mkdir -p $W/runs/probe_$SLURM_JOB_ID && cd $SMOKE_OUT && for d in */; do mkdir -p $W/runs/probe_$SLURM_JOB_ID/$d; cp $d/bench.json $d/log.txt $W/runs/probe_$SLURM_JOB_ID/$d/ 2>/dev/null; done; cp gpu.csv $W/runs/probe_$SLURM_JOB_ID/
echo done
