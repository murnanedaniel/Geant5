#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-two
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/two_%j.out
# Second pass on the bank of job 62933798 (calo25): processes x threads x physics events per Geant4 event.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W
R=$W/runs/two_$SLURM_JOB_ID; S=$PSCRATCH/geant5_wp5/two_$SLURM_JOB_ID; mkdir -p $R $S
cp $PSCRATCH/geant5_wp5/sim/calo25_1024.bank /tmp/bank; B=/tmp/bank
export G5_CELER=$W/install/celeritas_vgs G5_VG=$W/install/vecgeom2 SMOKE_TIMEOUT=420
SMOKE_OUT=$S/warm ./smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used,power.draw --format=csv,noheader -l 1 > $R/gpu.csv & M=$!
F=$W/cache/odd_solenoid_rz.covfie
lay() {  # tag procs threads G4events K slots capacity [env]
  tag=$1 P=$2 T=$3 N=$4 K=$5 SL=$6 CAP=$7 X=$8; export SMOKE_OUT=$S/$tag; echo "$tag start $(date +%s)" >> $R/marks.txt; pids=""
  for p in $(seq 0 $((P-1))); do
    c=$((64/P)); SMOKE_CPUS=$((p*c))-$((p*c+c-1)),$((64+p*c))-$((64+p*c+c-1)) SMOKE_GPU=$((p%4)) G5_RUN_ENV="G5_CELER_NO_FIELD=1 G5_CELER_GDML=0 $X" \
    ./smoke.sh p$p --em-source $B --em-source-per-event $K --em-source-first $(( (p*N*K) % (1024-N*K+1) )) --gun geantino --events $N --threads $T --seed $((3001+p)) --ui "'/process/msc/EnergyLimit 10 TeV'" --celeritas --celer-max-tracks $SL --celer-init-capacity $CAP --celer-field-map $F > $S/$tag.p$p.rc & pids="$pids $!"
  done; wait $pids; echo "$tag end $(date +%s)" >> $R/marks.txt
  python3 two_rate.py $K $S/$tag | tee -a $R/summary.txt; mkdir -p $R/$tag; for d in $S/$tag/p*; do cp $d/bench.json $R/$tag/$(basename $d).json; done
}
lay k1_4x8    4 8 64  1 131072 4194304
lay k1_8x8    8 8 32  1 131072 4194304
lay k8_4x4    4 4 32  8 524288 8388608
lay k32_4x2   4 2 8  32 1048576 16777216
lay k8_4x4_nosd 4 4 32 8 524288 8388608 "G5_CELER_SD=0"
lay k1_16x8  16 8 16  1 65536 2097152
lay k8_8x4    8 4 16  8 262144 8388608
lay k32_4x2_times 4 2 4 32 1048576 16777216 "G5_CELER_ACTION_TIMES=1"
kill $M; echo done
