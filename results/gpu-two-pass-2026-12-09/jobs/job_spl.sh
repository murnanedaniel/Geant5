#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-spl
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/spl_%j.out
# 1. Second pass on the 256 events of closure256_$1, device limit 25.5 ns: lin (linear tables), spl (spline tables),
#    splgn (spline, photonuclear handed to Geant4). 2. Merge, window and truth cut of the three.
# 3. Single particles with spline tables (references in tog_62939801, core_62938499, nms_62940104).
# 4. 15 MeV photons without and with the hand-back (reference in gn15_1209).
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W; P=$PSCRATCH/geant5_wp5/closure256_$1
R=$W/runs/spl_$SLURM_JOB_ID; S=$PSCRATCH/geant5_wp5/spl_$SLURM_JOB_ID; mkdir -p $R $S; cp $P/bank_new /tmp/bank
export G5_CELER=$W/install/celeritas_gn G5_VG=$W/install/vecgeom2 SMOKE_REPO=$W/Geant5_run SMOKE_PLUGIN=$W/cache/plugin_run SMOKE_TIMEOUT=400
F=$W/cache/odd_solenoid_rz.covfie; U="--ui '/process/msc/EnergyLimit 10 TeV'"
SMOKE_OUT=$S/warm ./smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
lay() { tag=$1; X=$2; export SMOKE_OUT=$S/$tag; pids=""
  for p in $(seq 0 7); do c=$((p*8))
    SMOKE_CPUS=$c-$((c+7)),$((64+c))-$((64+c+7)) SMOKE_GPU=$((p%4)) G5_RUN_ENV="G5_CELER_NO_FIELD=1 G5_CELER_GDML=0 G5_CELER_LATE_LIMIT=25.5 $X" \
    ./smoke.sh p$p --em-source /tmp/bank --em-owner-truth --em-source-first $((p*32)) --gun geantino --events 32 --threads 8 --seed $((3001+p)) --late-limit 25.5 $U --celeritas --celer-max-tracks 131072 --celer-init-capacity 4194304 --celer-field-map $F & pids="$pids $!"
  done; wait $pids; python3 $W/Geant5_run/bench/gpu/two_rate.py 1 $S/$tag 8 32 | tee -a $R/summary.txt; }
lay lin ""; lay spl G5_CELER_SPLINE=1; lay splgn "G5_CELER_SPLINE=1 G5_CELER_GAMMA_NUCLEAR=1"
cat > $R/post.sh <<'X'
P=$1 S=$2 M=$3 X=$4 C=$5
one() { n=$1 w=$(printf %03d $2); o=$S/out/$n/w$w; mkdir -p $o; f=/tmp/m_${n}_$2.root; q=$(($2*2))
  time $M $P/first/w$w/edm4hep.root $f --bank-event 0 --second-first $(($2*64)) --stats $o/merge.json $S/$n/p$q/out.edm4hep.root $S/$n/p$((q+1))/out.edm4hep.root && $X $f /tmp/w_${n}_$2.root --window 25 --stats $o/window.json && $C /tmp/w_${n}_$2.root $o/edm4hep.root --json $o/cut.json --keep-tracker-hits || echo "failed $n $2"; }
for n in lin spl splgn; do for p in 0 1 2 3; do one $n $p & done; done; wait
X
t0=$(date +%s); ./inimg.sh bash $R/post.sh $P $S $W/cache/merge/bin/merge_passes $W/cache/window/bin/readout_window $W/cache/calo_truth_cut > $R/post.log 2>&1; echo "post $(( $(date +%s)-t0 )) s, failed: $(grep -c failed $R/post.log)"
export SMOKE_OUT=$S; export SMOKE_TIMEOUT=780
C="--celeritas --celer-max-tracks 131072 --celer-init-capacity 4194304 --celer-field-map $F --celer-ignore CoulombScat"
one() { tag=$1 gpu=$2 env=$3; shift 3; SMOKE_CPUS=$((gpu*16))-$((gpu*16+15)),$((64+gpu*16))-$((64+gpu*16+15)) SMOKE_GPU=$gpu G5_RUN_ENV="$env" ./smoke.sh $tag $C $U "$@" --gun-eta -1 1 --threads 16; }
N15="--gun gamma --gun-energy 0.015 --gun-multiplicity 1000 --events 200"
( one nomsc_g10 0 "G5_CELER_SPLINE=1 G5_CELER_NO_MSC=1" --gun gamma --gun-energy 10 --events 4800 --seed 41 ) &
( one gs_g10 1 G5_CELER_SPLINE=1 --gun gamma --gun-energy 10 --events 4800 --seed 42 ) &
( one n15 2 G5_CELER_SPLINE=1 $N15 --seed 3; one nomsc_g0.03 2 "G5_CELER_SPLINE=1 G5_CELER_NO_MSC=1" --gun gamma --gun-energy 0.03 --gun-multiplicity 100 --events 1600 --seed 44 ) &
( one n15gn 3 "G5_CELER_SPLINE=1 G5_CELER_GAMMA_NUCLEAR=1" $N15 --seed 4; one base_e10 3 G5_CELER_SPLINE=1 --gun e- --gun-energy 10 --events 2400 --seed 43 ) &
wait; echo done
