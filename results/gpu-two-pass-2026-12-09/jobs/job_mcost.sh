#!/usr/bin/env bash
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH -t 00:10:00
#SBATCH -J g5-wp5-mcost
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/mcost_%j.out
# Cost of merge + window + truth cut on a full CPU node, input and output in /tmp (files of job 62945180, 256 events, repeated).
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; cd $W; O=$PSCRATCH/geant5_wp5/merge_62945180; S=/tmp/mcost; mkdir -p $S
cp -r $O/second $S/; for p in 0 1 2 3; do cp -L $O/first_$p.root $S/first_$p.root; done
for copies in 1 16 32 64 32; do ./inimg.sh bash $W/merge_chain.sh $S $S/out $W/cache/merge3/bin/merge_passes $W/cache/window/bin/readout_window $W/cache/calo_truth_cut $S/second $copies > $S/log 2>&1
  echo "$(grep -c failed $S/log) failed, $(grep chain $S/log)"; grep "^times" $S/log | awk '{m+=$4;w+=$6;c+=$8;n++} END{print "   mean per process, 64 events: merge",m/n,"window",w/n,"cut",c/n,"ms"}'; rm -rf $S/out; done
