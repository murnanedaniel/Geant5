#!/usr/bin/env bash
# gate_again.sh <node log of the first round> <run>... : second pass again from the kept banks, with the element order fix and the cell sums split at 10 ns
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W; before=$1; shift; runs=($*); EV=1280; K=32
R=$W/runs/gate/fix_$SLURM_JOB_ID/n$1; B=/tmp/gate_$SLURM_JOB_ID; S=/tmp/gatefix_$SLURM_JOB_ID; mkdir -p $R $S; ln -sfn $B/keep $S/first; stamp() { echo "$(date +%T) $*"; }; module load python > /dev/null 2>&1
export G5_CELER=$W/install/celeritas_cg G5_VG=$W/install/vecgeom2 SMOKE_REPO=$W/Geant5_run SMOKE_PLUGIN=$W/cache/plugin_cg SMOKE_TIMEOUT=900
while ! grep -q "merge and window" $before; do sleep 2; done
stamp "second pass"; SMOKE_OUT=$S/warm ./smoke.sh warm --gun e- --gun-energy 1 --events 1 --threads 1; pids=""; i=0
for r in ${runs[*]}; do c=$((i*16)); SMOKE_OUT=$S/second SMOKE_CPUS=$c-$((c+15)),$((64+c))-$((64+c+15)) SMOKE_GPU=$i \
  G5_RUN_ENV="G5_CELER_NO_FIELD=1 G5_CELER_GDML=0 G5_CELER_LATE_LIMIT=25.5 G5_CELER_SPLINE=1 G5_CELER_IGNORE_ZERO_EDEP=1 G5_CELER_BY_TRACK=Pixel,Strip,Muon G5_CELER_CELLS=1" \
  ./smoke.sh $r --em-source $S/first/run_$r/bank --em-owner-truth --em-source-per-event $K --em-source-first 0 --gun geantino --events $((EV/K)) --threads 4 --seed $((700000+r)) --late-limit 25.5 --ui "'/process/msc/EnergyLimit 10 TeV'" --celeritas --celer-max-tracks 262144 --celer-init-capacity 16777216 --celer-field-map $W/cache/odd_solenoid_rz.covfie & pids="$pids $!"; i=$((i+1)); done
for p in $pids; do wait $p || echo "second pass process failed"; done; grep -h "Element order" $S/second/${runs[0]}/log.txt | sort -u
stamp "merge and window"; cp -a $B/post.sh $S/; for r in ${runs[*]}; do mkdir -p $R/$r; done
./inimg.sh bash $S/post.sh $S $W/cache/merge4/bin/merge_passes $W/cache/window/bin/readout_window $R ${runs[*]} > $R/post_${runs[0]}.log 2>&1; grep "ok\|failed" $R/post_${runs[0]}.log
for r in ${runs[*]}; do cp $S/second/$r/bench.json $R/$r/second.json; gzip -c $S/second/$r/log.txt > $R/$r/second.log.gz; done; rm -rf $S/second $S/first
while ! grep -q "chain rc=" $before; do sleep 5; done
rm -rf /tmp/g5chain_$SLURM_JOB_ID  # summaries of the first round are on CFS
stamp "chain"; ./gate_chain2.sh $S/g4 $R ${runs[*]}; echo "chain rc=$?"; df -h /tmp | tail -1; stamp done
