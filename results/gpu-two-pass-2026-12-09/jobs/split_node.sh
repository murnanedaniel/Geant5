#!/usr/bin/env bash
# split_node.sh <run> <run> : one node, two gate runs. The first pass once; the second pass from the same records by Geant4 (g4), by the GPU without (off) and with (on) field.
# Each merged and put through the 25 ns window, then the chain with the contributions as stored and in time order (_t). ref_t: unsplit Geant4 in time order.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W; runs=($*); EV=1280; K=32; B=$W/cache/merge5/bin
R=$W/runs/gate/split_$SLURM_JOB_ID; S=/tmp/split_$SLURM_JOB_ID; mkdir -p $R $S/first; stamp() { echo "$(date +%T) $*"; }; module load python > /dev/null 2>&1
export G5_CELER=$W/install/celeritas_cg G5_VG=$W/install/vecgeom2 SMOKE_REPO=$W/Geant5_run SMOKE_PLUGIN=$W/cache/plugin_cg SMOKE_TIMEOUT=1800
stamp "first pass ${runs[*]}"; ( unset G5_CELER; ./gate_first.sh $S/first $EV 64 ${runs[*]} ) || { echo "first pass failed"; tail -3 $S/first/*/w000/log.txt; exit 1; }
for r in ${runs[*]}; do mkdir -p $R/$r; cp $S/first/run_$r/sort.txt $R/$r/; sha256sum $S/first/run_$r/bank >> $R/$r/sort.txt; done
stamp "GPU second passes"; SMOKE_OUT=$S/warm ./smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1; pids=""; i=0
for r in ${runs[*]}; do for v in off on; do c=$((i*16)); f="G5_CELER_NO_FIELD=1"; [ $v = on ] && f="G5_FIELD=1"
  SMOKE_OUT=$S/$v SMOKE_CPUS=$c-$((c+15)),$((64+c))-$((64+c+15)) SMOKE_GPU=$i \
  G5_RUN_ENV="$f G5_CELER_GDML=0 G5_CELER_LATE_LIMIT=25.5 G5_CELER_SPLINE=1 G5_CELER_IGNORE_ZERO_EDEP=1 G5_CELER_BY_TRACK=Pixel,Strip,Muon G5_CELER_CELLS=1" \
  ./smoke.sh $r --em-source $S/first/run_$r/bank --em-owner-truth --em-source-per-event $K --em-source-first 0 --gun geantino --events $((EV/K)) --threads 4 --seed $((700000+r)) --late-limit 25.5 --ui "'/process/msc/EnergyLimit 10 TeV'" --celeritas --celer-max-tracks 262144 --celer-init-capacity 16777216 --celer-field-map $W/cache/odd_solenoid_rz.covfie & pids="$pids $!"; i=$((i+1)); done; done
wait $pids; for r in ${runs[*]}; do for v in off on; do cp $S/$v/$r/bench.json $R/$r/second_$v.json; done; done
stamp "Geant4 second pass"; pids=""; i=0
for r in ${runs[*]}; do SMOKE_OUT=$S/g4 SMOKE_CPUS=$((i*32))-$((i*32+31)),$((64+i*32))-$((64+i*32+31)) ./smoke_cpu.sh $r --em-source $S/first/run_$r/bank --em-owner-truth --em-source-first 0 --gun geantino --events $EV --threads 64 --seed $((900000+r)) --late-limit 25.5 & pids="$pids $!"; i=$((i+1)); done
wait $pids; for r in ${runs[*]}; do cp $S/g4/$r/bench.json $R/$r/second_g4.json; done
cat > $S/post.sh <<'Y'
S=$1 B=$2 X=$3 R=$4 G=$5; shift 5
one() { v=$1 r=$2; o=$S/in/$v/run_$r t=$S/in/${v}_t/run_$r; mkdir -p $o $t; K=1; C=""; m=$S/m_${v}_$r.root
  if [ $v = ref ]; then m=$G/run_$r/edm4hep.root; else [ $v = g4 ] || { K=32; for c in $S/$v/$r/cells_*.bin; do C="$C --cells $c"; done; }
    $B/merge_passes $S/first/run_$r/w000/edm4hep.root $m --bank-event 0 --per-event $K $C --stats $R/$r/merge_$v.json $S/$v/$r/out.edm4hep.root || { echo "failed merge $v $r"; return; }; fi
  $X $m $o/edm4hep.root --window 25 --stats $R/$r/window_$v.json && $B/sum_contributions $o/edm4hep.root $t/edm4hep.root --time-order && echo "ok $v $r" || echo "failed $v $r"; [ $v = ref ] || rm -f $m; }
for v in g4 off on ref; do for r in $*; do one $v $r & done; wait; done
Y
stamp "merge, window, time order"; INIMG_MOUNT=$PSCRATCH/geant5_gate ./inimg.sh bash $S/post.sh $S $B $W/cache/window/bin/readout_window $R $PSCRATCH/geant5_gate/ref/g4 ${runs[*]} > $R/post_${runs[0]}.log 2>&1; grep "ok\|failed" $R/post_${runs[0]}.log
rm -rf $S/first $S/g4 $S/on $S/off $S/in/ref; df -h /tmp | tail -1
for v in g4_t off_t on_t ref_t g4 on off; do stamp "chain $v"; ./gate_chain2.sh $S/in/$v $R/$v/n${runs[0]} ${runs[*]} | tail -2; rm -rf /tmp/g5chainfix_$SLURM_JOB_ID $S/in/$v; done; stamp done
