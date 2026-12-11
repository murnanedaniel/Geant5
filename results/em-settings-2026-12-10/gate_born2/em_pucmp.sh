#!/usr/bin/env bash
# em_pucmp.sh check|run <crossings> <last pileup file>: PU200 comparison of born2 with the reference, all 80 signal runs of the gate.
# First look: 4000 84. Second look: 8000 164.
#SBATCH -J g5-wp9-pucmp
#SBATCH -o pucmp-%j.out
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9; source $W/env_wgate.sh
P=$PSCRATCH/geant5_wp9/pileup_pool L=$PSCRATCH/geant5_wp9/gate_born2; mode=$1 n=$2 last=$3; res=$W/results/pileup200_born2/$n
runs=($(<$G5_LAB/gate/ref_runs.txt)); [ ${#runs[@]} = 80 ] || { echo "run list"; exit 2; }; [ ! -e $res/compare.json ] || { echo "$res done before"; exit 2; }
[ -s $P/control_passed ] || { echo "no control"; exit 2; }; [ -z "$(git -C $W/emsnap status --porcelain)" ] || { echo "not clean"; exit 2; }
for i in $(seq 1 $last); do for a in ref born2; do [ -s $P/pileup_${i}_$a.ok ] && [ -s $P/pileup_${i}_$a.npz ] || { echo "missing $i $a"; exit 2; }; done
    c=$(zgrep -cE "G5_EM_THREAD_END id=[0-9]+ dropped=[1-9]" $P/pileup_${i}_born2.logs.gz); [ "$c" = 256 ] || { echo "file $i: $c of 256 threads of born2 dropped electrons"; exit 2; }
    c=$(zgrep -c "G5_EM_THREAD_END" $P/pileup_${i}_ref.logs.gz); [ "$c" = 0 ] || { echo "file $i: the reference dropped electrons"; exit 2; }; done
s() { for r in ${runs[@]}; do echo $L/cells_${r}_$1.npz; done | paste -sd,; }; p() { for i in $(seq 1 $last); do echo $P/pileup_${i}_$1.npz; done | paste -sd,; }
for f in $(s ref | tr , ' ') $(s cand | tr , ' '); do [ -s $f ] || { echo "missing $f"; exit 2; }; done
[ $mode = run ] || { echo "check passed: $n crossings, files 1 to $last, 80 signal runs"; exit 0; }
mkdir -p $res; git -C $W/emsnap rev-parse HEAD > $res/code.txt
/usr/bin/time -v $G5_ANALYSIS_PYTHON $W/emsnap/bench/pileup_overlay.py compare --signal $(s ref) $(s cand) --pileup $(p ref) $(p born2) --mu 200 --crossings $n --json $res/compare.json > $res/compare.txt 2> $res/time.txt
rc=$?; cat $res/compare.txt; grep -E "Maximum resident|Elapsed" $res/time.txt; echo "rc=$rc"; exit $rc
