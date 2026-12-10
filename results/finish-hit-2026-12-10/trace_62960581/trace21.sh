#!/usr/bin/env bash
# Replay the processes that hold the 21 tracker hits, one per hit, and print the steps of its track.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work; D=/pscratch/sd/d/danieltm/geant5_wp6; source $W/wp6/env_rw.sh
export G5_REPO_DIR=$W/wp6/Geant5_fin G5_PLUGIN_PATH=$D/plugfin2 G5_EXTRA_MOUNTS="$G5_EXTRA_MOUNTS:$D" G5_SCRATCH=/tmp/g5tr; mkdir -p $G5_SCRATCH
O=$W/wp6/runs/finish/trace_$SLURM_JOB_ID; mkdir -p $O; source $G5_REPO_DIR/bench/jobs/node_setup.sh
inimage $G5_REPO_DIR/bench/plugin/build.sh $D/plugfin2 > $O/build.log 2>&1 || { echo "build failed"; tail -5 $O/build.log; exit 1; }
python3 - $G5_INPUT $G5_SCRATCH <<'PY'
import sys
header, files, index = [], [open("%s/%03d.hepmc3" % (sys.argv[2], i), "w") for i in range(128)], -1
for line in open(sys.argv[1]):
    if line.startswith("E "):
        index += 1
        if index == 0: [f.writelines(header) for f in files]
    if line.startswith("HepMC::Asciiv3-END") or index >= 1024: break
    (header.append if index < 0 else files[index // 8].write)(line)
for f in files: f.write("HepMC::Asciiv3-END_EVENT_LISTING\n"); f.close()
PY
inimage bash -c 'repo=$0; s=$1; list=$2; i=0
  while read run ev tr; do i=$((i+1)); python3 $repo/stack/ddsim_golden.py --input $s/$run.hepmc3 --events $((ev + 1)) --threads 1 --seed $((1001 + 10#$run)) --output $s/out_$i.root \
     --hit-record $s/rec_$i --hit-record-trace $ev,$tr > $s/log_$i.txt 2>&1 & done < $list; wait' $G5_REPO_DIR $G5_SCRATCH $D/dev/trace21.txt
for i in $(seq 1 $(wc -l < $D/dev/trace21.txt)); do grep "^G5_TRACE\|^G5_DDSIM_DONE\|^G5_HIT_RECORD" $G5_SCRATCH/log_$i.txt | sed "s/^/$i $(sed -n ${i}p $D/dev/trace21.txt | cut -d' ' -f1) /"; done | gzip -9n > $O/traces.txt.gz
zcat $O/traces.txt.gz | grep -c "DONE rc=0"
