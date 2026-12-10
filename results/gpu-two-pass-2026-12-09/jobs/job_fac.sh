#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-fac
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/fac_%j.out
# Where the second pass spends its time: step trace, step counts per action, hit stages, track order, MPS. Timing only.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W
R=$W/runs/fac_$SLURM_JOB_ID; S=/tmp/fac_$SLURM_JOB_ID; mkdir -p $R $S; cp $PSCRATCH/geant5_wp5/sim/calo25_1024.bank /tmp/bank
export G5_CELER=$W/install/celeritas_tm G5_VG=$W/install/vecgeom2 SMOKE_REPO=$W/Geant5_run SMOKE_PLUGIN=$W/cache/plugin_run2 SMOKE_TIMEOUT=240; F=$W/cache/odd_solenoid_rz.covfie
SMOKE_OUT=$S/warm ./smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used,power.draw,clocks.sm --format=csv,noheader -l 1 > $R/gpu.csv & M=$!
lay() {  # tag procs threads G4events K slots capacity [env]
  tag=$1 P=$2 T=$3 N=$4 K=$5 SL=$6 CAP=$7 X=${8:-}; export SMOKE_OUT=$S/$tag; mkdir -p $R/$tag; echo "$tag start $(date +%s)" >> $R/marks.txt; pids=""
  for p in $(seq 0 $((P-1))); do c=$((64/P))
    SMOKE_CPUS=$((p*c))-$((p*c+c-1)),$((64+p*c))-$((64+p*c+c-1)) SMOKE_GPU=$((p%4)) G5_RUN_ENV="G5_CELER_NO_FIELD=1 G5_CELER_GDML=0 G5_CELER_LATE_LIMIT=25.5 G5_CELER_TRACE=$R/$tag/p$p $X" \
    ./smoke.sh p$p --em-source /tmp/bank --em-owner-truth --em-source-per-event $K --em-source-first $(( (p*N*K) % (1024-N*K+1) )) --gun geantino --events $N --threads $T --seed $((3001+p)) --ui "'/process/msc/EnergyLimit 10 TeV'" --celeritas --celer-max-tracks $SL --celer-init-capacity $CAP --celer-field-map $F --late-limit 25.5 & pids="$pids $!"
  done; wait $pids; echo "$tag end $(date +%s)" >> $R/marks.txt
  python3 Geant5_run/bench/gpu/two_rate.py $K $S/$tag $P $N | tee -a $R/summary.txt
  for d in $S/$tag/p*; do b=$(basename $d); cp $d/bench.json $R/$tag/$b.json; cp $d/ddceler.out.json $R/$tag/$b.celer.json; done; cp $S/$tag/p0/log.txt $R/$tag/log.txt
  rm -f $S/$tag/p*/out.edm4hep.root; }
N0="G5_CELER_SD=0"
lay std_8x8       8 8 32 1 131072 4194304
lay nosd_8x8      8 8 32 1 131072 4194304 "$N0"
lay nosd_4x1_K32  4 1 4 32 1048576 16777216 "$N0"
lay nosd_4x1_K8   4 1 8  8 1048576 16777216 "$N0"
lay nosd_4x1_K1   4 1 16 1 1048576 16777216 "$N0"
lay diag_4x1_K8   4 1 8  8 1048576 16777216 "$N0 G5_CELER_DIAG=1 G5_CELER_ACTION_TIMES=1"
lay drop_8x8      8 8 32 1 131072 4194304 "G5_CELER_DROP=1"
export CUDA_MPS_PIPE_DIRECTORY=/tmp/g5mps CUDA_MPS_LOG_DIRECTORY=/tmp/g5mps_log; mkdir -p /tmp/g5mps /tmp/g5mps_log
nvidia-cuda-mps-control -d; V="CUDA_MPS_PIPE_DIRECTORY=/tmp/g5mps"
lay mps_8x8       8 8 32 1 131072 4194304 "$V"
lay mps_16x8     16 8 16 1 65536 2097152 "$V"
echo quit | nvidia-cuda-mps-control; cp /tmp/g5mps_log/*.log $R/ 2>/dev/null; unset CUDA_MPS_PIPE_DIRECTORY CUDA_MPS_LOG_DIRECTORY
lay type_4x1_K8   4 1 8  8 1048576 16777216 "$N0 G5_CELER_ORDER=4"
lay both_4x1_K8   4 1 8  8 1048576 16777216 "$N0 G5_CELER_ORDER=7"
lay nomsc_4x1_K8  4 1 8  8 1048576 16777216 "$N0 G5_CELER_NO_MSC=1"
lay nosd_8x8_b    8 8 32 1 131072 4194304 "$N0"
lay std_8x8_b     8 8 32 1 131072 4194304
kill $M; echo done
