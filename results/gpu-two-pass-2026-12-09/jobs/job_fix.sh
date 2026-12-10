#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-fix
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/fix_%j.out
# 1. Second pass on the 256 events of closure256_$1 with the photonuclear hand-back and the corrected tungsten cross
#    section (gn), then merge, window and truth cut. 2. 15 MeV photons with the hand-back (reference gn15_1209).
# 3. Photons of 3 GeV without multiple scattering and without one more process, on both sides.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W; P=$PSCRATCH/geant5_wp5/closure256_$1
R=$W/runs/fix_$SLURM_JOB_ID; S=$PSCRATCH/geant5_wp5/fix_$SLURM_JOB_ID; mkdir -p $R $S; cp $P/bank_new /tmp/bank
export G5_CELER=$W/install/celeritas_gn G5_VG=$W/install/vecgeom2 SMOKE_REPO=$W/Geant5_run SMOKE_PLUGIN=$W/cache/plugin_run2 SMOKE_TIMEOUT=400
F=$W/cache/odd_solenoid_rz.covfie; U="--ui '/process/msc/EnergyLimit 10 TeV'"
SMOKE_OUT=$S/warm ./smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1
lay() { tag=$1; X=$2; export SMOKE_OUT=$S/$tag; pids=""
  for p in $(seq 0 7); do c=$((p*8))
    SMOKE_CPUS=$c-$((c+7)),$((64+c))-$((64+c+7)) SMOKE_GPU=$((p%4)) G5_RUN_ENV="G5_CELER_NO_FIELD=1 G5_CELER_GDML=0 G5_CELER_LATE_LIMIT=25.5 $X" \
    ./smoke.sh p$p --em-source /tmp/bank --em-owner-truth --em-source-first $((p*32)) --gun geantino --events 32 --threads 8 --seed $((3001+p)) --late-limit 25.5 $U --celeritas --celer-max-tracks 131072 --celer-init-capacity 4194304 --celer-field-map $F & pids="$pids $!"
  done; wait $pids; python3 $W/Geant5_run/bench/gpu/two_rate.py 1 $S/$tag 8 32 | tee -a $R/summary.txt; }
lay gn "G5_CELER_SPLINE=1 G5_CELER_GAMMA_NUCLEAR=1"
cat > $R/post.sh <<'X'
P=$1 S=$2 M=$3 X=$4 C=$5
one() { n=$1 w=$(printf %03d $2); o=$S/out/$n/w$w; mkdir -p $o; f=/tmp/m_${n}_$2.root; q=$(($2*2))
  time $M $P/first/w$w/edm4hep.root $f --bank-event 0 --stats $o/merge.json $S/$n/p$q/out.edm4hep.root@$((q*32)) $S/$n/p$((q+1))/out.edm4hep.root@$((q*32+32)) && $X $f /tmp/w_${n}_$2.root --window 25 --stats $o/window.json && $C /tmp/w_${n}_$2.root $o/edm4hep.root --json $o/cut.json --keep-tracker-hits || echo "failed $n $2"; }
for n in gn; do for p in 0 1 2 3; do one $n $p & done; done; wait
X
t0=$(date +%s); ./inimg.sh bash $R/post.sh $P $S $W/cache/merge2/bin/merge_passes $W/cache/window/bin/readout_window $W/cache/calo_truth_cut > $R/post.log 2>&1; echo "post $(( $(date +%s)-t0 )) s, failed: $(grep -c failed $R/post.log)"
export SMOKE_OUT=$S; export SMOKE_TIMEOUT=780
C="--celeritas --celer-max-tracks 131072 --celer-init-capacity 4194304 --celer-field-map $F"
NG="--ui '/physics_lists/em/GammaNuclear false' --ui '/physics_lists/em/ElectroNuclear false' --ui '/process/em/UseGeneralProcess false'"; N=4800
G="--gun gamma --gun-energy 3 --gun-eta -1 1 --events $N"; M="--ui-prerun '/process/inactivate msc'"; B="--ui-prerun '/run/beamOn $N'"
LP="--ui '/process/eLoss/LPM false'"
cel() { tag=$1 gpu=$2; shift 2; SMOKE_CPUS=$((gpu*16))-$((gpu*16+7)),$((64+gpu*16))-$((64+gpu*16+7)) SMOKE_GPU=$gpu G5_RUN_ENV="G5_CELER_SPLINE=1 G5_CELER_NO_MSC=1" ./smoke.sh $tag $C --celer-ignore CoulombScat $U "$@" $G --threads 8 --seed 51; }
g4() { tag=$1 gpu=$2; shift 2; SMOKE_CPUS=$((gpu*16+8))-$((gpu*16+15)),$((64+gpu*16+8))-$((64+gpu*16+15)) ./smoke.sh $tag $U $NG $G "$@" --threads 16 --seed 52; }
cel cellpm 0 "$LP" & g4 g4lpm 0 "$LP" "$M" "$B" &
cel celcompt 1 --celer-ignore compt & g4 g4compt 1 "$M" "--ui-prerun '/process/inactivate compt'" "$B" &
cel celphot 2 --celer-ignore phot & g4 g4phot 2 "$M" "--ui-prerun '/process/inactivate phot'" "$B" &
SMOKE_GPU=3 SMOKE_CPUS=48-63,112-127 G5_RUN_ENV="G5_CELER_SPLINE=1 G5_CELER_GAMMA_NUCLEAR=1" ./smoke.sh n15gn $C --celer-ignore CoulombScat $U --gun gamma --gun-energy 0.015 --gun-multiplicity 1000 --gun-eta -1 1 --events 400 --threads 16 --seed 5 &
wait; echo done
