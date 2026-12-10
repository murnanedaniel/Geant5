#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:15:00
#SBATCH -J g5-gpu-byt
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/byt_%j.out
# Second pass on the 256 events of closure256_$1 with tracker steps delivered track by track: bt without and btgn with the
# photonuclear hand-back (corrected tungsten cross section). Then merge, window and truth cut.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W; P=$PSCRATCH/geant5_wp5/closure256_$1
R=$W/runs/byt_$SLURM_JOB_ID; S=$PSCRATCH/geant5_wp5/byt_$SLURM_JOB_ID; mkdir -p $R $S; cp $P/bank_new /tmp/bank
export G5_CELER=$W/install/celeritas_bt G5_VG=$W/install/vecgeom2 SMOKE_REPO=$W/Geant5_run SMOKE_PLUGIN=$W/cache/plugin_run2 SMOKE_TIMEOUT=400
F=$W/cache/odd_solenoid_rz.covfie; U="--ui '/process/msc/EnergyLimit 10 TeV'"
SMOKE_OUT=$S/warm ./smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
lay() { tag=$1; X=$2; export SMOKE_OUT=$S/$tag; pids=""
  for p in $(seq 0 7); do c=$((p*8))
    SMOKE_CPUS=$c-$((c+7)),$((64+c))-$((64+c+7)) SMOKE_GPU=$((p%4)) G5_RUN_ENV="G5_CELER_NO_FIELD=1 G5_CELER_GDML=0 G5_CELER_LATE_LIMIT=25.5 $X" \
    ./smoke.sh p$p --em-source /tmp/bank --em-owner-truth --em-source-first $((p*32)) --gun geantino --events 32 --threads 8 --seed $((3001+p)) --late-limit 25.5 $U --celeritas --celer-max-tracks 131072 --celer-init-capacity 4194304 --celer-field-map $F & pids="$pids $!"
  done; wait $pids; python3 $W/Geant5_run/bench/gpu/two_rate.py 1 $S/$tag 8 32 | tee -a $R/summary.txt; }
lay bt "G5_CELER_SPLINE=1 G5_CELER_BY_TRACK=Pixel,Strip,Muon"; lay btgn "G5_CELER_SPLINE=1 G5_CELER_BY_TRACK=Pixel,Strip,Muon G5_CELER_GAMMA_NUCLEAR=1"
cat > $R/post.sh <<'X'
P=$1 S=$2 M=$3 X=$4 C=$5
one() { n=$1 w=$(printf %03d $2); o=$S/out/$n/w$w; mkdir -p $o; f=/tmp/m_${n}_$2.root; q=$(($2*2))
  time $M $P/first/w$w/edm4hep.root $f --bank-event 0 --stats $o/merge.json $S/$n/p$q/out.edm4hep.root@$((q*32)) $S/$n/p$((q+1))/out.edm4hep.root@$((q*32+32)) && $X $f /tmp/w_${n}_$2.root --window 25 --stats $o/window.json && $C /tmp/w_${n}_$2.root $o/edm4hep.root --json $o/cut.json --keep-tracker-hits || echo "failed $n $2"; }
for n in bt btgn; do for p in 0 1 2 3; do one $n $p & done; done; wait
X
t0=$(date +%s); ./inimg.sh bash $R/post.sh $P $S $W/cache/merge2/bin/merge_passes $W/cache/window/bin/readout_window $W/cache/calo_truth_cut > $R/post.log 2>&1; echo "post $(( $(date +%s)-t0 )) s, failed: $(grep -c failed $R/post.log)"
echo done
