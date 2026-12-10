#!/usr/bin/env bash
mode=$1; shift; W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W; EV=${ISO_EV:-1280}; export G5_REF_EVENTS=$EV; R=$W/runs/gate/isolate_$SLURM_JOB_ID/$mode; S=/tmp/iso_$SLURM_JOB_ID; mkdir -p $R $S/in; stamp() { echo "$(date +%T) $*"; }; module load python > /dev/null 2>&1
X=$W/cache/window/bin/readout_window; C=$W/cache/calo_truth_cut; export INIMG_MOUNT=$PSCRATCH/geant5_gate
KEEP=--keep-tracker-hits; [ $mode = truthall ] && KEEP=""; [ $mode = emtruthall ] && { KEEP=--em-only; C=$W/cache/calo_truth_cut_em; mode=truthall; }; if [ ${mode%all} = truth ]; then stamp window; pids=""
  for r in $*; do mkdir -p $S/in/run_$r; ./inimg.sh bash -c "$X $PSCRATCH/geant5_gate/ref/g4/run_$r/edm4hep.root $S/w_$r.root --window 25 --stats $R/window_$r.json && $C $S/w_$r.root $S/in/run_$r/edm4hep.root --json $R/cut_$r.json $KEEP && rm $S/w_$r.root" > $R/post_$r.log 2>&1 & pids="$pids $!"; done
  for p in $pids; do wait $p || { echo "failed window or cut"; exit 1; }; done; name=all
else r=$1; stamp "first pass"; ./gate_first.sh $S/first $EV 128 $r || exit 1; cp $S/first/run_$r/sort.txt $R/sort_$r.txt; sha256sum $S/first/run_$r/bank >> $R/sort_$r.txt
  stamp "Geant4 second pass, no nuclear processes"; export G5_VG=$W/install/vecgeom2 G5_CELER=$W/install/celeritas_cg SMOKE_REPO=$W/Geant5_run SMOKE_PLUGIN=$W/cache/plugin_cg SMOKE_TIMEOUT=900
  SMOKE_OUT=$S/g4 ./smoke_cpu.sh $r --em-source $S/first/run_$r/bank --em-owner-truth --em-source-first 0 --gun geantino --events $EV --threads 128 --seed $((900000+r)) --late-limit 25.5 --ui "'/physics_lists/em/GammaNuclear false'" --ui "'/physics_lists/em/ElectroNuclear false'"; cp $S/g4/$r/bench.json $R/second_$r.json; grep -i "nuclear" $S/g4/$r/log.txt | head -20 > $R/nuclear_$r.txt
  stamp "merge and window"; mkdir -p $S/in/run_$r; ./inimg.sh bash -c "$W/cache/merge5/bin/merge_passes $S/first/run_$r/w000/edm4hep.root $S/m.root --bank-event 0 --per-event 1 --stats $R/merge_$r.json $S/g4/$r/out.edm4hep.root && $X $S/m.root $S/in/run_$r/edm4hep.root --window 25 --stats $R/window_$r.json" > $R/post_$r.log 2>&1 || { echo "failed merge or window"; tail -3 $R/post_$r.log; exit 1; }; rm -rf $S/first $S/g4 $S/m.root; name=n$r
fi
stamp chain; ./gate_chain2.sh $S/in $R/$name $* | tail -3; stamp done
