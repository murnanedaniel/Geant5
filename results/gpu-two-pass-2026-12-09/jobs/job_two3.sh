#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-two3
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/two3_%j.out
# Second pass of all 1,024 events of the closure job (first argument: its id), 8 processes x 8 threads, one physics
# event per Geant4 event. gn: photonuclear interactions handed to Geant4, 25.5 ns limit on device and host.
# plain: without both. Then merge, window and truth cut of gn and plain.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W; P=$PSCRATCH/geant5_wp5/closure_$1
R=$W/runs/two3_$SLURM_JOB_ID; S=$PSCRATCH/geant5_wp5/two3_$SLURM_JOB_ID; mkdir -p $R $S
( module load python > /dev/null 2>&1; python3 $W/Geant5_run/bench/gpu/sort_bank.py $P/first /tmp/bank 64 ) | tee $R/sort.txt
export G5_CELER=$W/install/celeritas_gn G5_VG=$W/install/vecgeom2 SMOKE_REPO=$W/Geant5_run SMOKE_PLUGIN=$W/cache/plugin_run SMOKE_TIMEOUT=500
SMOKE_OUT=$S/warm ./smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used,power.draw --format=csv,noheader -l 1 > $R/gpu.csv & M=$!
F=$W/cache/odd_solenoid_rz.covfie
lay() { tag=$1; X=$2; export SMOKE_OUT=$S/$tag; echo "$tag start $(date +%s)" >> $R/marks.txt; pids=""
  for p in $(seq 0 7); do c=$((p*8))
    SMOKE_CPUS=$c-$((c+7)),$((64+c))-$((64+c+7)) SMOKE_GPU=$((p%4)) G5_RUN_ENV="G5_CELER_NO_FIELD=1 G5_CELER_GDML=0 $X" \
    ./smoke.sh p$p --em-source /tmp/bank --em-owner-truth --em-source-first $((p*128)) --gun geantino --events 128 --threads 8 --seed $((3001+p)) --late-limit 25.5 --ui "'/process/msc/EnergyLimit 10 TeV'" --celeritas --celer-max-tracks 131072 --celer-init-capacity 4194304 --celer-field-map $F & pids="$pids $!"
  done; wait $pids; echo "$tag end $(date +%s)" >> $R/marks.txt
  python3 $W/Geant5_run/bench/gpu/two_rate.py 1 $S/$tag 8 128 | tee -a $R/summary.txt; mkdir -p $R/$tag; for d in $S/$tag/p*; do cp $d/bench.json $R/$tag/$(basename $d).json; done; }
lay gn "G5_CELER_GAMMA_NUCLEAR=1 G5_CELER_LATE_LIMIT=25.5"
lay plain ""
kill $M
cat > $S/post.sh <<'X'
P=$1 S=$2 M=$3 X=$4 C=$5
one() { n=$1 p=$2; w=$(printf %03d $p); o=$S/out/$n/w$w; mkdir -p $o; q=$((p/2)); f=/tmp/m_${n}_$p.root
  $M $P/first/w$w/edm4hep.root $f --bank-event 0 --second-first $((q*128)) --stats $o/merge.json $S/$n/p$q/out.edm4hep.root && $X $f /tmp/w_${n}_$p.root --window 25 --stats $o/window.json && $C /tmp/w_${n}_$p.root $o/edm4hep.root --json $o/cut.json --keep-tracker-hits || echo "failed $n $p"; }
for n in gn plain; do for p in $(seq 0 15); do one $n $p & done; wait; done
X
t0=$(date +%s); ./inimg.sh bash $S/post.sh $P $S $W/cache/merge/bin/merge_passes $W/cache/window/bin/readout_window $W/cache/calo_truth_cut > $R/post.log 2>&1; echo "post $(( $(date +%s)-t0 )) s"; grep -c G5_MERGE $R/post.log; grep failed $R/post.log
echo done
