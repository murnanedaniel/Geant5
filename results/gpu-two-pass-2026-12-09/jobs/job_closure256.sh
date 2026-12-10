#!/usr/bin/env bash
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --exclusive
#SBATCH -t 00:30:00
#SBATCH -J g5-wp5-closure256
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/closure256_%j.out
# Workers 0 to 3 (events 0 to 255) of job_closure.sh again with the same seeds, outputs kept. The second pass of job $1 is
# reused when the bank is byte-identical to the bank of that job; otherwise it is run here. Nothing is removed.
OLD=/pscratch/sd/d/danieltm/geant5_wp5/closure_$1
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/floor_env.sh
export G5_REPO_DIR=$W/wp5/Geant5_run G5_PLUGIN_PATH=$W/wp5/cache/plugin_run
D=$G5_RESULTS/closure256_$SLURM_JOB_ID; S=$G5_SCRATCH/closure256_$SLURM_JOB_ID; mkdir -p $D $S
source $G5_REPO_DIR/bench/jobs/node_setup.sh; stack_on || exit 1
L="--steering-arg=--late-limit=25.5"
run() { n=$1 seed=$2 off=$3; shift 3
  bench throughput --input $G5_INPUT --result $D/throughput_$n.json --out-dir $S/$n --procs 4 --threads 8 --events-per-proc 64 --core-offset $off --keep-output --seed $seed "$@" > $D/$n.log 2>&1
  for w in $S/$n/w*; do grep -h "G5_EM_BANK\|G5_WINDOW\|G5_LIBS" $w/log.txt; done > $D/info_$n.txt; stamp "end $n: $(tail -1 $D/$n.log)"; }
stamp "start the three runs"
run first 3001 0 $L --steering-arg=--em-stop=calo --steering-arg=--em-bank --steering-arg=--em-retarded-time=25.5 &
run ref 5001 32 $L &
run ref_b 7001 64 $L &
wait
module load python > /dev/null 2>&1
time python3 $G5_REPO_DIR/bench/gpu/sort_bank.py $S/first $S/bank_new 64 4
mkdir -p $S/oldpool; for w in 0 1 2 3; do ln -s $OLD/first/w00$w $S/oldpool/w00$w; done
python3 $G5_REPO_DIR/bench/gpu/sort_bank.py $S/oldpool $S/bank_old 64 4
SEC=$S/second
if diff -rq $S/bank_new $S/bank_old; then echo "BANK identical"; SEC=$OLD/second
else echo "BANK differs"; export SMOKE_REPO=$G5_REPO_DIR SMOKE_PLUGIN=$G5_PLUGIN_PATH SMOKE_OUT=$S/second SMOKE_TIMEOUT=700
  ( unset G5_G4_PREFIX G5_DD4HEP_PREFIX G5_PRELOAD; cd $W/wp5
    for p in 0 1 2 3; do c=$((p*16)); SMOKE_CPUS=$c-$((c+15)) ./smoke_cpu.sh p0$p --em-source $S/bank_new --em-owner-truth --em-source-first $((p*64)) --gun geantino --events 64 --threads 16 --late-limit 25.5 --seed $((9001+p)) & done; wait )
fi
stamp "merge"
cat > $S/post.sh <<'P'
S=$1 M=$2 X=$3 C=$4 SEC=$5
one() { n=$1 p=$2; w=$(printf %03d $p); o=$S/out/$n/w$w; mkdir -p $o; f=$S/$n/w$w/edm4hep.root
  if [ $n = merged ]; then f=/tmp/c256_merged_$p.root; $M $S/first/w$w/edm4hep.root $f --bank-event 0 --second-first $((p*64)) --stats $o/merge.json $SEC/p$(printf %02d $p)/out.edm4hep.root || { echo "failed merge $p"; return 1; }; fi
  $X $f /tmp/c256_win_${n}_$p.root --window 25 --stats $o/window.json && $C /tmp/c256_win_${n}_$p.root $o/edm4hep.root --json $o/cut.json --keep-tracker-hits || echo "failed $n $p"; }
for n in merged ref ref_b; do for p in 0 1 2 3; do one $n $p & done; done; wait
P
( unset G5_G4_PREFIX G5_DD4HEP_PREFIX G5_PRELOAD; time $G5_REPO_DIR/stack/run_in_image.sh bash -c "source $G5_REPO_DIR/stack/env.sh > /dev/null 2>&1; bash $S/post.sh $S $W/wp5/cache/merge/bin/merge_passes $W/wp5/cache/window/bin/readout_window $W/wp5/cache/calo_truth_cut $SEC" ) > $D/post.log 2>&1
grep failed $D/post.log; stamp "done"; ls -la $S/out/*/*/edm4hep.root
