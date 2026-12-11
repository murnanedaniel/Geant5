#!/usr/bin/env bash
# Gate runs through the two passes and the chain, everything in /tmp: gate_node.sh <run>... (up to 4 runs, 1,280 events each), on one node of an allocation
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W; runs=($*); EV=1280; K=32
R=$W/runs/gate/two_$SLURM_JOB_ID; S=/tmp/gate_$SLURM_JOB_ID; mkdir -p $R $S/first; stamp() { echo "$(date +%T) $*"; }; module load python > /dev/null 2>&1
export G5_CELER=$W/install/celeritas_cf G5_VG=$W/install/vecgeom2 SMOKE_REPO=$W/Geant5_run SMOKE_PLUGIN=$W/cache/plugin_cf SMOKE_TIMEOUT=600
stamp "first pass ${runs[*]}"; ./gate_first.sh $S/first $EV $((128 / ${#runs[@]})) ${runs[*]} || { echo "first pass failed"; tail -3 $S/first/*/w000/log.txt; exit 1; }
for r in ${runs[*]}; do mkdir -p $R/$r; cp $S/first/run_$r/{sort.txt,w000/bench.json} $R/$r/; grep -h "G5_LIBS\|G5_WINDOW\|DONE" $S/first/run_$r/w000/log.txt > $R/$r/first.txt; done
stamp "second pass"; SMOKE_OUT=$S/warm ./smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1; pids=""; i=0
for r in ${runs[*]}; do c=$((i*16)); SMOKE_OUT=$S/second SMOKE_CPUS=$c-$((c+15)),$((64+c))-$((64+c+15)) SMOKE_GPU=$i \
  G5_RUN_ENV="G5_CELER_NO_FIELD=1 G5_CELER_GDML=0 G5_CELER_LATE_LIMIT=25.5 G5_CELER_SPLINE=1 G5_CELER_IGNORE_ZERO_EDEP=1 G5_CELER_BY_TRACK=Pixel,Strip,Muon G5_CELER_CELLS=1" \
  ./smoke.sh $r --em-source $S/first/run_$r/bank --em-owner-truth --em-source-per-event $K --em-source-first 0 --gun geantino --events $((EV/K)) --threads 4 --seed $((700000+r)) --late-limit 25.5 --ui "'/process/msc/EnergyLimit 10 TeV'" --celeritas --celer-max-tracks 262144 --celer-init-capacity 16777216 --celer-field-map $W/cache/odd_solenoid_rz.covfie & pids="$pids $!"; i=$((i+1)); done
for p in $pids; do wait $p || echo "second pass process failed"; done
stamp "merge and window"
cat > $S/post.sh <<'X'
S=$1 M=$2 X=$3 R=$4; shift 4
one() { r=$1; d=$S/g4/run_$r; mkdir -p $d; cells=""; for c in $S/second/$r/cells_*.bin; do cells="$cells --cells $c"; done
  $M $S/first/run_$r/w000/edm4hep.root $S/m_$r.root --bank-event 0 --per-event 32 $cells --stats $R/$r/merge.json $S/second/$r/out.edm4hep.root && $X $S/m_$r.root $d/edm4hep.root --window 25 --stats $R/$r/window.json && echo "ok $r" || { echo "failed $r"; rm -f $d/edm4hep.root; }; rm -f $S/m_$r.root; }
for r in $*; do one $r & done; wait
X
./inimg.sh bash $S/post.sh $S $W/cache/merge3/bin/merge_passes $W/cache/window/bin/readout_window $R ${runs[*]} > $R/post.log 2>&1; grep "ok\|failed" $R/post.log; ls -la $S/g4/*/edm4hep.root
for r in ${runs[*]}; do cp $S/second/$r/bench.json $R/$r/second.json; gzip -c $S/second/$r/log.txt > $R/$r/second.log.gz; done; rm -rf $S/second $S/first
stamp "chain"; ./gate_chain.sh $S/g4 $R ${runs[*]}; echo "chain rc=$?"; df -h /tmp | tail -1; stamp done
